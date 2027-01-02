"""A-8a deterministic tests: synthetic bearer tokens, local files, fake supplier only."""

import asyncio
import base64
import hashlib
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import httpx
import pytest

from connector.core.json_kv import JsonKeyValueStore
from connector.runtimes.codex.usage import CodexUsage, broker_request
from connector.runtimes.codex.usage_protocol import (
    CREDITS_URL,
    USAGE_URL,
    consumption_identity,
    consumption_tokens,
    run,
)


def credentials(label="A", workspace=None, **changes):
    account = workspace or "workspace-" + label
    claims = {"https://api.openai.com/profile": {"email": label + "@example.invalid"},
              "https://api.openai.com/auth": {"chatgpt_account_id": account, "chatgpt_user_id": "user-" + label}}
    claims.update(changes)
    encode = lambda value: base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")
    return {"access_token": encode({"alg": "RS256"}) + "." + encode(claims) + ".synthetic-signature",
            "account_id": account}


def expected(label="A", workspace=None):
    return {"accountKey": hashlib.sha256(("codex\0" + label.casefold() + "@example.invalid").encode()).hexdigest(),
            "accountId": workspace or "workspace-" + label, "userId": "user-" + label}


def save(home, tokens):
    (home / "auth.json").write_text(json.dumps({"tokens": tokens}))


def command(identity=None, request_id="request-1", *, automatic=True):
    identity = identity if identity is not None else expected()
    return {"action": "consumeAutomatic" if automatic else "consume", "creditId": "card-1",
            "idempotencyKey": request_id, "expectedAccountKey": identity["accountKey"],
            "expectedConsumptionIdentity": identity}


class Supplier:
    def __init__(self, home):
        self.home = home
        self.requests = []
        self.before_verify = None
        self.after_verify = None
        self.before_debit = None
        self.unknown = False
        self.usage = {"account_id": "workspace-A", "user_id": "user-A"}
        self.lock = threading.Lock()

    def fetch(self, url, tokens, payload=None):
        # Tests verify the exact same immutable credential object reaches both calls.
        with self.lock:
            self.requests.append((url, tokens))
        if url == USAGE_URL:
            if self.before_verify:
                self.before_verify()
            response = dict(self.usage)
            if self.after_verify:
                self.after_verify()
            return response
        assert url == CREDITS_URL + "/consume"
        if self.before_debit:
            self.before_debit()
        if self.unknown:
            raise TimeoutError("synthetic ambiguous debit")
        return {"code": "reset"}

    @property
    def debits(self):
        return [tokens for url, tokens in self.requests if url.endswith("/consume")]


@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_CONNECTOR_PROFILE", "")
    save(tmp_path, credentials())
    return tmp_path, Supplier(tmp_path)


@pytest.mark.parametrize("switch", [None, "before_verification", "after_verification", "before_debit", "token_rotation"])
def test_standalone_uses_verified_immutable_snapshot_across_switches(local, switch):
    home, supplier = local
    if switch == "before_verification":
        supplier.before_verify = lambda: save(home, credentials("B"))
    elif switch == "after_verification":
        supplier.after_verify = lambda: save(home, credentials("B"))
    elif switch == "before_debit":
        supplier.before_debit = lambda: save(home, credentials("B"))
    elif switch == "token_rotation":
        supplier.after_verify = lambda: save(home, credentials(nonce="rotated"))
    assert run(command(), home=home, fetch=supplier.fetch) == {"outcome": "reset"}
    assert supplier.debits[0]["access_token"] == credentials()["access_token"]
    assert supplier.requests[0][1] is supplier.debits[0]
    with pytest.raises(TypeError):
        supplier.debits[0]["access_token"] = "changed"


@pytest.mark.parametrize("case", ["wrong_account", "switched_before_capture", "wrong_workspace", "wrong_user",
                                  "missing_identity", "missing_email", "opaque_token", "bad_signature", "bad_response"])
def test_standalone_refuses_unverified_or_mismatched_identity(local, case):
    home, supplier = local
    params = command()
    if case in {"wrong_account", "switched_before_capture"}:
        save(home, credentials("B"))
        supplier.usage = {"account_id": "workspace-B", "user_id": "user-B"}
    elif case == "wrong_workspace":
        save(home, credentials(workspace="workspace-other"))
        supplier.usage["account_id"] = "workspace-other"
    elif case == "wrong_user":
        supplier.usage["user_id"] = "user-B"
    elif case == "missing_identity":
        params.pop("expectedConsumptionIdentity")
    elif case == "missing_email":
        save(home, credentials(**{"https://api.openai.com/profile": {}}))
    elif case == "opaque_token":
        save(home, {"access_token": "opaque", "account_id": "workspace-A"})
    elif case == "bad_signature":
        # The real supplier authenticates the bearer; a rejected bearer never reaches POST.
        def denied(*args):
            raise PermissionError("synthetic supplier rejected signature")
        supplier.before_verify = denied
    elif case == "bad_response":
        supplier.usage = {}
    assert run(params, home=home, fetch=supplier.fetch) == {"outcome": "unavailable"}
    assert not supplier.debits


