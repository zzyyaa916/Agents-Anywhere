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


def test_claude_per_model_counters_do_not_duplicate_aggregate(tmp_path):
    from connector.core.json_kv import JsonKeyValueStore

    host = SimpleNamespace(
        timeline_item_upsert=AsyncMock(),
        runtime_kv=JsonKeyValueStore(tmp_path / "kv.json"),
    )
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


def cost_projector(tmp_path, model="gpt-6.1-sol"):
    from connector.core.json_kv import JsonKeyValueStore
    from connector.runtime_protocol import (
        RuntimeSessionSourceStateCache,
        RuntimeSessionStateCache,
    )
    from connector.runtimes.codex.domain.notices import CodexNoticeRegistry
    from connector.runtimes.codex.notifications.projector import (
        CodexNotificationProjector,
    )
    from connector.runtimes.codex.runtime import CodexRuntime

    host = SimpleNamespace(
        connector_id="device",
        timeline_item_upsert=AsyncMock(),
        runtime_kv=JsonKeyValueStore(tmp_path / "cost-kv.json"),
    )
    client = SimpleNamespace(
        read_thread=AsyncMock(return_value=SimpleNamespace(thread={"model": model}))
    )

    async def read_model(thread):
        return await CodexRuntime._read_usage_model(
            SimpleNamespace(client=client), thread
        )

    projector = CodexNotificationProjector(
        host,
        RuntimeSessionStateCache("codex", host),
        RuntimeSessionSourceStateCache("codex", host),
        {},
        SimpleNamespace(client_for_turn=lambda *a: "review-original-client"),
        CodexNoticeRegistry(),
        read_usage_model=read_model,
    )
    return host, client, projector


def usage_event(total, last, turn="same-turn"):
    from connector.runtimes.codex.sdk.events import CodexSdkEvent

    return CodexSdkEvent.from_parts(
        "thread/tokenUsage/updated",
        {
            "threadId": "native",
            "turnId": turn,
            "tokenUsage": {"total": total, "last": last},
        },
        {},
    )


def test_codex_same_turn_two_model_calls_bill_22800_and_use_observed_model(tmp_path):
    host, client, projector = cost_projector(tmp_path)
    first = {
        "inputTokens": 10500,
        "outputTokens": 0,
        "cachedInputTokens": 100,
        "cacheWriteInputTokens": 200,
    }
    total = {
        "inputTokens": 22800,
        "outputTokens": 0,
        "cachedInputTokens": 400,
        "cacheWriteInputTokens": 700,
    }
    last = {
        "inputTokens": 12300,
        "outputTokens": 0,
        "cachedInputTokens": 300,
        "cacheWriteInputTokens": 500,
    }

    async def go():
        await projector._project_event("s", "native", usage_event(first, first))
        await projector._project_event("s", "native", usage_event(total, last))
        await projector._project_event("s", "native", usage_event(total, last))

    asyncio.run(go())
    items = [c.args[0] for c in host.timeline_item_upsert.call_args_list]
    assert len(items) == 2 and len({i.id for i in items}) == 2
    assert [i.content["usage"]["inputTokens"] for i in items] == [10500, 12300]
    assert sum(i.content["usage"]["inputTokens"] for i in items) == 22800
    assert sum(i.content["usage"]["cacheWriteTokens"] for i in items) == 700
    assert all(i.content["model"] == "gpt-6.1-sol" for i in items)
    assert all(i.content["clientMessageId"] == "review-original-client" for i in items)
    client.read_thread.assert_awaited_with("native", include_turns=False)


def test_codex_persisted_cursor_survives_restart_and_excludes_prior_thread_spend(
    tmp_path,
):
    first = {"inputTokens": 10000, "outputTokens": 100}
    last = {"inputTokens": 100, "outputTokens": 10}
    host, _, projector = cost_projector(tmp_path)
    asyncio.run(projector._project_event("s", "native", usage_event(first, last)))
    assert (
        host.timeline_item_upsert.call_args.args[0].content["usage"]["inputTokens"]
        == 100
    )
    host2, _, resumed = cost_projector(tmp_path, "different-model")

    async def go():
        await resumed._project_event("s", "native", usage_event(first, last))
        await resumed._project_event(
            "s",
            "native",
            usage_event({"inputTokens": 10100, "outputTokens": 110}, last, "turn-two"),
        )
        await resumed._project_event("s", "native", usage_event(first, last))

    asyncio.run(go())
    assert host2.timeline_item_upsert.await_count == 1
    assert (
        host2.timeline_item_upsert.call_args.args[0].content["usage"]["inputTokens"]
        == 100
    )
    assert (
        host2.timeline_item_upsert.call_args.args[0].content["model"]
        == "different-model"
    )


