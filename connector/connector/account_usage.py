"""Read-only local account usage. No raw credentials or upstream bodies leave this module."""

from __future__ import annotations

import asyncio
import hashlib
import json
import math
import os
import subprocess
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

from connector.core.fork_profile import broker_executable
from connector.native_cli import claude_command, codex_command
from connector.runtimes.codex.provider_config import effective_codex_home

MINIMUM = {"codex": 60, "claude_code": 300}
PLANS = {"free", "plus", "pro", "max", "team", "business", "enterprise", "edu", "go"}


class UsageUnavailable(Exception):
    def __init__(self, code="unavailable"):
        self.code = code
        super().__init__(code)


def identity(runtime, value, plan=None):
    if not isinstance(value, str) or not value.strip():
        raise UsageUnavailable("account_unavailable")
    key = hashlib.sha256(
        (runtime + "\0" + value.strip().casefold()).encode()
    ).hexdigest()
    return {
        "runtime": runtime,
        "account_key": key,
        "plan_type": plan if plan in PLANS else None,
    }


def window(kind, used, reset, minutes, scope=None):
    if (
        isinstance(used, bool)
        or not isinstance(used, (int, float))
        or not math.isfinite(used)
        or not 0 <= used <= 100
    ):
        raise UsageUnavailable("invalid_response")
    if isinstance(reset, (int, float)) and not isinstance(reset, bool):
        reset = datetime.fromtimestamp(reset, UTC)
    elif isinstance(reset, str):
        reset = datetime.fromisoformat(reset)
        if reset.tzinfo is None:
            raise UsageUnavailable("invalid_response")
    else:
        raise UsageUnavailable("invalid_response")
    return {
        "kind": kind,
        "model_scope": scope,
        "used_percent": used,
        "remaining_percent": 100 - used,
        "resets_at": reset.astimezone(UTC).isoformat(),
        "window_duration_mins": minutes,
    }


def codex_windows(payload):
    bucket = (payload.get("rateLimitsByLimitId") or {}).get("codex") or payload.get(
        "rateLimits"
    )
    if not isinstance(bucket, dict) or bucket.get("limitId", "codex") != "codex":
        raise UsageUnavailable("invalid_response")
    result = []
    for field in ("primary", "secondary"):
        value = bucket.get(field)
        if value is None:
            continue
        duration = value.get("windowDurationMins")
        if isinstance(duration, bool) or not isinstance(duration, int) or duration <= 0:
            raise UsageUnavailable("invalid_response")
        kind = {300: "five_hour", 10080: "weekly"}.get(duration, "other")
        result.append(
            window(kind, value.get("usedPercent"), value.get("resetsAt"), duration)
        )
    if not result:
        raise UsageUnavailable("invalid_response")
    return result


@asynccontextmanager
async def codex_process(executable=None):
    # Intentionally no auth-file reads, token forwarding, login/logout or turn requests.
    command, environment = await asyncio.to_thread(codex_command, ["app-server"], executable)
    process = await asyncio.create_subprocess_exec(
        *command,
        env=environment,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        limit=2 * 1024 * 1024,
    )
    sequence = 0

    async def request(method, params=None):
        nonlocal sequence
        if method not in {"initialize", "account/read", "account/rateLimits/read", "model/list"}:
            raise UsageUnavailable("invalid_request")
        sequence += 1
        request_id = sequence
        process.stdin.write(
            (
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": request_id,
                        "method": method,
                        "params": params or {},
                    }
                )
                + "\n"
            ).encode()
        )
        await process.stdin.drain()
        async with asyncio.timeout(20):
            while True:
                line = await process.stdout.readline()
                if not line:
                    raise UsageUnavailable()
                body = json.loads(line)
                if body.get("id") != request_id:
                    if "method" in body and "id" in body:
                        process.stdin.write(
                            (
                                json.dumps(
                                    {
                                        "jsonrpc": "2.0",
                                        "id": body["id"],
                                        "error": {
                                            "code": -32601,
                                            "message": "read-only collector",
                                        },
                                    }
                                )
                                + "\n"
                            ).encode()
                        )
                        await process.stdin.drain()
                    continue
                if "error" in body:
                    raise UsageUnavailable(
                        "rate_limited"
                        if (body["error"].get("data") or {}).get("httpStatusCode")
                        == 429
                        else "unavailable"
                    )
                return body["result"]

    try:
        await request(
            "initialize",
            {
                "clientInfo": {
                    "name": "agents_anywhere_usage",
                    "title": "Agents Anywhere usage",
                    "version": "2.5.2",
                }
            },
        )
        process.stdin.write(b'{"jsonrpc":"2.0","method":"initialized"}\n')
        await process.stdin.drain()
        yield request
    finally:
        if process.stdin:
            process.stdin.close()
        if process.returncode is None:
            try:
                process.terminate()
                await asyncio.wait_for(process.wait(), 2)
            except ProcessLookupError:
                pass
            except TimeoutError:
                process.kill()
                await process.wait()


