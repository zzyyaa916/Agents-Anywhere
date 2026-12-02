import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from connector.account_usage import AccountUsageRpc
from connector.runtime_protocol.token_usage import publish, publish_claude


@pytest.mark.parametrize("runtime", ["codex", "claude", "dsh"])
def test_billable_unit_identity_is_stable_and_invalid_usage_skipped(runtime):
    host = SimpleNamespace(timeline_item_upsert=AsyncMock())
    for _ in range(2):
        asyncio.run(
            publish(host, "s", runtime, "unit", {"inputTokens": 10, "outputTokens": 3})
        )
    a, b = [c.args[0] for c in host.timeline_item_upsert.call_args_list]
    assert (
        a.id == b.id
        and a.content_hash == b.content_hash
        and a.source["itemType"] == "token_usage"
    )
    asyncio.run(publish(host, "s", runtime, "bad", {"inputTokens": True}))
    asyncio.run(publish(host, "s", runtime, "missing", {}))
    assert host.timeline_item_upsert.await_count == 2


def test_claude_per_model_counters_do_not_duplicate_aggregate():
    host = SimpleNamespace(timeline_item_upsert=AsyncMock())
    asyncio.run(
        publish_claude(
            host,
            "s",
            "turn",
            {
                "usage": {"input_tokens": 999},
                "model_usage": {
                    "sonnet": {
                        "inputTokens": 20,
                        "outputTokens": 7,
                        "cacheReadInputTokens": 10,
                        "cacheCreationInputTokens": 2,
                    }
                },
            },
        )
    )
    assert host.timeline_item_upsert.await_count == 1
    item = host.timeline_item_upsert.call_args.args[0]
    assert (
        item.content["model"] == "sonnet" and item.content["usage"]["inputTokens"] == 32
    )
    asyncio.run(publish_claude(host, "s", "bad", {"usage": {"input_tokens": None}}))
    assert host.timeline_item_upsert.await_count == 1


def test_balance_rpc_keeps_credential_read_on_native_bridge():
    native = SimpleNamespace(
        _ensure_client=AsyncMock(),
        _client=SimpleNamespace(
            request=AsyncMock(return_value={"status": "insufficient", "balances": []})
        ),
    )
    entry = SimpleNamespace(
        runtime_type="dsh", runtime=SimpleNamespace(native_runtime=native)
    )
    rpc = AccountUsageRpc(
        SimpleNamespace(entry_or_none=lambda _: entry), SimpleNamespace()
    )
    assert (
        asyncio.run(rpc.dispatch("accountUsage.balance", {"runtimeId": "dsh"}))[
            "status"
        ]
        == "insufficient"
    )
    native._client.request.side_effect = TimeoutError("credential secret")
    assert (
        asyncio.run(rpc.dispatch("accountUsage.balance", {"runtimeId": "dsh"}))[
            "status"
        ]
        == "unknown"
    )


def test_codex_review_binding_requires_an_unambiguous_native_turn():
    from connector.runtimes.codex.domain.pending_messages import (
        PendingClientMessageRegistry,
    )

    registry = PendingClientMessageRegistry("device")
    registry.register("native", "review-message", "prompt")
    registry.bind_turn("native", "review-message", "turn")
    assert registry.client_for_turn("native", "turn") == "review-message"
    assert registry.client_for_turn("another-native", "turn") is None
    registry.register("native", "user-intervention", "new instruction")
    registry.bind_turn("native", "user-intervention", "turn")
    assert registry.client_for_turn("native", "turn") is None