def test_cumulative_pending_receipt_replays_identical_unit_after_restart(tmp_path):
    host, _, projector = cost_projector(tmp_path)
    total = {"inputTokens": 10500, "outputTokens": 0}
    host.timeline_item_upsert.side_effect = TimeoutError("lost receipt")
    with pytest.raises(TimeoutError):
        asyncio.run(projector._project_event("s", "native", usage_event(total, total)))
    original = host.timeline_item_upsert.call_args.args[0]
    host2, _, resumed = cost_projector(tmp_path)
    asyncio.run(resumed._project_event("s", "native", usage_event(total, total)))
    replay = host2.timeline_item_upsert.call_args.args[0]
    assert original.id == replay.id and original.content_hash == replay.content_hash
    assert host2.timeline_item_upsert.await_count == 1


def test_claude_model_usage_is_cumulative_across_turns_and_reconnect(tmp_path):
    from connector.core.json_kv import JsonKeyValueStore

    host = SimpleNamespace(
        timeline_item_upsert=AsyncMock(),
        runtime_kv=JsonKeyValueStore(tmp_path / "claude.json"),
    )

    def result(count):
        return {
            "session_id": "native-claude",
            "usage": {"input_tokens": 999999, "output_tokens": 1},
            "model_usage": {
                "sonnet": {
                    "inputTokens": count,
                    "outputTokens": 10,
                    "cacheReadInputTokens": 3,
                    "cacheCreationInputTokens": 2,
                }
            },
        }

    async def go():
        await publish_claude(host, "s", "turn1", result(20), "client1")
        await publish_claude(host, "s", "turn2", result(30), "client2")
        await publish_claude(host, "s", "turn2", result(30), "client2")
        await publish_claude(host, "s", "turn1", result(20), "client1")

    asyncio.run(go())
    items = [c.args[0] for c in host.timeline_item_upsert.call_args_list]
    assert len(items) == 2
    assert [i.content["usage"]["inputTokens"] for i in items] == [25, 10]
    assert sum(i.content["usage"]["outputTokens"] for i in items) == 10
    assert [i.content["clientMessageId"] for i in items] == ["client1", "client2"]
    restarted = SimpleNamespace(
        timeline_item_upsert=AsyncMock(),
        runtime_kv=JsonKeyValueStore(tmp_path / "claude.json"),
    )
    asyncio.run(publish_claude(restarted, "s", "turn2", result(30)))
    assert restarted.timeline_item_upsert.await_count == 0


@pytest.mark.parametrize("first_has_models", [True, False])
def test_claude_result_formats_never_double_charge_when_fields_appear_or_disappear(
    tmp_path, first_has_models
):
    from connector.core.json_kv import JsonKeyValueStore

    host = SimpleNamespace(
        timeline_item_upsert=AsyncMock(),
        runtime_kv=JsonKeyValueStore(tmp_path / "modes.json"),
    )

    def result(count, include):
        return {
            "session_id": "claude-native",
            "usage": {"input_tokens": 10, "output_tokens": 0},
            **(
                {"model_usage": {"sonnet": {"inputTokens": count, "outputTokens": 0}}}
                if include
                else {}
            ),
        }

    async def go():
        await publish_claude(
            host,
            "s",
            "zeroed-error",
            {
                "session_id": "claude-native",
                "usage": {"input_tokens": 0, "output_tokens": 0},
            },
        )
        await publish_claude(host, "s", "turn1", result(10, first_has_models))
        await publish_claude(host, "s", "turn2", result(20, not first_has_models))
        await publish_claude(host, "s", "turn3", result(30, True))

    asyncio.run(go())
    assert (
        sum(
            c.args[0].content["usage"]["inputTokens"]
            for c in host.timeline_item_upsert.call_args_list
        )
        == 30
    )

    items = [c.args[0] for c in host.timeline_item_upsert.call_args_list]
    assert len(items) == (2 if first_has_models else 3)
    assert all(
        i.content["model"] == ("sonnet" if first_has_models else "unknown")
        for i in items
    )


