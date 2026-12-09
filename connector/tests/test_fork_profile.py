import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from connector.core import fork_profile, runtime_owner
from connector.core.fork_profile import native_environment, prepare_native_profile
from connector.core.runtime_owner import (
    ConnectorAlreadyRunningError,
    RuntimeLease,
    read_state,
    runtime_path,
)
from connector.runtimes.claude import provider_config as claude_config
from connector.runtimes.codex import provider_config as codex_config


def activate(monkeypatch):
    home = runtime_owner.system_home()
    monkeypatch.setattr(fork_profile, "system_home", lambda: home)
    for key, value in native_environment(home).items():
        monkeypatch.setenv(key, value)
    return home


def test_independent_leases_preserve_official_history_and_block_fork_duplicates(
    monkeypatch,
):
    home = runtime_owner.system_home()
    official = RuntimeLease()
    official.claim()
    original = official.path.read_bytes()
    legacy = home / ".agentsanywhere/machine.json"
    legacy.parent.mkdir()
    legacy.write_text('{"version":1,"connectorIds":["official-only"]}')
    activate(monkeypatch)
    fork = RuntimeLease()
    assert fork.path != official.path
    fork.claim()
    try:
        assert official.path.read_bytes() == original
        assert legacy.exists()
        assert read_state(fork.path)["connectorIds"] == []
        with pytest.raises(ConnectorAlreadyRunningError):
            RuntimeLease().claim()
    finally:
        fork.release()
        official.release()


def test_profile_requires_both_native_directories_and_rejects_links(
    tmp_path, monkeypatch
):
    home = activate(monkeypatch)
    # Claude stays isolated; Codex is shared with the official desktop (2026-12-09).
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home / ".claude"))
    with pytest.raises(RuntimeError, match="isolated"):
        runtime_path()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", native_environment(home)["CLAUDE_CONFIG_DIR"])
    monkeypatch.setenv("CODEX_HOME", str(home / ".codex"))
    runtime_path()  # the official CODEX_HOME is accepted
    if os.name != "nt":
        root = home / ".agents-anywhere-fork"
        root.parent.mkdir(exist_ok=True)
        root.symlink_to(tmp_path, target_is_directory=True)
        with pytest.raises(RuntimeError, match="links"):
            runtime_path()


def test_profile_setup_does_not_read_or_copy_official_credentials(monkeypatch):
    home = activate(monkeypatch)
    original = home / ".codex/auth.json"
    original.parent.mkdir(parents=True)
    original.write_text("synthetic-do-not-copy")
    prepare_native_profile(home)
    assert original.read_text() == "synthetic-do-not-copy"
    assert "CODEX_HOME" not in native_environment(home)
    # The former Fork Codex home is neither created nor filled; nothing is copied.
    assert not (home / ".agents-anywhere-fork/native/codex").exists()
    assert not (Path(os.environ["CLAUDE_CONFIG_DIR"]) / ".credentials.json").exists()
    assert runtime_path().parent == home / ".agents-anywhere-fork"


@pytest.mark.parametrize(
    "key",
    [
        "HOME",
        "USERPROFILE",
        "CODEX_HOME",
        "CLAUDE_CONFIG_DIR",
        "CLAUDE_SECURESTORAGE_CONFIG_DIR",
        "AA_CONNECTOR_PROFILE",
    ],
)
def test_runtime_environment_cannot_override_profile(monkeypatch, key):
    activate(monkeypatch)
    for config in (codex_config, claude_config):
        with pytest.raises(Exception, match="managed"):
            config.merge_environment({key: "/other"})
    # The dedicated Codex Home setting is configurable again, as upstream.
    assert codex_config.effective_codex_home("/other") == "/other"