def test_legacy_automatic_action_cannot_silently_downgrade_to_manual(local):
    home, supplier = local
    params = command()
    params.update(action="consume", automatic=True)
    assert run(params, home=home, fetch=supplier.fetch) == {"outcome": "unavailable"}
    assert not supplier.requests


def test_unknown_result_is_durable_and_not_retried(local):
    home, supplier = local
    supplier.unknown = True
    for _ in range(2):
        assert run(command(), home=home, fetch=supplier.fetch) == {"outcome": "result_unknown"}
    assert len(supplier.debits) == 1


@pytest.mark.parametrize("manual", [False, True])
def test_multisession_and_manual_automatic_concurrency_share_one_receipt(local, manual):
    home, supplier = local
    params = [command(automatic=not manual or index % 2 == 0) for index in range(16)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        replies = list(pool.map(lambda value: run(value, home=home, fetch=supplier.fetch), params))
    assert all(value["outcome"] in {"reset", "result_unknown"} for value in replies)
    assert len(supplier.debits) == 1


def test_manual_opaque_credentials_keep_existing_behavior(local):
    home, supplier = local
    save(home, {"access_token": "legacy-fake-token"})
    assert run(command(automatic=False), home=home, fetch=supplier.fetch) == {"outcome": "reset"}
    assert len(supplier.debits) == 1
    assert all(url != USAGE_URL for url, _ in supplier.requests)


@pytest.mark.anyio
@pytest.mark.parametrize("switch", [False, True])
async def test_inprocess_path_verifies_and_debits_same_snapshot(local, switch):
    home, supplier = local
    if switch:
        supplier.after_verify = lambda: save(home, credentials("B"))

    def respond(request):
        assert request.headers["Authorization"] == "Bearer " + credentials()["access_token"]
        assert request.headers["ChatGPT-Account-Id"] == "workspace-A"
        body = supplier.fetch(str(request.url), consumption_tokens(credentials()))
        return httpx.Response(200, json=body)

    usage = CodexUsage(JsonKeyValueStore(home / "kv.json"), home=home, transport=httpx.MockTransport(respond))
    assert await usage.consume(expected()["accountKey"], "card-1", "request-1", automatic=True,
                               expected_identity=expected()) == {"outcome": "reset"}
    assert len(supplier.debits) == 1


@pytest.mark.anyio
async def test_inprocess_rejects_wrong_snapshot_before_post(local):
    home, supplier = local
    save(home, credentials("B"))
    supplier.usage = {"account_id": "workspace-B", "user_id": "user-B"}

    def respond(request):
        return httpx.Response(200, json=supplier.fetch(str(request.url), consumption_tokens(credentials("B"))))

    usage = CodexUsage(JsonKeyValueStore(home / "kv.json"), home=home, transport=httpx.MockTransport(respond))
    assert await usage.consume(expected()["accountKey"], "card-1", "request-1", automatic=True,
                               expected_identity=expected()) == {"outcome": "unavailable"}
    assert not supplier.debits


@pytest.mark.anyio
async def test_broker_uses_new_fail_closed_action_and_explicit_account(monkeypatch):
    import connector.runtimes.codex.usage as module
    seen = []

    async def communicate(payload):
        seen.append(json.loads(payload))
        return b'{"outcome":"unavailable"}', b''

    async def create(*args, **kwargs):
        return SimpleNamespace(communicate=communicate, returncode=0)

    monkeypatch.setattr(module, "codex_command", lambda *args: (["fake-helper"], {}))
    monkeypatch.setattr(asyncio, "create_subprocess_exec", create)
    await broker_request("codexUsage.consume", {"automatic": True, "accountKey": expected()["accountKey"],
                         "expectedConsumptionIdentity": expected(), "creditId": "card-1", "idempotencyKey": "request-1"})
    assert seen == [command()]


def test_new_receipts_remain_usable_after_old_helper_rollback(local):
    import runpy
    import sqlite3
    import subprocess

    home, supplier = local
    assert run(command(), home=home, fetch=supplier.fetch)["outcome"] == "reset"
    source = subprocess.check_output(["git", "show", "fc7f9129:connector/connector/runtimes/codex/usage_protocol.py"], text=True)
    legacy_path = home / "legacy-usage-protocol.py"
    legacy_path.write_text(source)
    legacy = runpy.run_path(str(legacy_path), run_name="isolated_legacy_helper")
    assert legacy["run"](command(automatic=False), home=home, fetch=supplier.fetch)["outcome"] == "reset"
    assert legacy["run"](command(request_id="manual-after-rollback", automatic=False), home=home,
                         fetch=supplier.fetch)["outcome"] == "reset"
    with sqlite3.connect(home / ".aa-reset-receipts.sqlite3") as db:
        assert [row[1] for row in db.execute("PRAGMA table_info(receipts)")] == ["request_id", "credit_id", "outcome"]
    assert len(supplier.debits) == 2


def test_legacy_receipt_cannot_authorize_a_new_automatic_debit(local):
    home, supplier = local
    assert run(command(automatic=False), home=home, fetch=supplier.fetch)["outcome"] == "reset"
    assert run(command(), home=home, fetch=supplier.fetch)["outcome"] == "result_unknown"
    assert len(supplier.debits) == 1


@pytest.mark.parametrize("change", [
    {"https://api.openai.com/profile": {}},
    {"https://api.openai.com/auth": {}},
    {"email": "different@example.invalid"},
])
def test_claims_alone_never_suffice_and_inconsistent_claims_fail(change):
    token = consumption_tokens(credentials(**change))
    assert consumption_identity(token, {}) is None
    assert consumption_identity(token, {"account_id": "workspace-A", "user_id": "user-A"}) is None


def test_read_supplies_verified_identity_for_server_and_does_not_expose_credentials(local):
    home, supplier = local
    reply = run({"action": "read"}, home=home, fetch=supplier.fetch)
    assert reply["consumptionIdentity"] == expected()
    assert credentials()["access_token"] not in json.dumps(reply)


@pytest.mark.anyio
@pytest.mark.parametrize("mixed", [False, True])
@pytest.mark.parametrize("ambiguous", [False, True])
async def test_inprocess_multisession_and_manual_concurrency_keep_one_debit(local, mixed, ambiguous):
    home, _ = local
    posts = []

    async def respond(request):
        assert request.headers["Authorization"] == "Bearer " + credentials()["access_token"]
        await asyncio.sleep(0.01)
        if str(request.url) == USAGE_URL:
            return httpx.Response(200, json={"account_id": "workspace-A", "user_id": "user-A"})
        posts.append(request)
        if ambiguous:
            raise httpx.ReadTimeout("synthetic uncertain debit", request=request)
        return httpx.Response(200, json={"code": "reset"})

    kv = JsonKeyValueStore(home / "kv.json")
    instances = [CodexUsage(kv, home=home, transport=httpx.MockTransport(respond)) for _ in range(8)]
    results = await asyncio.gather(*(instance.consume(expected()["accountKey"], "card-1", "shared-request",
        automatic=not mixed or index % 2 == 0, expected_identity=expected()) for index, instance in enumerate(instances)))
    assert len(posts) == 1
    assert all(result["outcome"] in {"reset", "result_unknown"} for result in results)
    assert await instances[0].consume(expected()["accountKey"], "card-1", "shared-request", automatic=True,
                                      expected_identity=expected()) in ({"outcome": "reset"}, {"outcome": "result_unknown"})
    assert len(posts) == 1


def test_old_helper_rejects_new_automatic_action_without_debit(local):
    import runpy
    import subprocess

    home, supplier = local
    source = subprocess.check_output(["git", "show", "fc7f9129:connector/connector/runtimes/codex/usage_protocol.py"], text=True)
    path = home / "old-helper.py"
    path.write_text(source)
    legacy = runpy.run_path(str(path), run_name="isolated_legacy_helper")
    with pytest.raises(ValueError, match="invalid_request"):
        legacy["run"](command(), home=home, fetch=supplier.fetch)
    assert not supplier.requests


@pytest.mark.parametrize("case", ["normal", "refilled", "moved", "wrong_type", "wrong_stamp", "no_card", "too_soon"])
def test_guard_rechecks_provider_window_credit_and_credential_file(local, case):
    import time
    home, supplier = local
    reset = int(time.time()) + 4 * 86400
    window = {"limit_window_seconds": 604800, "used_percent": 99, "reset_at": reset}
    card = {"id": "card-1", "status": "available", "reset_type": "codex_rate_limits"}
    supplier.usage.update(rate_limit={"secondary_window": window},
                          rate_limit_reset_credits={"available_count": 1, "credits": [card]})
    observed = run({"action": "read", "observe": True}, home=home, fetch=supplier.fetch)
    guard = {"resetsAt": reset * 1000, "remainingPercent": 1, "minHours": 48}
    request = dict(command(), expectedStamp=observed["_loginStamp"], weeklyGuard=guard)
    if case == "refilled":
        window["used_percent"] = 10
    if case == "moved":
        window["reset_at"] -= 1
    if case == "wrong_type":
        card["reset_type"] = "other"
    if case == "wrong_stamp":
        request["expectedStamp"] = [0, 1, 2, 3]
    if case == "no_card":
        card["status"] = "redeemed"
    if case == "too_soon":
        guard["minHours"] = 120
    assert run(request, home=home, fetch=supplier.fetch)["outcome"] == ("reset" if case == "normal" else "unavailable")
    assert len(supplier.debits) == int(case == "normal")
