"""Connector-side Antumi Codex usage port; Apache-2.0, see licenses/antumi-NOTICE.

Adapted from flyhero/antumi 6f19793a6f04229c949508dff558dadc7e4a1f88,
packages/core/src/agents/codex/{codex-usage,codex-auth}.ts.
Changes: Python, native profile isolation, sanitized failures and durable receipts.
Credentials and upstream response bodies must never leave this module.
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import re
import sqlite3
import sys
import time
import tomllib
import urllib.request
from datetime import datetime
from pathlib import Path
from types import MappingProxyType

USAGE_URL = "https://chatgpt.com/backend-api/wham/usage"
CREDITS_URL = "https://chatgpt.com/backend-api/wham/rate-limit-reset-credits"
OUTCOMES = {
    "reset": "reset",
    "nothing_to_reset": "nothing_to_reset",
    "no_credit": "no_credit",
    "already_redeemed": "already_used",
}
WINDOWS = {300: "five_hour", 1440: "daily", 10080: "weekly", 43200: "monthly"}


class CodexUsageUnavailable(ValueError):
    pass


def timestamp(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        numeric = float(value)
        if math.isfinite(numeric):
            return numeric * 1000 if numeric < 10_000_000_000 else numeric
    except (ValueError, TypeError, OverflowError):
        pass
    try:
        parsed = datetime.fromisoformat(value)
        return parsed.timestamp() * 1000 if parsed.tzinfo else None
    except (ValueError, TypeError, AttributeError, OverflowError):
        return None


def parse_reset_credits(body):
    if not isinstance(body, dict):
        return None
    credits = body.get("credits")
    if not isinstance(credits, list) or any(not isinstance(c, dict) for c in credits):
        credits = None
    if credits and any(
        (c.get("status") is not None and not isinstance(c["status"], str))
        or (
            c.get("expires_at") is not None
            and (
                isinstance(c["expires_at"], bool)
                or not isinstance(c["expires_at"], (str, int, float))
            )
        )
        for c in credits
    ):
        credits = None
    available = [
        c
        for c in credits or []
        if isinstance(c.get("status"), str) and c["status"].lower() == "available"
    ]
    count = body.get("available_count")
    if (
        isinstance(count, bool)
        or not isinstance(count, (int, float))
        or not math.isfinite(count)
    ):
        count = len(available) if credits is not None else None
    if count is None:
        return None
    listed = []
    for credit in available:
        expires_at = timestamp(credit.get("expires_at"))
        if credit.get("expires_at") is not None and expires_at is None:
            continue
        listed.append(
            {
                **(
                    {"id": credit["id"]}
                    if isinstance(credit.get("id"), str) and credit["id"]
                    else {}
                ),
                "expiresAt": expires_at,
                "label": credit["title"].strip() or None
                if isinstance(credit.get("title"), str)
                else None,
                "status": "available",
                "clears": ["five_hour", "weekly"],
            }
        )
    listed.sort(
        key=lambda c: c["expiresAt"] if c["expiresAt"] is not None else float("inf")
    )
    return {"available": max(0, math.floor(count)), "credits": listed}


def parse_codex_usage(body):
    result = {"windows": [], "plan": None, "resetCredits": None}
    if not isinstance(body, dict):
        return result
    if body.get("plan_type") is not None and not isinstance(body["plan_type"], str):
        return result
    rate = body.get("rate_limit")
    if rate is not None and not isinstance(rate, dict):
        return result
    result["plan"] = (
        body.get("plan_type") if isinstance(body.get("plan_type"), str) else None
    )
    result["resetCredits"] = parse_reset_credits(body.get("rate_limit_reset_credits"))
    for slot, fallback in (("primary_window", 300), ("secondary_window", 10080)):
        raw = (rate or {}).get(slot)
        if not isinstance(raw, dict):
            continue
        used = raw.get("used_percent")
        if (
            isinstance(used, bool)
            or not isinstance(used, (int, float))
            or not math.isfinite(used)
        ):
            continue
        seconds = raw.get("limit_window_seconds")
        reset = raw.get("reset_at")
        if any(
            v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)))
            for v in (seconds, reset)
        ):
            continue
        minutes = (
            math.ceil(seconds / 60)
            if isinstance(seconds, (int, float))
            and not isinstance(seconds, bool)
            and math.isfinite(seconds)
            and seconds > 0
            else None
        )
        duration = next(
            (m for m in WINDOWS if minutes is not None and abs(minutes - m) <= 1),
            fallback,
        )
        resets_at = (
            reset * 1000
            if isinstance(reset, (int, float))
            and not isinstance(reset, bool)
            and math.isfinite(reset)
            and reset
            else None
        )
        used = min(100, max(0, used))
        result["windows"].append(
            {
                "kind": WINDOWS[duration],
                "usedPercent": used,
                "remainingPercent": 100 - used,
                "windowDurationMins": duration,
                "resetsAt": resets_at,
                "resetTimeSource": "provider" if resets_at is not None else None,
            }
        )
    return result


def consume_request(request_id, credit_id):
    if not all(
        isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,256}", v)
        for v in (request_id, credit_id)
    ):
        raise CodexUsageUnavailable("invalid_request")
    return {
        "redeem_request_id": request_id,
        "credit_id": credit_id,
        "credit_type": "usage_limit",
    }


def parse_consume_outcome(body):
    code = body.get("code") if isinstance(body, dict) else None
    if not isinstance(code, str) or code not in OUTCOMES:
        raise CodexUsageUnavailable("unrecognized_consume_result")
    return OUTCOMES[code]


def read_auth(home):
    """Inspect the selected account only; never borrow another native profile."""
    config_path = home / "config.toml"
    if config_path.is_symlink() or (home / "auth.json").is_symlink():
        return None
    try:
        config = tomllib.loads(config_path.read_text()) if config_path.exists() else {}
    except (OSError, ValueError):
        # A malformed active provider cannot safely be treated as official OAuth.
        return None
    profiles = config.get("profiles", {})
    providers = config.get("model_providers", {})
    if not isinstance(profiles, dict) or not isinstance(providers, dict):
        return None
    profile = profiles.get(config.get("profile"), {})
    if not isinstance(profile, dict):
        return None
    provider_id = profile.get("model_provider", config.get("model_provider", "openai"))
    if not isinstance(provider_id, str):
        return None
    provider = providers.get(provider_id)
    if isinstance(provider, dict) and not provider.get(
        "requires_openai_auth", provider_id == "openai"
    ):
        env_key = provider.get("env_key")
        if env_key:
            return (
                {"type": "api-key"}
                if isinstance(env_key, str) and os.environ.get(env_key, "").strip()
                else None
            )
        if provider.get("experimental_bearer_token") or provider.get("base_url"):
            return {"type": "api-key"}
    try:
        auth = json.loads((home / "auth.json").read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(auth, dict):
        return None
    if isinstance(auth.get("OPENAI_API_KEY"), str) and auth["OPENAI_API_KEY"].strip():
        return {"type": "api-key"}
    tokens = auth.get("tokens")
    if (
        isinstance(tokens, dict)
        and isinstance(tokens.get("access_token"), str)
        and tokens["access_token"].strip()
    ):
        return {"type": "chatgpt", "tokens": tokens}
    return None


def consumption_tokens(tokens):
    # Freeze precisely the credentials used by both verification and debit.
    return MappingProxyType({"access_token": tokens["access_token"], "account_id": tokens.get("account_id")})


def consumption_identity(tokens, authenticated_usage):
    """Extract only after the supplier accepted this exact bearer; decoding is not verification."""
    try:
        token = tokens["access_token"]
        if not isinstance(token, str) or len(token) > 32768:
            return None
        parts = token.split(".")
        if len(parts) != 3 or not all(parts):
            return None

        def unique_pairs(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("duplicate claim")
                result[key] = value
            return result

        def decode(part):
            return json.loads(base64.b64decode(part + "=" * (-len(part) % 4), altchars=b"-_", validate=True),
                              object_pairs_hook=unique_pairs)

        header, claims = decode(parts[0]), decode(parts[1])
        if not isinstance(header, dict) or header.get("alg") not in {"RS256", "ES256"} or not isinstance(claims, dict):
            return None
        auth = claims.get("https://api.openai.com/auth")
        profile = claims.get("https://api.openai.com/profile") or {}
        if not isinstance(auth, dict) or not isinstance(profile, dict) or not isinstance(authenticated_usage, dict):
            return None
        email = claims.get("email") or profile.get("email")
        account_id = tokens.get("account_id")
        user_id = auth.get("chatgpt_user_id") or auth.get("user_id")
        if any(not isinstance(value, str) or not value or value.strip() != value or len(value) > 512
               for value in (email, account_id, user_id)):
            return None
        if (claims.get("email") and profile.get("email")
                and claims["email"].casefold() != profile["email"].casefold()):
            return None
        if (auth.get("chatgpt_account_id") != account_id
                or authenticated_usage.get("account_id") != account_id
                or authenticated_usage.get("user_id") != user_id):
            return None
        return {"accountKey": hashlib.sha256(("codex\0" + email.casefold()).encode()).hexdigest(),
                "accountId": account_id, "userId": user_id}
    except (ValueError, TypeError, KeyError, AttributeError):
        return None


def valid_consumption_identity(identity, account_key):
    return (isinstance(account_key, str) and re.fullmatch(r"[0-9a-f]{64}", account_key) is not None
            and isinstance(identity, dict) and set(identity) == {"accountKey", "accountId", "userId"}
            and identity["accountKey"] == account_key
            and all(isinstance(identity[key], str) and 0 < len(identity[key]) <= 512
                    and identity[key].strip() == identity[key] for key in ("accountId", "userId")))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_usage_json(url, tokens, payload=None):
    if url not in {USAGE_URL, CREDITS_URL, CREDITS_URL + "/consume"}:
        raise CodexUsageUnavailable("invalid_request")
    headers = {"Authorization": "Bearer " + tokens["access_token"], "User-Agent": "codex-cli",
        "OpenAI-Beta": "codex-1", "originator": "Codex Desktop"}
    if isinstance(tokens.get("account_id"), str):
        headers["ChatGPT-Account-Id"] = tokens["account_id"]
    if payload is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, headers=headers,
        data=json.dumps(payload).encode() if payload is not None else None)
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=30) as response:
        raw = response.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise CodexUsageUnavailable("response_too_large")
    return json.loads(raw)


def login_stamp(home):
    try:
        s = (home / "auth.json").lstat()
        return [s.st_dev, s.st_ino, s.st_ctime_ns, s.st_size]
    except OSError:
        return None


def weekly_guard(raw, guard, credit_id, now, tokens, fetch):
    if not isinstance(guard, dict):
        return False
    threshold, hours = guard.get("remainingPercent"), guard.get("minHours")
    reset = guard.get("resetsAt")
    if (type(threshold) is not int or not 0 <= threshold <= 10 or type(hours) is not int
            or not 0 <= hours <= 120 or type(reset) not in (int, float)
            or not math.isfinite(reset) or reset <= now or reset < now + hours * 3600000):
        return False
    windows = raw.get("rate_limit") or {}
    if not any(isinstance(w, dict) and w.get("limit_window_seconds") == 604800
               and type(w.get("reset_at")) in (int, float) and w["reset_at"] * 1000 == reset
               and type(w.get("used_percent")) in (int, float) and 100 - threshold <= w["used_percent"] <= 100
               for w in (windows.get("primary_window"), windows.get("secondary_window"))):
        return False
    credits = raw.get("rate_limit_reset_credits")
    if not isinstance(credits, dict) or not credits.get("credits"):
        credits = fetch(CREDITS_URL, tokens)
    parsed = parse_reset_credits(credits)
    return bool(parsed and parsed["available"] > 0
                and any(c.get("id") == credit_id and c.get("reset_type") in {"codex_rate_limits", "codexRateLimits"}
                        for c in credits.get("credits") or [])
                and any(c.get("id") == credit_id and (c["expiresAt"] is None or c["expiresAt"] > now)
                        for c in parsed["credits"]))


def run(payload, *, home=None, fetch=fetch_usage_json):
    """Standalone fixed-identity helper; no Connector/third-party imports."""
    if not isinstance(payload, dict) or payload.get("action") not in {"read", "consume", "consumeAutomatic"}:
        raise CodexUsageUnavailable("invalid_request")
    if payload["action"] == "consume" and payload.get("automatic") is True:
        return {"outcome": "unavailable"}
    home = Path(home) if home is not None else Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    stamp = login_stamp(home)
    auth = read_auth(home)
    if not auth or auth["type"] != "chatgpt":
        return {"status": "unavailable", "outcome": "unavailable", "windows": [], "resetCredits": None}
    tokens = consumption_tokens(auth["tokens"])
    automatic = payload["action"] == "consumeAutomatic"
    expected = payload.get("expectedConsumptionIdentity")
    if automatic and not valid_consumption_identity(expected, payload.get("expectedAccountKey")):
        return {"outcome": "unavailable"}
    if payload["action"] == "read":
        started = time.monotonic()
        raw_usage = fetch(USAGE_URL, tokens)
        usage = parse_codex_usage(raw_usage)
        identity = consumption_identity(tokens, raw_usage)
        credits = usage["resetCredits"]
        if credits is None or (credits["available"] > 0 and not credits["credits"]):
            try:
                credits = parse_reset_credits(fetch(CREDITS_URL, tokens)) or credits
            except Exception:  # noqa: BLE001, S110 -- Optional credits must not hide a valid usage reading.
                pass
        return {**usage, "resetCredits": credits, "status": "available" if credits is not None else "unavailable",
            "fetchedAt": int(time.time() * 1000), "ageSeconds": time.monotonic() - started,
            **({"consumptionIdentity": identity} if identity is not None else {}),
            **({"_loginStamp": stamp} if payload.get("observe") is True and identity and stamp
               and login_stamp(home) == stamp else {})}
    if automatic:
        try:
            raw = fetch(USAGE_URL, tokens)
            if consumption_identity(tokens, raw) != expected:
                return {"outcome": "unavailable"}
            if "weeklyGuard" in payload and (
                not stamp or stamp != payload.get("expectedStamp")
                or not weekly_guard(raw, payload["weeklyGuard"], payload.get("creditId"), time.time() * 1000, tokens, fetch)
                or login_stamp(home) != stamp
            ):
                return {"outcome": "unavailable"}
        except Exception:  # noqa: BLE001 -- unverified credentials never authorize an automatic debit.
            return {"outcome": "unavailable"}
    request = consume_request(payload.get("idempotencyKey"), payload.get("creditId"))
    if automatic and "weeklyGuard" in payload:
        # The native redemption API accepts a request identifier and an explicit credit ID.
        request.pop("credit_type", None)
    path = home / ".aa-reset-receipts.sqlite3"
    if path.is_symlink():
        raise CodexUsageUnavailable("unsafe_receipt_file")
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    os.close(fd)
    with sqlite3.connect(path, timeout=5) as database:
        database.execute("CREATE TABLE IF NOT EXISTS receipts (request_id TEXT PRIMARY KEY, credit_id TEXT NOT NULL, outcome TEXT NOT NULL)")
        database.execute("CREATE TABLE IF NOT EXISTS receipt_identities (request_id TEXT PRIMARY KEY, identity TEXT NOT NULL)")
        database.execute("BEGIN IMMEDIATE")
        binding = json.dumps(expected, sort_keys=True) if automatic else None
        previous = database.execute("SELECT r.credit_id, r.outcome, i.identity FROM receipts r LEFT JOIN receipt_identities i USING (request_id) WHERE r.request_id = ?",
                                    (payload["idempotencyKey"],)).fetchone()
        if previous:
            if previous[0] != payload["creditId"]:
                raise CodexUsageUnavailable("idempotency_conflict")
            return {"outcome": "result_unknown" if automatic and previous[2] != binding else previous[1]}
        database.execute("INSERT INTO receipts (request_id, credit_id, outcome) VALUES (?, ?, 'result_unknown')",
                         (payload["idempotencyKey"], payload["creditId"]))
        if binding is not None:
            database.execute("INSERT INTO receipt_identities VALUES (?, ?)", (payload["idempotencyKey"], binding))
        database.commit()
        outcome = "result_unknown"
        try:
            outcome = parse_consume_outcome(fetch(CREDITS_URL + "/consume", tokens, request))
        except Exception:  # noqa: BLE001, S110 -- Keep the durable unknown receipt; never repeat a debit.
            pass
        database.execute("UPDATE receipts SET outcome = ? WHERE request_id = ?", (outcome, payload["idempotencyKey"]))
    return {"outcome": outcome}


def main():
    try:
        text = sys.stdin.read(8193)
        if len(text) > 8192:
            raise CodexUsageUnavailable("invalid_request")
        result = run(json.loads(text))
    except Exception:  # noqa: BLE001 -- never print credentials, native paths or upstream response bodies.
        result = {"status": "unavailable", "outcome": "unavailable"}
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()


