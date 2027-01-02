"""Observe the fixed-user Codex stdio stream. Never persist messages or forward auth."""
import ctypes
import json
import os
import select
import stat
import subprocess
import sys
import threading
import tomllib
from pathlib import Path

METHOD = "aa/observedCodexTurn"
LOGIN_STATE = "aa/codexLoginState"


def stamp(path):
    s = path.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid():
        raise ValueError("unsupported file")
    return [s.st_dev, s.st_ino, s.st_ctime_ns, s.st_size]


class LoginFile:
    """Watch before spawn. Even a write that restores the original bytes revokes proof."""

    def __init__(self, home):
        if home.resolve() != home:
            raise ValueError("non-canonical home")
        self.path = home / "auth.json"
        self.original = stamp(self.path)
        config = home / "config.toml"
        self.config = config
        self.before = stamp(config) if config.exists() else None
        cfg = tomllib.loads(config.read_text()) if self.before else {}
        auth = json.loads(self.path.read_bytes())
        if (cfg.get("cli_auth_credentials_store", "file") != "file"
                or cfg.get("model_provider", "openai") != "openai"
                or any(cfg.get(k) for k in ("model_providers", "profile", "openai_base_url", "chatgpt_base_url"))
                or auth.get("auth_mode") != "chatgpt" or auth.get("OPENAI_API_KEY")
                or not auth.get("tokens", {}).get("account_id")):
            raise ValueError("unsupported account source")
        libc = ctypes.CDLL(None)
        self.fd = libc.inotify_init1(os.O_CLOEXEC | os.O_NONBLOCK)
        if self.fd < 0:
            raise OSError("watch unavailable")
        # IN_MODIFY, ATTRIB, CLOSE_WRITE, DELETE_SELF, MOVE_SELF.
        if libc.inotify_add_watch(self.fd, os.fsencode(self.path), 0xC0E) < 0:
            os.close(self.fd)
            raise OSError("watch unavailable")

    def intact(self):
        try:
            return (self.original == stamp(self.path)
                    and self.before == (stamp(self.config) if self.config.exists() else None)
                    and not select.select([self.fd], [], [], 0)[0])
        except OSError:
            return False


class Observer:
    def __init__(self, login, home=None):
        self.login = login
        self.home = home
        self.login_changed = False
        self.pending = {}
        self.threads = set()
        self.active = {}
        self.revoked = False
        self.initial_account = True

    def needs_restart(self):
        # Never re-arm this process. The SDK can still cache its original account.
        if self.login and self.login.intact() and not self.login_changed:
            return False
        self.revoked = True
        if not self.home or self.active or self.pending:
            return False
        try:
            candidate = LoginFile(self.home)
        except Exception:
            return False
        try:
            return candidate.intact()
        finally:
            os.close(candidate.fd)

    def request(self, message):
        method, params = message.get("method", ""), message.get("params") or {}
        if method == LOGIN_STATE:
            restart = self.needs_restart()
            intact = not self.revoked and self.login is not None and self.login.intact()
            return {"id": message["id"], "result": {"restartRequired": restart, "loginIntact": intact}}
        if method == METHOD:
            thread, turn = params["threadId"], params["turnId"]
            return {"id": message["id"], "result": {
                "confirmed": (self.login is not None and not self.revoked and thread in self.threads
                              and self.active.get(thread) == (turn, True)
                              and params.get("stamp") == self.login.original and self.login.intact())
            }}
        if method.startswith(("account/login", "account/logout")):
            self.login_changed = self.revoked = True
        if method.startswith(("config/value/write", "config/batchWrite")):
            self.revoked = True
        if method in {"thread/start", "thread/resume", "thread/fork", "turn/start"}:
            if message["id"] in self.pending or len(self.pending) >= 256:
                self.revoked = True
                return
            self.pending[message["id"]] = (method, params.get("threadId"))
        if method in {"thread/unsubscribe", "thread/archive", "turn/interrupt"}:
            self.active.pop(params.get("threadId"), None)

    def response(self, message):
        # Continue tracking outstanding work after revocation so that a later
        # dispatch can replace an idle process without stopping an existing run.
        method = message.get("method")
        if not method:
            pending = self.pending.pop(message.get("id"), None)
            if not pending or "error" in message:
                return
            operation, thread = pending
            result = message["result"]
            if operation == "turn/start":
                turn = result["turn"]
                if thread in self.threads and turn.get("status") == "inProgress":
                    self.active[thread] = (turn["id"], False)
            else:
                thread = result["thread"]["id"]
                self.threads.discard(thread)
                self.active.pop(thread, None)
                if result.get("modelProvider") == "openai":
                    self.threads.add(thread)
            return
        params = message.get("params") or {}
        thread = params.get("threadId")
        if method == "account/updated" and self.initial_account and not self.threads:
            # Codex publishes the initial login on initialize, before any task exists.
            self.initial_account = False
        elif method in {"account/updated", "account/chatgptAuthTokens/refresh", "account/login/completed"}:
            self.login_changed = self.revoked = True
        elif method == "thread/tokenUsage/updated" and thread in self.active:
            turn, _ = self.active[thread]
            count = params["tokenUsage"]["last"]["totalTokens"]
            if turn == params.get("turnId") and type(count) is int and count > 0:
                self.active[thread] = (turn, True)
        elif method in {"turn/completed", "turn/failed", "turn/interrupted", "turn/cancelled",
                        "thread/closed", "thread/archived"}:
            self.active.pop(thread, None)
            if method.startswith("thread/"):
                self.threads.discard(thread)


def serve(command, observer):
    child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    lock = threading.Lock()

    def relay(source, incoming):
        for line in source:
            with lock:
                reply = None
                try:
                    message = json.loads(line)
                    if incoming:
                        reply = observer.request(message)
                    else:
                        observer.response(message)
                except Exception:  # Unknown protocol disables authorization, never ordinary traffic.
                    observer.revoked = True
                if reply is not None:
                    if child.poll() is not None:
                        break
                    sys.stdout.buffer.write(json.dumps(reply).encode() + b"\n")
                    sys.stdout.buffer.flush()
                    continue
                if not incoming:
                    sys.stdout.buffer.write(line)
                    sys.stdout.buffer.flush()
            if incoming:
                child.stdin.write(line)
                child.stdin.flush()

    def requests():
        try:
            with os.fdopen(os.dup(0), "rb") as source:
                relay(source, True)
        except (BrokenPipeError, OSError):
            pass
        finally:
            child.stdin.close()

    threading.Thread(target=requests, daemon=True).start()
    try:
        relay(child.stdout, False)
    finally:
        if child.poll() is None:
            child.terminate()
        return_code = child.wait()
    return return_code


def main(command):
    try:
        if any(os.environ.get(k) for k in (
            "OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL", "CODEX_AUTH_JSON",
            "OPENAI_ORGANIZATION", "CODEX_ACCESS_TOKEN", "CODEX_CHATGPT_BASE_URL",
        )):
            raise ValueError("external auth")
        home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
        try:
            login = LoginFile(home)
        except (FileNotFoundError, ValueError):
            # A later sign-in may make the next process eligible, never this one.
            login = None
    except Exception:
        os.execv(command[0], command)
    return serve(command, Observer(login, home))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
