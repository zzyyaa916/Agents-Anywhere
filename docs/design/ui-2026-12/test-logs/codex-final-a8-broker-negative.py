"""Negative investigation: fake credentials + fake supplier, never network/debit."""
import json
import tempfile
from pathlib import Path

from connector.runtimes.codex.usage_protocol import run

with tempfile.TemporaryDirectory(prefix="aa-a8-broker-negative-") as directory:
    home = Path(directory)
    (home / "auth.json").write_text(json.dumps({"tokens": {"access_token": "fake-account-B-token", "account_id": "fake-account-B"}}))
    calls = []

    def supplier(url, tokens, payload=None):
        assert tokens["access_token"] == "fake-account-B-token"
        calls.append(tokens["account_id"])
        return {"code": "reset"}

    result = run({"action": "consume", "creditId": "fake-card", "idempotencyKey": "fake-request",
                  "accountKey": "a" * 64, "automatic": True}, home=home, fetch=supplier)
    print(json.dumps({"scope": "synthetic only; no network", "expectedAccount": "synthetic-A",
                      "credentialAccount": "synthetic-B", "supplierCalls": calls, "outcome": result}, sort_keys=True), flush=True)
    assert calls == [], "DEFECT: helper consumed with B credentials despite expected A; expected-account fields were ignored"
