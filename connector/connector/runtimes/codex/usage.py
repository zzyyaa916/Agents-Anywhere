"""Connector-side Antumi Codex usage port; Apache-2.0, see licenses/antumi-NOTICE.

Adapted from flyhero/antumi 6f19793a6f04229c949508dff558dadc7e4a1f88,
packages/core/src/agents/codex/{codex-usage,codex-auth}.ts.
Changes: Python, native profile isolation, sanitized failures and durable receipts.
Credentials and upstream response bodies must never leave this module.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from pathlib import Path

import httpx

from connector.core.fork_profile import fork_enabled, validate_fork_environment
from connector.native_cli import codex_command
from connector.runtimes.codex.usage_protocol import (
    CREDITS_URL,
    USAGE_URL,
    CodexUsageUnavailable,
    consume_request,
    consumption_identity,
    consumption_tokens,
    parse_codex_usage,
    parse_consume_outcome,
    parse_reset_credits,
    read_auth,
    valid_consumption_identity,
)


async def broker_request(method, params):
    command, environment = await asyncio.to_thread(codex_command, ["--aa-codex-usage"])
    payload = {"action": "read" if method == "codexUsage.read" else "consume"}
    if payload["action"] == "read" and params.get("includeRunning") is True:
        payload["observe"] = True
    if payload["action"] == "consume":
        payload.update(creditId=params.get("creditId"), idempotencyKey=params.get("idempotencyKey"))
        if params.get("automatic") is True:
            if "weeklyGuard" in params:
                payload.update(weeklyGuard=params["weeklyGuard"], expectedStamp=params["_loginStamp"])
            payload.update(action="consumeAutomatic", expectedAccountKey=params.get("accountKey"),
                           expectedConsumptionIdentity=params.get("expectedConsumptionIdentity"))
    process = await asyncio.create_subprocess_exec(*command, env=environment,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, limit=2 * 1024 * 1024)
    try:
        output, _ = await asyncio.wait_for(process.communicate(json.dumps(payload).encode()), 65)
        if process.returncode or len(output) > 1024 * 1024:
            raise CodexUsageUnavailable("broker_update_required")
        return json.loads(output)
    except (ValueError, TimeoutError):
        return {"status": "unavailable", "outcome": "result_unknown" if payload["action"] != "read" else "unavailable"}
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()


class CodexUsage:
    def __init__(self, kv, *, home=None, transport=None, clock=time.time, monotonic=time.monotonic):
        self.kv = kv
        self.home = (
            Path(home)
            if home is not None
            else Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
        )
        self.transport, self.clock = transport, clock
        self.monotonic = monotonic
        self.cached_at_monotonic = None
        self.lock = asyncio.Lock()
        self.cached = None
        self.cached_identity = None

    async def auth(self):
        if fork_enabled():
            validate_fork_environment()
        auth = await asyncio.to_thread(read_auth, self.home)
        if not auth or auth["type"] != "chatgpt":
            raise CodexUsageUnavailable("unsupported_auth")
        return auth["tokens"]

    async def fetch(self, url, tokens, payload=None):
        headers = {
            "Authorization": "Bearer " + tokens["access_token"],
            "User-Agent": "codex-cli",
            "OpenAI-Beta": "codex-1",
            "originator": "Codex Desktop",
        }
        if isinstance(tokens.get("account_id"), str):
            headers["ChatGPT-Account-Id"] = tokens["account_id"]
        try:
            async with httpx.AsyncClient(
                transport=self.transport, timeout=30, follow_redirects=False
            ) as client:
                response = await client.request(
                    "POST" if payload is not None else "GET",
                    url,
                    headers=headers,
                    **({"json": payload} if payload is not None else {}),
                )
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError):
            raise CodexUsageUnavailable("upstream_unavailable") from None

    async def read(self):
        try:
            tokens = consumption_tokens(await self.auth())
            cache_key = hashlib.sha256(
                (str(tokens.get("account_id")) + tokens["access_token"]).encode()
            ).hexdigest()
            if (
                self.cached_identity == cache_key
                and self.cached
                and self.cached_at_monotonic is not None
                and 0 <= self.monotonic() - self.cached_at_monotonic < 60
            ):
                return {**self.cached, "ageSeconds": self.monotonic() - self.cached_at_monotonic}
            started = self.monotonic()
            raw_usage = await self.fetch(USAGE_URL, tokens)
            usage = parse_codex_usage(raw_usage)
            identity = consumption_identity(tokens, raw_usage)
            credits = usage["resetCredits"]
            if credits is None or (credits["available"] > 0 and not credits["credits"]):
                try:
                    credits = (
                        parse_reset_credits(await self.fetch(CREDITS_URL, tokens))
                        or credits
                    )
                except CodexUsageUnavailable:
                    pass
            self.cached = {
                **usage,
                "resetCredits": credits,
                "status": "available" if credits is not None else "unavailable",
                "fetchedAt": int(self.clock() * 1000),
                **({"consumptionIdentity": identity} if identity is not None else {}),
            }
            self.cached_identity = cache_key
            self.cached_at_monotonic = started
            return {**self.cached, "ageSeconds": self.monotonic() - started}
        except (CodexUsageUnavailable, OSError, TypeError, KeyError, AttributeError):
            return {
                "status": "unavailable",
                "windows": [],
                "resetCredits": None,
                "fetchedAt": int(self.clock() * 1000),
            }

    async def consume(self, account_key, credit_id, request_id, *, automatic=False, expected_identity=None):
        payload = consume_request(request_id, credit_id)
        digest = hashlib.sha256((account_key + "\0" + request_id).encode()).hexdigest()
        key = "codex-reset/" + digest
        async with self.lock:
            if automatic:
                if not valid_consumption_identity(expected_identity, account_key):
                    return {"outcome": "unavailable"}
                expected_identity = dict(expected_identity)
            previous = self.kv.get(key)
            if previous:
                if previous["creditId"] != credit_id:
                    raise CodexUsageUnavailable("idempotency_conflict")
                return {"outcome": "result_unknown" if automatic and previous.get("consumptionIdentity") != expected_identity else previous["outcome"]}
            try:
                tokens = consumption_tokens(await self.auth())
                if automatic and consumption_identity(tokens, await self.fetch(USAGE_URL, tokens)) != expected_identity:
                    return {"outcome": "unavailable"}
            except CodexUsageUnavailable:
                return {"outcome": "unavailable"}
            # Persist before sending; a crash/timeout never authorizes a second debit.
            receipt = {"creditId": credit_id, "outcome": "result_unknown",
                       **({"consumptionIdentity": dict(expected_identity)} if automatic else {})}
            previous = self.kv.set_if_absent(key, receipt)
            if previous:
                if previous["creditId"] != credit_id:
                    raise CodexUsageUnavailable("idempotency_conflict")
                return {"outcome": "result_unknown" if automatic and previous.get("consumptionIdentity") != expected_identity else previous["outcome"]}
            try:
                receipt["outcome"] = parse_consume_outcome(
                    await self.fetch(CREDITS_URL + "/consume", tokens, payload)
                )
            except CodexUsageUnavailable:
                pass
            self.kv.set(key, receipt)
            self.cached = None
            return {"outcome": receipt["outcome"]}