def test_claude_missing_or_zero_usage_never_blocks_maintenance_on_storage():
    class Host:
        @property
        def runtime_kv(self):
            raise AssertionError("Maintenance without token usage must not read disk")

    for message in (
        {},
        {"usage": None},
        {"usage": {"input_tokens": 0, "output_tokens": 0}},
    ):
        asyncio.run(publish_claude(Host(), "s", "maintenance", message))


@pytest.mark.parametrize("runtime", ["codex", "claude"])
@pytest.mark.parametrize(
    "low,followup,expected",
    [
        (10500, [25000, 25000], [2200]),
        (1050, [3100, 22800, 24000, 24000], [2050, 19700, 1200]),
        (1050, [900, 1050, 3100, 22800, 24000], [2050, 19700, 1200]),
        (10500, [22800, 25000], [2200]),
    ],
)
def test_cumulative_reset_requires_confirmation_across_restart(
    tmp_path, runtime, low, followup, expected
):
    from connector.core.json_kv import JsonKeyValueStore

    def host():
        if runtime == "codex":
            target, _, projector = cost_projector(tmp_path)
            target.projector = projector
            return target
        return SimpleNamespace(
            timeline_item_upsert=AsyncMock(),
            runtime_kv=JsonKeyValueStore(tmp_path / "reset.json"),
        )

    first_host = host()

    async def send(target, count):
        if runtime == "claude":
            await publish_claude(
                target,
                "s",
                "turn",
                {
                    "session_id": "native",
                    "model_usage": {
                        "sonnet": {"inputTokens": count, "outputTokens": 0}
                    },
                },
            )
        else:
            snapshot = {"inputTokens": count, "outputTokens": 0}
            await target.projector._project_event(
                "s", "native", usage_event(snapshot, snapshot)
            )

    async def go():
        for count in (10500, 22800, 22800, -1, low, low):
            await send(first_host, count)
        resumed = host()
        for count in followup:
            await send(resumed, count)
        return resumed

    resumed = asyncio.run(go())
    before = [c.args[0] for c in first_host.timeline_item_upsert.call_args_list]
    after = [c.args[0] for c in resumed.timeline_item_upsert.call_args_list]
    assert [i.content["usage"]["inputTokens"] for i in before] == [10500, 12300]
    assert [i.content["usage"]["inputTokens"] for i in after] == expected
    assert len({i.id for i in before + after}) == len(before + after)
    if expected[0] == 2050:
        assert (
            sum(i.content["usage"]["inputTokens"] for i in before) + expected[0]
            == 24850
        )
    else:
        assert sum(i.content["usage"]["inputTokens"] for i in before + after) == 25000


@pytest.mark.parametrize(
    "field", ["inputTokens", "outputTokens", "cachedInputTokens", "cacheWriteTokens"]
)
def test_any_counter_rollback_requires_growth_below_old_high_water(tmp_path, field):
    from connector.core.json_kv import JsonKeyValueStore
    from connector.runtime_protocol.token_usage import FIELDS, publish_cumulative

    host = SimpleNamespace(
        timeline_item_upsert=AsyncMock(),
        runtime_kv=JsonKeyValueStore(tmp_path / "fields.json"),
    )
    first = {
        "inputTokens": 100,
        "outputTokens": 20,
        "cachedInputTokens": 10,
        "cacheWriteTokens": 10,
    }
    reset = {**first, field: first[field] - 5}
    increment = dict.fromkeys(FIELDS, 1)
    increment["inputTokens"] = 3
    growth = {k: v + increment[k] for k, v in reset.items()}

    async def go():
        for snapshot in (first, reset, {**reset, field: -1}, growth, growth):
            await publish_cumulative(
                host, "s", "codex", "native", snapshot, model="sol"
            )

    asyncio.run(go())
    items = [c.args[0] for c in host.timeline_item_upsert.call_args_list]
    assert len(items) == 2
    assert items[-1].content["usage"] == increment