def test_native_launch_uses_bundled_fallback_and_windows_shims(monkeypatch):
    import codex_cli_bin

    import connector.native_cli as cli
    from connector import launch

    monkeypatch.setattr(
        cli, "codex_runtime_environment", lambda _: ({"PATH": ""}, None)
    )
    monkeypatch.setattr(
        cli,
        "select_codex_runtime_binary",
        lambda *a, **kw: SimpleNamespace(codex_bin=None),
    )
    monkeypatch.setattr(codex_cli_bin, "bundled_codex_path", lambda: Path("/sdk/codex"))
    monkeypatch.setattr(
        cli, "codex_launch_command", lambda exe, args, env: [exe, *args]
    )
    assert cli.codex_command(["app-server"])[0] == [str(Path("/sdk/codex")), "app-server"]
    monkeypatch.setattr(launch, "_powershell_bin", lambda: "powershell.exe")
    monkeypatch.setattr(launch.sys, "platform", "win32")
    command = cli.claude_command(["--version"], "C:/Program Files/claude.cmd")
    assert command[-2] == "-Command"
    assert "'C:/Program Files/claude.cmd' '--version'" in command[-1]


@pytest.mark.parametrize("runtime", ["codex", "claude"])
def test_interactive_login_uses_private_environment_without_capture(
    runtime, monkeypatch
):
    from connector import native_login

    home = activate(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-do-not-forward")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "synthetic-do-not-forward")
    monkeypatch.setattr(
        native_login, "codex_command", lambda args: (["codex", *args], dict(os.environ))
    )
    monkeypatch.setattr(native_login, "claude_command", lambda args: ["claude", *args])
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(native_login.subprocess, "run", run)
    assert native_login.login(runtime) == 0
    command, kwargs = calls[0]
    assert command == (
        ["codex", "login"] if runtime == "codex" else ["claude", "auth", "login"]
    )
    assert kwargs["cwd"] == home / ".agents-anywhere-fork"
    assert (
        "capture_output" not in kwargs
        and "stdout" not in kwargs
        and "stderr" not in kwargs
    )
    assert "OPENAI_API_KEY" not in kwargs["env"]
    assert "ANTHROPIC_API_KEY" not in kwargs["env"]
    assert kwargs["env"].get("CODEX_HOME") == os.environ.get("CODEX_HOME")
    assert ".agents-anywhere-fork/native/codex" not in str(kwargs["env"].get("CODEX_HOME"))


def test_two_real_processes_keep_separate_leases_and_reject_duplicates(tmp_path):
    import subprocess
    import sys

    script = tmp_path / "probe/connector/cli.py"
    script.parent.mkdir(parents=True)
    script.write_text("""
import os, sys
from pathlib import Path
from connector.core import fork_profile, runtime_owner
home = Path(os.environ["AA_TEST_HOME"])
fork_profile.system_home = runtime_owner.system_home = lambda: home
if fork_profile.fork_enabled():
    fork_profile.prepare_native_profile()
lease = runtime_owner.RuntimeLease()
try:
    lease.claim()
except runtime_owner.ConnectorAlreadyRunningError:
    sys.exit(2)
print("ready", flush=True)
try:
    sys.stdin.readline()
finally:
    lease.release()
""")
    base = {**os.environ, "AA_TEST_HOME": str(tmp_path / "home")}
    base.pop("AA_CONNECTOR_PROFILE", None)
    children = []
    try:
        for profile in (None, "fork"):
            environment = dict(base)
            if profile:
                environment["AA_CONNECTOR_PROFILE"] = profile
            child = subprocess.Popen(
                [sys.executable, str(script)],
                env=environment,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            children.append(child)
            assert child.stdout.readline().strip() == "ready"
            duplicate = subprocess.run(
                [sys.executable, str(script)],
                env=environment,
                input="",
                check=False,
                capture_output=True,
                text=True,
                timeout=15,
            )
            assert duplicate.returncode == 2, duplicate.stderr
        assert all(child.poll() is None for child in children)
    finally:
        for child in children:
            child.stdin.close()
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
            child.stdout.close()
            child.stderr.close()


def _validated(monkeypatch, values):
    import asyncio

    from connector.runtimes.codex import provider
    from connector.runtimes.codex.sdk.binary import (
        CodexRuntimeBinarySelection,
        LoginShellPathResult,
    )

    monkeypatch.setattr(
        provider,
        "codex_runtime_environment",
        lambda *a, **kw: (dict(os.environ), LoginShellPathResult(None, None)),
    )
    monkeypatch.setattr(
        provider,
        "select_codex_runtime_binary",
        lambda *a, **kw: CodexRuntimeBinarySelection(
            "prefer_system", "system", None, None, None
        ),
    )
    instance = provider.CodexProvider(sdk_checker=lambda: {"available": True})
    return asyncio.run(instance.validate_config(values)).values


def test_fork_uses_official_codex_linkage_by_default(monkeypatch):
    activate(monkeypatch)
    monkeypatch.delenv("CODEX_HOME", raising=False)
    values = _validated(monkeypatch, {})
    assert values["ipcEnabled"] is True
    assert values["ipcDeeplinkHandoff"] is True
    assert values["useSystemCodex"] is True
    assert values["codexHome"] == codex_config.canonical_path(Path.home() / ".codex")  # upstream default


def test_values_forced_by_the_old_isolation_no_longer_disable_linkage(monkeypatch):
    home = activate(monkeypatch)
    monkeypatch.delenv("CODEX_HOME", raising=False)
    legacy = {"ipcEnabled": False, "ipcDeeplinkHandoff": False, "useSystemCodex": False,
              "codexHome": str(home / ".agents-anywhere-fork/native/codex")}
    values = _validated(monkeypatch, legacy)
    assert values["ipcEnabled"] is True and values["ipcDeeplinkHandoff"] is True
    assert values["useSystemCodex"] is True
    assert values["codexHome"] == codex_config.canonical_path(Path.home() / ".codex")  # upstream default


def test_old_fork_codex_home_can_still_be_chosen_deliberately(monkeypatch):
    home = activate(monkeypatch)
    old = home / ".agents-anywhere-fork/native/codex"
    old.mkdir(parents=True)
    values = _validated(monkeypatch, {"codexHome": str(old)})
    assert values["codexHome"] == codex_config.canonical_path(old)
    assert values["ipcEnabled"] is True


@pytest.mark.skipif(os.name != "posix", reason="POSIX ACL and uid only")
@pytest.mark.parametrize("runtime", ["codex", "claude", "dsh"])
def test_runtime_path_acl_is_fixed_user_and_not_world_access(tmp_path, monkeypatch, runtime):
    import subprocess
    path = tmp_path / "workspace"
    path.mkdir()
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda args, **kw: calls.append(args))
    monkeypatch.delenv("AA_CONNECTOR_PROFILE", raising=False)
    fork_profile.share_runtime_path(path, "rwx", runtime=runtime, inherit=True)
    assert not calls
    monkeypatch.setenv("AA_CONNECTOR_PROFILE", "fork")
    monkeypatch.setenv("AA_FORK_RUNTIME_BROKER", "1")
    fork_profile.share_runtime_path(path, "rwx", runtime=runtime, inherit=True)
    assert calls == [["/usr/bin/setfacl", "-m", f"u:ai-{runtime}:rwx,d:u:ai-{runtime}:rwx,d:u:{os.getuid()}:rwx", str(path)]]
    link = tmp_path / "link"
    link.symlink_to(path, target_is_directory=True)
    with pytest.raises(ValueError, match="without links"):
        fork_profile.share_runtime_path(link, "rwx")


def test_old_fork_codex_history_is_left_untouched(monkeypatch):
    home = activate(monkeypatch)
    old = home / ".agents-anywhere-fork/native/codex"
    (old / "sessions/2026/12/01").mkdir(parents=True)
    files = {old / "auth.json": b"synthetic-old-auth",
             old / "sessions/2026/12/01/rollout-1.jsonl": b'{"type":"session_meta"}\n',
             old / "state_5.sqlite": b"synthetic-db"}
    for path, data in files.items():
        path.write_bytes(data)
    official = home / ".codex"
    official.mkdir()
    (official / "auth.json").write_bytes(b"synthetic-official-auth")
    monkeypatch.delenv("CODEX_HOME", raising=False)
    prepare_native_profile(home)
    _validated(monkeypatch, {"ipcEnabled": False, "codexHome": str(old)})  # legacy saved values
    for path, data in files.items():
        assert path.read_bytes() == data          # not moved, merged, overwritten or deleted
    assert (official / "auth.json").read_bytes() == b"synthetic-official-auth"
    assert not (official / "sessions").exists()   # nothing copied into the official home