class LocalAccountUsage:
    def __init__(
        self,
        kv,
        *,
        home=None,
        clock=time.time,
        codex_factory=codex_process,
    ):
        self.kv, self.home = kv, Path(home) if home is not None else Path.home()
        self.clock = clock
        self.codex_factory = codex_factory
        self._lock = asyncio.Lock()

    def claude_identity(self):
        if broker_executable("claude"):
            # Always use the broker identity: readable-file changes must not change the key.
            result = subprocess.run(
                claude_command(["auth", "status"]), capture_output=True,
                text=True, timeout=15, check=False,
            )
            if result.returncode:
                raise UsageUnavailable("account_unavailable")
            account = json.loads(result.stdout)
            if account.get("loggedIn") is not True or account.get("authMethod") not in {None, "claude.ai"}:
                raise UsageUnavailable("unsupported_auth")
            return identity("claude_code", account.get("email"), account.get("subscriptionType"))
        config_dir = Path(os.environ.get("CLAUDE_CONFIG_DIR", self.home / ".claude"))
        profile_path = (
            self.home / ".claude.json"
            if "CLAUDE_CONFIG_DIR" not in os.environ
            else config_dir / ".claude.json"
        )
        profile = json.loads(profile_path.read_text())
        account = profile.get("oauthAccount") or {}
        # Stable identity, never hash a rotating OAuth credential.
        return identity(
            "claude_code",
            account.get("accountUuid") or account.get("emailAddress"),
            account.get("subscriptionType"),
        )

    async def identify(self, runtime, executable=None):
        try:
            if runtime == "codex":
                async with self.codex_factory(executable) as request:
                    account = (
                        await request("account/read", {"refreshToken": False})
                    ).get("account") or {}
                    if account.get("type") != "chatgpt":
                        raise UsageUnavailable("unsupported_auth")
                    return identity(
                        runtime, account.get("email"), account.get("planType")
                    )
            if runtime == "claude_code":
                return await asyncio.to_thread(self.claude_identity)
            raise UsageUnavailable("unsupported_auth")
        except Exception as exc:  # noqa: BLE001 -- sanitized failure, never propagate upstream bodies
            return {
                "runtime": runtime,
                "account_key": None,
                "plan_type": None,
                "error_code": exc.code
                if isinstance(exc, UsageUnavailable)
                else "account_unavailable"
                if isinstance(exc, FileNotFoundError)
                else "unavailable",
            }

    def observe_claude_window(self, expected_key, kind, utilization, resets_at, *, current_identity=None):
        """Accept only normalized native metadata; never read a credential or make a request."""
        try:
            info = current_identity if current_identity is not None else self.claude_identity()
            if info["account_key"] != expected_key:
                return False
            if isinstance(utilization, bool) or not isinstance(utilization, (int, float)) or not math.isfinite(utilization) or not 0 <= utilization <= 1:
                return False
            if isinstance(resets_at, bool) or not isinstance(resets_at, int) or resets_at <= self.clock():
                return False
            normalized_kind, scope, minutes = {
                "five_hour": ("five_hour", None, 300),
                "seven_day": ("seven_day", None, 10080),
                "seven_day_opus": ("weekly_scoped", "opus", 10080),
                "seven_day_sonnet": ("weekly_scoped", "sonnet", 10080),
            }[kind]
            value = window(normalized_kind, utilization * 100, resets_at, minutes, scope)
            key = "native-claude-usage/" + expected_key
            cached = dict(self.kv.get(key) or {})
            windows = dict(cached.get("windows") or {})
            windows[kind] = {"window": value, "observed_at": self.clock()}
            self.kv.set(key, {"windows": windows})
            return True
        except Exception:  # noqa: BLE001 -- Metadata collection must never fail the user's task.
            return False

    def _claude_cached_usage(self, account_key):
        value = self.kv.get("native-claude-usage/" + account_key) or {}
        now = self.clock()
        observations = [
            item for item in (value.get("windows") or {}).values()
            if datetime.fromisoformat(item["window"]["resets_at"]).timestamp() > now
        ]
        if not observations:
            raise UsageUnavailable("unavailable")
        windows = [item["window"] for item in observations]
        observed_at = max(item["observed_at"] for item in observations)
        stale = now - observed_at >= MINIMUM["claude_code"]
        return windows, observed_at, stale

    async def collect(self, runtime, expected_account_key, executable=None):
        async with self._lock:
            info = await self.identify(runtime, executable)
            if (
                not info.get("account_key")
                or info["account_key"] != expected_account_key
            ):
                return {
                    **info,
                    "windows": [],
                    "stale": True,
                    "error_code": info.get("error_code") or "account_changed",
                }
            key = "account-usage/" + runtime + "/" + info["account_key"]
            cached = dict(self.kv.get(key) or {})
            now = self.clock()
            if now < cached.get("next_attempt_at", 0):
                return {**info, **cached}
            # Persist the gate before touching the usage endpoint; survives process restarts.
            cached["next_attempt_at"] = now + MINIMUM[runtime]
            self.kv.set(key, cached)
            try:
                if runtime == "codex":
                    async with self.codex_factory(executable) as request:
                        account = (
                            await request("account/read", {"refreshToken": False})
                        ).get("account") or {}
                        current = identity(
                            runtime, account.get("email"), account.get("planType")
                        )
                        if current["account_key"] != expected_account_key:
                            raise UsageUnavailable("account_changed")
                        windows = codex_windows(
                            await request("account/rateLimits/read")
                        )
                else:
                    windows, observed_at, native_stale = self._claude_cached_usage(expected_account_key)
                cached = {
                    "windows": windows,
                    "fetched_at": datetime.fromtimestamp(observed_at if runtime == "claude_code" else now, UTC).isoformat(),
                    "stale": native_stale if runtime == "claude_code" else False,
                    "error_code": None,
                    "failures": 0,
                    "next_attempt_at": now + MINIMUM[runtime],
                }
            except Exception as exc:  # noqa: BLE001 -- sanitized failure, never propagate upstream bodies
                failures = cached.get("failures", 0) + 1
                cached.update(
                    stale=True,
                    failures=failures,
                    error_code=exc.code
                    if isinstance(exc, UsageUnavailable)
                    else "unavailable",
                    next_attempt_at=now + (MINIMUM[runtime] if runtime == "claude_code" else (300, 900, 1800)[min(failures - 1, 2)]),
                )
            self.kv.set(key, cached)
            return {**info, **cached, "windows": cached.get("windows", [])}