def test_confirmed_reset_receipt_loss_replays_same_billable_unit(tmp_path):
    from connector.core.json_kv import JsonKeyValueStore
    from connector.runtime_protocol.token_usage import publish_cumulative

    def host():
        return SimpleNamespace(
            timeline_item_upsert=AsyncMock(),
            runtime_kv=JsonKeyValueStore(tmp_path / "confirmed-receipt.json"),
        )

    async def send(target, count):
        await publish_cumulative(
            target,
            "s",
            "codex",
            "native",
            {
                "inputTokens": count,
                "outputTokens": 0,
            },
            model="sol",
        )

    original = host()
    for count in (10500, 22800, 1050):
        asyncio.run(send(original, count))
    original.timeline_item_upsert.side_effect = TimeoutError("lost receipt")
    with pytest.raises(TimeoutError):
        asyncio.run(send(original, 3100))
    pending = original.timeline_item_upsert.call_args.args[0]
    assert pending.content["usage"]["inputTokens"] == 2050
    resumed = host()
    asyncio.run(send(resumed, 3100))
    asyncio.run(send(resumed, 3200))
    replay, growth = [c.args[0] for c in resumed.timeline_item_upsert.call_args_list]
    assert (pending.id, pending.content_hash) == (replay.id, replay.content_hash)
    assert growth.content["usage"]["inputTokens"] == 100


def test_codex_native_counters_without_turn_preserve_usage_once(tmp_path):
    host, _, projector = cost_projector(tmp_path)
    total = {"inputTokens": 70, "outputTokens": 10}

    async def go():
        for _ in range(2):
            await projector._project_event("s", "native", usage_event(total, total, turn=None))

    asyncio.run(go())
    host.timeline_item_upsert.assert_awaited_once()
    assert host.timeline_item_upsert.call_args.args[0].content["usage"]["inputTokens"] == 70

def test_sol_model_and_effort_round_trip():
    from connector.runtimes.codex.domain.catalogs import model_catalog_from_codex_items
    from connector.runtimes.codex.domain.selections import (
        model_selection_from_thread_state, model_settings_from_selection, thread_settings_update, CodexPermissionSettings,
    )

    async def catalog():
        return model_catalog_from_codex_items([{
            "id": "gpt-6.2-sol", "displayName": "GPT-6.2 Sol",
            "supportedReasoningEfforts": [{"reasoningEffort": "high"}],
        }], 1)

    async def go():
        selection = (await catalog()).models[0].reasoning_items[0].selection_id
        settings = await model_settings_from_selection(selection, catalog)
        params = thread_settings_update(settings, CodexPermissionSettings())
        assert params == {"model": "gpt-6.2-sol", "effort": "high"}
        assert await model_selection_from_thread_state(params, catalog) == selection

    asyncio.run(go())


def test_codex_official_sdk_notification_reaches_cost_outbox_once(tmp_path):
    from openai_codex.generated.v2_all import ThreadTokenUsageUpdatedNotification
    from openai_codex.models import Notification
    from connector.runtimes.codex.sdk.events import CodexSdkEvent

    host, _, projector = cost_projector(tmp_path)
    counters = dict(inputTokens=100, outputTokens=5, totalTokens=105,
                    cachedInputTokens=40, reasoningOutputTokens=2)
    payload = ThreadTokenUsageUpdatedNotification.model_validate({
        "threadId": "native", "turnId": "t",
        "tokenUsage": {"total": counters, "last": counters, "modelContextWindow": 1000},
    })
    event = CodexSdkEvent.from_value(Notification(method="thread/tokenUsage/updated", payload=payload))
    assert (event.event_type, event.thread_id, event.turn_id) == ("thread/tokenUsage/updated", "native", "t")
    assert event.params["tokenUsage"]["modelContextWindow"] == 1000
    for _ in range(2):
        asyncio.run(projector._project_event("s", "native", event))
    host.timeline_item_upsert.assert_awaited_once()
    item = host.timeline_item_upsert.call_args.args[0]
    assert item.content["usage"] == dict(inputTokens=100, outputTokens=5,
                                         cachedInputTokens=40, cacheWriteTokens=0)
