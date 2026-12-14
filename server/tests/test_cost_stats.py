import asyncio
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from test_connector_deletion import api as api_fixture
from test_connector_deletion import create_device, create_project

from agent_server.core.models import TimelineItemIn
from agent_server.services.dsh_balance import DshBalanceService

api = api_fixture


def test_ledger_aggregation_prices_review_and_replay(api, monkeypatch):
    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "cost")
    store = client.app.state.store
    second_project = create_project(client, headers, device, "second-cost")

    async def go():
        sessions = []
        for index, runtime in enumerate(["codex", "claude", "dsh"]):
            session = await store.create_session(
                connector_id=device,
                project_id=project if index < 2 else second_project,
                runtime=runtime,
                runtime_id=runtime,
                external_session_id="native-" + runtime,
                title="cost",
                cwd=None,
                takeover=True,
            )
            sessions.append(session)
            item = TimelineItemIn(
                id=f"bill-{index}",
                sessionId=session.id,
                type="system",
                role="system",
                status="done",
                orderSeq=index + 1,
                content={
                    "kind": "token_usage",
                    "model": "model",
                    "usage": {
                        "inputTokens": 100,
                        "outputTokens": 50,
                        "cachedInputTokens": 20,
                    },
                    "clientMessageId": f"message-{index}",
                },
                source={"runtime": runtime, "itemType": "token_usage"},
                contentHash=str(index),
                createdAt=(datetime.now(UTC) - timedelta(days=index)).isoformat(),
            )
            await store.record_token_usage(session.id, item)
            await store.record_token_usage(session.id, item)
        await store.link_usage(
            loopId="loop-1",
            round=1,
            role="author",
            authorSessionId=sessions[1].id,
            reviewerSessionId=None,
            clientMessageId="message-1",
        )
        await store.link_usage(
            loopId="loop-1",
            round=1,
            role="author",
            authorSessionId=sessions[1].id,
            reviewerSessionId=None,
            clientMessageId="message-1",
        )
        return sessions, await store.get_session_user_id(sessions[0].id)

    _sessions, owner = asyncio.run(go())

    def prices(n):
        monkeypatch.setenv(
            "AGENT_SERVER_TOKEN_PRICE_TABLE",
            json.dumps(
                {
                    "currency": "USD",
                    "rates": {
                        runtime + "/*": {
                            k: n
                            for k in [
                                "inputTokens",
                                "outputTokens",
                                "cachedInputTokens",
                                "cacheWriteTokens",
                            ]
                        }
                        for runtime in ["codex", "claude", "dsh"]
                    },
                }
            ),
        )

    prices(1)
    result = client.get("/api/v2/cost-stats?range=7d", headers=headers).json()
    month = client.get("/api/v2/cost-stats?range=30d", headers=headers).json()
    for report in (result, month):
        assert {r["key"]: r["tokens"] for r in report["byAI"]} == {"claude": 150, "codex": 150, "dsh": 150}
        assert sum(r["tokens"] for r in report["byProject"]) == 450
    assert result["totals"]["tokens"] == 450
    assert result["totals"]["units"] == 3
    assert {r["label"] for r in result["byProject"]} == {"cost", "second-cost"}
    assert (
        asyncio.run(store.cost_stats(owner, "7d", loop_id="loop-1"))["totals"]["tokens"]
        == 150
    )
    assert len(result["byAI"]) == 3 and len(result["byProject"]) == 2
    assert result["currency"] == "CNY" and result["exchangeRate"] == "6.67"
    assert result["totals"]["cost"] == "0.0030015"
    for group in ["byDay", "byAI", "byProject", "categories"]:
        assert sum(r["tokens"] for r in result[group]) == 450
    assert {r["key"]: r["tokens"] for r in result["categories"]} == {
        "ordinary": 300,
        "review": 150,
    }
    prices(2)
    assert (
        client.get("/api/v2/cost-stats?range=7d", headers=headers).json()["totals"][
            "cost"
        ]
        == "0.006003"
    )
    assert (
        client.get("/api/v2/cost-stats?range=today", headers=headers).json()["totals"][
            "tokens"
        ]
        == 150
    )
    assert (
        client.get("/api/v2/cost-stats/export", headers=headers)
        .headers["content-type"]
        .startswith("text/csv")
    )
    assert (
        client.get("/api/v2/cost-stats?projectId=other", headers=headers).json()[
            "totals"
        ]["tokens"]
        == 0
    )
    monkeypatch.delenv("AGENT_SERVER_TOKEN_PRICE_TABLE")
    assert (
        client.get("/api/v2/cost-stats?range=7d", headers=headers).json()["totals"][
            "cost"
        ]
        is None
    )
    assert (
        client.get("/api/v2/cost-stats?range=7d", headers=headers).json()["totals"][
            "unpricedTokens"
        ]
        == 450
    )


