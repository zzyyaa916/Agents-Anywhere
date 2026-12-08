"""TA-06: tokens are never signed or accepted with an empty or published secret."""

from __future__ import annotations

import pytest

from agent_server.core import auth

UNSAFE = ["", "   ", "short-secret", *sorted(auth.PUBLIC_SECRETS), " agent-server-dev-secret "]
SAFE = "a" * 16 + "0123456789abcdef"


@pytest.fixture
def no_dev_flag(monkeypatch):
    monkeypatch.delenv(auth.INSECURE_DEV_SECRET_FLAG, raising=False)


@pytest.mark.parametrize("value", UNSAFE)
def test_unsafe_secret_refuses_to_sign(monkeypatch, no_dev_flag, value):
    monkeypatch.setenv("AGENT_SERVER_SECRET", value)
    for sign in (
        lambda: auth.create_user_access_token("u1"),
        lambda: auth.create_signed_token("k", {}, 60),
        lambda: auth.create_connector_access_token("c1", credential_hash="h"),
    ):
        with pytest.raises(auth.ServerSecretUnsafeError):
            sign()
    with pytest.raises(auth.ServerSecretUnsafeError):
        auth.require_server_secret()


def test_missing_secret_refuses_to_sign(monkeypatch, no_dev_flag):
    monkeypatch.delenv("AGENT_SERVER_SECRET", raising=False)
    with pytest.raises(auth.ServerSecretUnsafeError):
        auth.create_user_access_token("u1")


@pytest.mark.parametrize("value", ["", *sorted(auth.PUBLIC_SECRETS)])
def test_tokens_forged_with_public_or_empty_key_are_rejected(monkeypatch, no_dev_flag, value):
    # A token an attacker signs with a published key, presented to a Server that
    # is (mis)configured with that same key, must still not authenticate.
    monkeypatch.setenv("AGENT_SERVER_SECRET", value)
    monkeypatch.setenv(auth.INSECURE_DEV_SECRET_FLAG, "1")
    user = auth.create_user_access_token("u1")
    signed = auth.create_signed_token("k", {"a": 1}, 60)
    conn = auth.create_connector_access_token("c1", credential_hash="h")
    monkeypatch.delenv(auth.INSECURE_DEV_SECRET_FLAG)
    assert auth.verify_user_access_token(user) is None
    assert auth.verify_signed_token("k", signed) is None
    assert auth.verify_connector_access_token(conn, credential_hash="h") is None


def test_safe_secret_signs_and_verifies(monkeypatch, no_dev_flag):
    monkeypatch.setenv("AGENT_SERVER_SECRET", SAFE)
    auth.require_server_secret()
    assert auth.verify_user_access_token(auth.create_user_access_token("u1")) == "u1"
    assert auth.verify_signed_token("k", auth.create_signed_token("k", {"a": 1}, 60))["a"] == 1
    token = auth.create_connector_access_token("c1", credential_hash="h")
    assert auth.verify_connector_access_token(token, credential_hash="h") == "c1"


def test_token_from_old_secret_is_rejected_after_rotation(monkeypatch, no_dev_flag):
    monkeypatch.setenv("AGENT_SERVER_SECRET", SAFE)
    token = auth.create_user_access_token("u1")
    monkeypatch.setenv("AGENT_SERVER_SECRET", "b" * 40)
    assert auth.verify_user_access_token(token) is None


def test_existing_safe_secret_keeps_old_tokens_valid(monkeypatch, no_dev_flag):
    # Upgrade compatibility: a deployment that already had a safe secret keeps
    # its users and Connectors signed in.
    import base64
    import hashlib
    import hmac
    import json
    import time
    monkeypatch.setenv("AGENT_SERVER_SECRET", SAFE)
    b = lambda raw: base64.urlsafe_b64encode(raw).decode().rstrip("=")
    signing = b(json.dumps({"alg": "HS256", "typ": "JWT"}).encode()) + "." + b(
        json.dumps({"sub": "u1", "exp": int(time.time()) + 60}).encode())
    legacy = signing + "." + b(hmac.new(SAFE.encode(), signing.encode(), hashlib.sha256).digest())
    assert auth.verify_user_access_token(legacy) == "u1"


def test_dev_flag_is_explicit_and_isolated(monkeypatch):
    monkeypatch.delenv("AGENT_SERVER_SECRET", raising=False)
    monkeypatch.setenv(auth.INSECURE_DEV_SECRET_FLAG, "true")  # only exactly "1"
    with pytest.raises(auth.ServerSecretUnsafeError):
        auth.require_server_secret()
    monkeypatch.setenv(auth.INSECURE_DEV_SECRET_FLAG, "1")
    auth.require_server_secret()
    assert auth.verify_user_access_token(auth.create_user_access_token("u1")) == "u1"


def test_server_refuses_to_start_with_unsafe_secret(monkeypatch, no_dev_flag):
    from agent_server.app import create_app

    monkeypatch.setenv("AGENT_SERVER_SECRET", "agent-server-dev-secret")
    with pytest.raises(auth.ServerSecretUnsafeError):
        create_app()


def test_email_code_hash_never_uses_public_secret(monkeypatch, no_dev_flag):
    from agent_server.infra.repositories import email_accounts

    monkeypatch.setenv("AGENT_SERVER_SECRET", "")
    with pytest.raises(auth.ServerSecretUnsafeError):
        email_accounts._code_hash("n", "123456")