class AccountUsageRpc:
    def __init__(self, supervisor, host):
        self.supervisor, self.host, self.collector = supervisor, host, None
        self.codex_usage = None
        self.codex_broker_read_cache = None

    async def _manual_probe(self):
        from connector.runtimes.claude.usage_probe import (
            ParseError,
            fetch_usage,
            node_enabled,
            normalized_usage,
        )
        if not node_enabled(getattr(self.host, "connector_id", "")):
            return {"runtime": "claude_code", "errorCode": "unsupported_auth"}
        try:
            before = await self.collector.identify("claude_code")
            if not before.get("account_key"):
                return {"runtime": "claude_code", "errorCode": "account_unavailable"}
            if broker_executable("claude"):
                process = await asyncio.create_subprocess_exec(*claude_command(["--aa-usage-probe", self.host.connector_id]),
                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, limit=65536)
                try:
                    stdout, _ = await asyncio.wait_for(process.communicate(), 80)
                    if process.returncode or len(stdout) > 65536:
                        raise ValueError("probe unavailable")
                    payload = json.loads(stdout)
                finally:
                    if process.returncode is None:
                        process.kill()
                        await process.wait()
            else:
                payload = await asyncio.to_thread(fetch_usage, claude_command([]))
            after = await self.collector.identify("claude_code")
            if before["account_key"] != after.get("account_key"):
                return {"runtime": "claude_code", "errorCode": "account_changed"}
            result = {"runtime": "claude_code", "accountKey": after["account_key"], "planType": after.get("plan_type")}
            if payload.get("error_code"):
                result["errorCode"] = payload["error_code"] if payload["error_code"] in {"rate_limited", "auth_expired", "parse_error"} else "unavailable"
                if payload.get("detail") == "write_failed_after_refresh":
                    result["detail"] = "write_failed_after_refresh"
                if payload.get("parse_warnings"):
                    result["parseWarnings"] = payload["parse_warnings"]
                    result["detail"] = "; ".join(w["field"] + ": " + w["reason"] for w in payload["parse_warnings"])
                if "retry_after_seconds" in payload:
                    result["retryAfterSeconds"] = payload["retry_after_seconds"]
                if "retry_after_at" in payload:
                    result["retryAfterAt"] = payload["retry_after_at"]
                return result
            normalized = normalized_usage({w["kind"]: {"utilization": w["used_percent"], "resets_at": w["resets_at"]} for w in payload["windows"]})
            if payload.get("parse_warnings") or normalized.get("parse_warnings"):
                result["parseWarnings"] = payload.get("parse_warnings", []) + normalized.get("parse_warnings", [])
            result["windows"] = [{"kind": w["kind"], "usedPercent": w["used_percent"], "remainingPercent": 100 - w["used_percent"],
                "resetsAt": w["resets_at"], "windowDurationMins": 300 if w["kind"] == "five_hour" else 10080} for w in normalized["windows"]]
            return result
        except ParseError as error:
            return {"runtime": "claude_code", "errorCode": "parse_error", "detail": str(error), "parseWarnings": error.warnings}
        except Exception:  # noqa: BLE001 -- never propagate credential, CLI or HTTP details.
            return {"runtime": "claude_code", "errorCode": "unavailable"}

    async def dispatch(self, method, params):
        if method == "accountUsage.balance":
            entry = self.supervisor.entry_or_none(params.get("runtimeId"))
            if entry is None or entry.runtime_type != "dsh" or entry.runtime is None:
                return {"status": "unknown", "balances": [], "accountKey": None}
            native = getattr(entry.runtime, "native_runtime", entry.runtime)
            try:
                await asyncio.wait_for(native._ensure_client(), 2)
                return await native._client.request("getAccountBalance", {k: params[k] for k in ("externalSessionId", "sessionId") if k in params}, timeout=9)
            except Exception:  # noqa: BLE001 - credentials and upstream errors stay local
                return {"status": "unknown", "balances": [], "accountKey": None}
        runtime_id = params.get("runtimeId")
        entry = self.supervisor.entry_or_none(runtime_id)
        if entry is None or entry.runtime_type not in {"codex", "claude"}:
            return {
                "runtime": "codex",
                "errorCode": "unsupported_auth",
                "accountKey": None,
            }
        values = entry.requested_values or {}
        runtime = "claude_code" if entry.runtime_type == "claude" else "codex"
        if (
            values.get("modelGateway")
            or values.get("environment")
            or (values.get("codexHome")
                and Path(values["codexHome"]).resolve()
                != Path(effective_codex_home(None)).resolve())
        ):
            # Custom credential environments need explicit profile support; never read a different account.
            return {
                "runtime": runtime,
                "errorCode": "unsupported_auth",
                "accountKey": None,
            }
        if self.collector is None:
            self.collector = LocalAccountUsage(getattr(self.host, "account_usage_kv", self.host.runtime_kv))
        executable = values.get(
            "codexExecutablePath" if runtime == "codex" else "executablePath"
        )
        if method in {"codexUsage.read", "codexUsage.consume"}:
            from connector.runtimes.codex.usage import CodexUsage, broker_request

            unavailable = {"status": "unavailable", "outcome": "unavailable"}
            if runtime != "codex":
                return unavailable
            info = await self.collector.identify(runtime, executable)
            if not info.get("account_key") or info["account_key"] != params.get("accountKey"):
                return unavailable
            from connector.runtimes.codex.account_activity import running_executions

            if method == "codexUsage.consume" and params.get("automatic") is True:
                cache = self.codex_broker_read_cache
                if (not broker_executable("codex") or not cache or not isinstance(params.get("weeklyGuard"), dict)
                        or not 0 <= time.monotonic() - cache["at"] <= 120
                        or cache["accountKey"] != info["account_key"]
                        or not cache["reading"].get("consumptionIdentity")
                        or cache["reading"]["consumptionIdentity"] != params.get("expectedConsumptionIdentity")):
                    return {"outcome": "unavailable"}
                stamp = cache["reading"].get("_loginStamp")
                live = await running_executions(entry.runtime, info["account_key"], stamp)
                expected = params.get("executions")
                if not isinstance(expected, list) or not any(item in live for item in expected):
                    return {"outcome": "unavailable"}
                params = {**params, "_loginStamp": stamp}

            async def with_activity(reading):
                public = dict(reading)
                stamp = public.pop("_loginStamp", None)
                if method == "codexUsage.read" and params.get("includeRunning") is True:
                    public["runningExecutions"] = await running_executions(entry.runtime, info["account_key"], stamp)
                return public
            if broker_executable("codex"):
                cached = self.codex_broker_read_cache
                if method == "codexUsage.read" and cached and cached["accountKey"] == info["account_key"] and 0 <= time.monotonic() - cached["at"] < 60:
                    reading = cached["reading"]
                    if "ageSeconds" in reading:
                        age = reading["ageSeconds"]
                        if type(age) in {int, float} and math.isfinite(age) and age >= 0:
                            return await with_activity({**reading, "ageSeconds": age + time.monotonic() - cached["at"]})
                    return await with_activity(reading)
                if method == "codexUsage.consume":
                    self.codex_broker_read_cache = None
                started = time.monotonic()
                result = await broker_request(method, params)
                if method == "codexUsage.read":
                    # A login can change between identify and the provider response.
                    observed = result.get("consumptionIdentity")
                    if observed is not None and (
                        not isinstance(observed, dict) or observed.get("accountKey") != info["account_key"]
                    ):
                        self.codex_broker_read_cache = None
                        return unavailable
                    self.codex_broker_read_cache = {"accountKey": info["account_key"], "at": started, "reading": result}
                elif result.get("outcome") in {"reset", "already_used", "no_credit"}:
                    self.collector.kv.delete("account-usage/codex/" + info["account_key"])
                return await with_activity(result)
            if self.codex_usage is None:
                self.codex_usage = CodexUsage(getattr(self.host, "account_usage_kv", self.host.runtime_kv))
            if method == "codexUsage.read":
                return await with_activity(await self.codex_usage.read())
            result = await self.codex_usage.consume(
                info["account_key"], params.get("creditId"), params.get("idempotencyKey"),
                automatic=params.get("automatic") is True,
                expected_identity=params.get("expectedConsumptionIdentity"),
            )
            if result["outcome"] in {"reset", "already_used", "no_credit"}:
                self.collector.kv.delete("account-usage/codex/" + info["account_key"])
            return result
        if method == "accountUsage.probe":
            if runtime != "claude_code":
                return {"runtime": runtime, "errorCode": "unsupported_auth"}
            return await self._manual_probe()
        if method == "accountUsage.resume":
            from connector.runtimes.codex.account_activity import resume_login_matches
            from connector.runtimes.codex.sdk.client import CodexSdkClient

            unavailable = {"runtime": "codex", "errorCode": "unavailable", "stale": True}
            native = getattr(entry.runtime, "native_runtime", entry.runtime)
            client = getattr(native, "client", None)
            active = getattr(native, "_active_turn_ids", None)
            sid, thread = params.get("sessionId"), params.get("externalSessionId")
            if (runtime != "codex" or not isinstance(client, CodexSdkClient)
                    or not sid or not thread or active is None or sid in active):
                return unavailable
            state = native._session_states.get(sid)
            if state and state.external_session_id and state.external_session_id != thread:
                return unavailable
            # Read only the current login on this device. Do not select a
            # different profile or use the reset-credit endpoint to test it.
            key = (await self.collector.identify(runtime, executable)).get("account_key")
            if not key:
                return unavailable
            value = await self.collector.collect(runtime, key, executable)
            windows = value.get("windows")
            # Don't replace an idle login just to confirm another exhausted account.
            if (value.get("account_key") != key or value.get("stale") or value.get("error_code")
                    or not windows or not all(w.get("remaining_percent", 0) > 0 for w in windows)):
                return unavailable
            async with client.dispatch_login(active, for_resume=True):
                if sid in active or not await resume_login_matches(client, key):
                    return unavailable
        elif method == "accountUsage.identify":
            value = await self.collector.identify(runtime, executable)
        else:
            value = await self.collector.collect(
                runtime, params.get("accountKey"), executable
            )
        fields = {
            "runtime": "runtime",
            "account_key": "accountKey",
            "plan_type": "planType",
            "fetched_at": "fetchedAt",
            "next_attempt_at": "nextAttemptAt",
            "error_code": "errorCode",
            "stale": "stale",
            "windows": "windows",
        }
        result = {
            wire: value[local] for local, wire in fields.items() if local in value
        }
        if "windows" in result:
            fields = {
                "kind": "kind",
                "model_scope": "modelScope",
                "used_percent": "usedPercent",
                "remaining_percent": "remainingPercent",
                "resets_at": "resetsAt",
                "window_duration_mins": "windowDurationMins",
            }
            result["windows"] = [
                {
                    wire: window[local]
                    for local, wire in fields.items()
                    if local in window
                }
                for window in result["windows"]
            ]
        return result