@pytest.mark.parametrize(
    "status,total", [("available", "1.00"), ("insufficient", "0"), ("unknown", None)]
)
def test_balance_three_states_and_failures_unknown(status, total):
    store = SimpleNamespace(
        dsh_balance_sources=AsyncMock(
            return_value=[{"connectorId": "device", "runtimeId": "dsh"}]
        )
    )
    rpc = SimpleNamespace(
        is_online=AsyncMock(return_value=True),
        request=AsyncMock(
            return_value={
                "status": status,
                "accountKey": "a" * 64,
                "balances": [{"currency": "CNY", "total": total}],
            }
        ),
    )
    service = DshBalanceService(store, rpc)
    result = asyncio.run(service.get("device", "dsh", user_id="owner"))
    assert result["status"] == status
    rpc.request.side_effect = TimeoutError()
    result = asyncio.run(service.get("device", "dsh", user_id="owner", force=True))
    assert result["status"] == "unknown" and result["accountKey"] is None
    with pytest.raises(KeyError):
        asyncio.run(service.get("other", "dsh", user_id="owner"))


def test_empty_report_and_invalid_prices(api, monkeypatch):
    client, headers = api
    result = client.get("/api/v2/cost-stats", headers=headers).json()
    assert result["totals"]["units"] == 0 and result["byAI"] == []
    monkeypatch.setenv(
        "AGENT_SERVER_TOKEN_PRICE_TABLE", '{"rates":{"codex/*":{"inputTokens":"NaN"}}}'
    )
    assert client.get("/api/v2/cost-stats", headers=headers).status_code == 503


def test_notification_retry_after_ledger_failure_accounts_once_without_chat_noise(
    api, monkeypatch
):
    from agent_server.services.connector_notifications import (
        TimelineNotificationHandler,
    )

    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "replay")
    store = client.app.state.store

    async def go():
        session = await store.create_session(
            connector_id=device,
            project_id=project,
            runtime="codex",
            runtime_id="codex",
            external_session_id="native-replay",
            title="replay",
            cwd=None,
            takeover=True,
        )
        item = TimelineItemIn(
            id="native-unit",
            sessionId=session.id,
            type="system",
            role="system",
            status="done",
            orderSeq=1,
            contentHash="bill",
            content={
                "kind": "token_usage",
                "usage": {"inputTokens": 12, "outputTokens": 3},
            },
            source={
                "runtime": "codex",
                "sessionId": "native-replay",
                "itemType": "token_usage",
            },
        )
        original = store.record_token_usage
        fail = [True]

        async def fail_once(*args):
            if fail[0]:
                fail[0] = False
                raise RuntimeError("simulated ledger outage before acknowledgement")
            return await original(*args)

        monkeypatch.setattr(store, "record_token_usage", fail_once)
        handler = TimelineNotificationHandler(store)
        params = {
            "sessionId": session.id,
            "runtime": "codex",
            "runtimeId": "codex",
            "item": item.model_dump(mode="json"),
        }
        with pytest.raises(RuntimeError):
            await handler.apply(
                connector_id=device, method="timeline.itemUpsert", params=params
            )
        for _ in range(2):
            await handler.apply(
                connector_id=device, method="timeline.itemUpsert", params=params
            )
        data = await store.cost_stats(await store.get_session_user_id(session.id))
        assert data["totals"]["units"] == 1 and data["totals"]["tokens"] == 15
        items, _ = await store.list_timeline_since(
            session_id=session.id, after_seq=0, limit=100
        )
        assert not any(item.id == "native-unit" for item in items)

    asyncio.run(go())


def test_codex_same_turn_native_totals_reconcile_sql_prices_and_review(
    api, tmp_path, monkeypatch
):
    from functools import partial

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
    from connector.runtimes.codex.sdk.events import CodexSdkEvent

    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "codex-multi-call")
    store = client.app.state.store

    async def go():
        session = await store.create_session(
            connector_id=device,
            project_id=project,
            runtime="codex",
            runtime_id="codex",
            external_session_id="native-multi",
            title="two calls",
            cwd=None,
            takeover=True,
        )

        async def ingest(item):
            incoming = TimelineItemIn(
                id=item.id,
                sessionId=session.id,
                type=item.type,
                role=item.role,
                status=item.status,
                orderSeq=0,
                content=item.content,
                contentHash=item.content_hash,
                source=item.source,
                revision=item.revision,
            )
            await store.record_token_usage(session.id, incoming)

        host = SimpleNamespace(
            connector_id=device,
            timeline_item_upsert=ingest,
            runtime_kv=JsonKeyValueStore(tmp_path / "cost.json"),
        )
        native = SimpleNamespace(
            client=SimpleNamespace(
                read_thread=AsyncMock(
                    return_value=SimpleNamespace(thread={"model": "gpt-6.1-sol"})
                )
            )
        )
        projector = CodexNotificationProjector(
            host,
            RuntimeSessionStateCache("codex", host),
            RuntimeSessionSourceStateCache("codex", host),
            {},
            SimpleNamespace(client_for_turn=lambda *a: "review-message"),
            CodexNoticeRegistry(),
            read_usage_model=partial(CodexRuntime._read_usage_model, native),
        )
        first = {
            "inputTokens": 10000,
            "outputTokens": 500,
            "cacheWriteInputTokens": 100,
        }
        total = {
            "inputTokens": 22000,
            "outputTokens": 800,
            "cacheWriteInputTokens": 300,
        }
        last = {"inputTokens": 12000, "outputTokens": 300, "cacheWriteInputTokens": 200}
        for aggregate, call in [(first, first), (total, last), (total, last)]:
            event = CodexSdkEvent.from_parts(
                "thread/tokenUsage/updated",
                {
                    "threadId": "native-multi",
                    "turnId": "same-turn",
                    "tokenUsage": {"total": aggregate, "last": call},
                },
                {},
            )
            await projector._project_event(session.id, "native-multi", event)
        await store.link_usage(
            loopId="loop-native",
            round=1,
            role="author",
            authorSessionId=session.id,
            reviewerSessionId=None,
            clientMessageId="review-message",
        )
        return (
            session.id,
            await store.get_session_user_id(session.id),
            [
                first["inputTokens"] + first["outputTokens"],
                last["inputTokens"] + last["outputTokens"],
            ],
        )

    _sid, owner, calls = asyncio.run(go())
    assert calls == [10500, 12300]
    monkeypatch.setenv(
        "AGENT_SERVER_TOKEN_PRICE_TABLE",
        json.dumps(
            {
                "currency": "USD",
                "rates": {
                    "codex/gpt-6.1-sol": {
                        "inputTokens": 1,
                        "outputTokens": 1,
                        "cachedInputTokens": 1,
                        "cacheWriteTokens": 3,
                    }
                },
            }
        ),
    )
    report = client.get("/api/v2/cost-stats?range=7d", headers=headers).json()
    assert report["totals"]["tokens"] == 22800
    assert report["totals"]["units"] == 2
    assert report["currency"] == "CNY" and report["exchangeRate"] == "6.67"
    assert report["totals"]["cost"] == "0.156078"
    assert report["totals"]["unpricedTokens"] == 0
    assert next(r for r in report["byAI"] if r["key"] == "codex")["tokens"] == 22800
    assert report["totals"]["cacheWriteTokens"] == 300
    assert {r["key"]: r["tokens"] for r in report["categories"]} == {"review": 22800}
    assert (
        asyncio.run(store.cost_stats(owner, "7d", loop_id="loop-native"))["totals"][
            "tokens"
        ]
        == 22800
    )
    for group in ["byDay", "byAI", "byProject", "categories"]:
        assert sum(r["tokens"] for r in report[group]) == 22800
    print(
        "codex_sql_evidence="
        + json.dumps(
            {
                "callTokens": calls,
                "totals": report["totals"],
                "categories": report["categories"],
            },
            sort_keys=True,
        )
    )


@pytest.mark.parametrize("total,expected", [("0","insufficient"),("0.00","insufficient"),("-1","insufficient"),("1.25","available")])
def test_successful_balance_payload_is_not_unknown_at_zero(total,expected):
    from agent_server.services.dsh_balance import normalized
    row=normalized({"status":"available","accountKey":"b"*64,"balances":[{"currency":"CNY","total":total}]})
    assert row["status"] == expected
    assert row["accountKey"] == "b"*64


@pytest.mark.parametrize("runtime", ["codex", "claude"])
@pytest.mark.parametrize(
    "counts,expected",
    [
        ([10500, 22800, 10500, 25000], 25000),
        ([10500, 22800, 1050, 3100], 24850),
    ],
)
def test_confirmed_counter_reset_reconciles_actual_ledger(
    api, tmp_path, runtime, counts, expected
):
    from connector.core.json_kv import JsonKeyValueStore
    from connector.runtime_protocol import (
        RuntimeSessionSourceStateCache,
        RuntimeSessionStateCache,
    )
    from connector.runtime_protocol.token_usage import publish_claude
    from connector.runtimes.codex.domain.notices import CodexNoticeRegistry
    from connector.runtimes.codex.notifications.projector import (
        CodexNotificationProjector,
    )
    from connector.runtimes.codex.sdk.events import CodexSdkEvent

    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "confirmed-reset")
    store = client.app.state.store

    async def go():
        session = await store.create_session(
            connector_id=device,
            project_id=project,
            runtime=runtime,
            runtime_id=runtime,
            external_session_id="native-reset",
            title="reset",
            cwd=None,
            takeover=True,
        )

        async def ingest(item):
            await store.record_token_usage(
                session.id,
                TimelineItemIn(
                    id=item.id,
                    sessionId=session.id,
                    type=item.type,
                    role=item.role,
                    status=item.status,
                    orderSeq=0,
                    content=item.content,
                    contentHash=item.content_hash,
                    source=item.source,
                    revision=item.revision,
                ),
            )

        host = SimpleNamespace(
            connector_id=device,
            timeline_item_upsert=ingest,
            runtime_kv=JsonKeyValueStore(tmp_path / "confirmed.json"),
        )
        projector = CodexNotificationProjector(
            host,
            RuntimeSessionStateCache("codex", host),
            RuntimeSessionSourceStateCache("codex", host),
            {},
            SimpleNamespace(client_for_turn=lambda *args: "original-client"),
            CodexNoticeRegistry(),
            read_usage_model=AsyncMock(return_value="sol"),
        )
        for index, count in enumerate(counts):
            snapshot = {"inputTokens": count, "outputTokens": 0}
            if runtime == "codex":
                await projector._project_event(
                    session.id,
                    "native-reset",
                    CodexSdkEvent.from_parts(
                        "thread/tokenUsage/updated",
                        {
                            "threadId": "native-reset",
                            "turnId": "same-turn",
                            "tokenUsage": {"total": snapshot, "last": snapshot},
                        },
                        {},
                    ),
                )
            else:
                await publish_claude(
                    host,
                    session.id,
                    "same-turn",
                    {
                        "session_id": "native-reset",
                        "model_usage": {"sonnet": snapshot},
                    },
                )
            report = await store.cost_stats(
                await store.get_session_user_id(session.id), "7d"
            )
            assert report["totals"]["tokens"] == [10500, 22800, 22800, expected][index]
        assert report["totals"]["units"] == 3
        print(
            f"confirmed_reset_sql runtime={runtime} counts={counts} tokens={report['totals']['tokens']} units={report['totals']['units']}"
        )

    asyncio.run(go())
