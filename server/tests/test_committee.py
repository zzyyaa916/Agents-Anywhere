import asyncio
import json
from types import SimpleNamespace

import pytest
from agent_server.core.committee import Create, Message
from agent_server.services.committee import CommitteeService
from test_task_groups import api as api  # noqa: PLC0414
from test_task_groups import setup as task_setup_fixture

task_setup = task_setup_fixture


@pytest.fixture(autouse=True)
def no_worker(monkeypatch):
    monkeypatch.setenv("AGENT_SERVER_COMMITTEES", "0")


@pytest.fixture
def setup(task_setup):
    s = task_setup
    s.connector = asyncio.run(
        s.store.get_project(s.request["projectId"], user_id=s.user_id)
    ).connectorId
    s.calls = []
    s.response_mentions = []

    async def request(connector, method, params, **kw):
        if method == "committee.members":
            return {
                "members": [
                    {
                        "runtimeId": name,
                        "runtime": name,
                        "name": name,
                        "available": True,
                    }
                    for name in ("codex", "claude", "dsh")
                ]
            }
        assert method == "committee.turn"
        s.calls.append(params)
        return {
            "content": json.dumps(
                {
                    "content": params["runtimeId"] + " view",
                    "mentions": s.response_mentions,
                    "agreements": ["review carefully"],
                    "disagreements": ["different proposal"],
                }
            ),
            "usage": {"input_tokens": 5, "output_tokens": 2},
        }

    s.rpc = SimpleNamespace(request=request)
    s.committee = CommitteeService(s.store, s.rpc)
    return s


def create(s, activities=None, max_rounds=2):
    activities = activities or {"codex": "mentioned", "claude": "mentioned"}
    return asyncio.run(
        s.committee.create(
            Create(
                connectorId=s.connector,
                topic="Discuss the proposal",
                members=[
                    {"runtimeId": key, "activity": value}
                    for key, value in activities.items()
                ],
                maxRounds=max_rounds,
            ),
            s.user_id,
        )
    )


def tick(s, state, count=10):
    for _ in range(count):
        asyncio.run(s.committee.step(state["id"]))
    return next(
        r
        for r in asyncio.run(s.store.list_committees(s.user_id))
        if r["id"] == state["id"]
    )


def user(s, state, content, operation="user-operation-001"):
    return asyncio.run(
        s.committee.message(
            state["id"], Message(operationId=operation, content=content), s.user_id
        )
    )


def test_single_all_and_silent_semantics(setup):
    s = setup
    row = tick(
        s, create(s, {"codex": "active", "claude": "silent", "dsh": "mentioned"})
    )
    s.calls.clear()
    row = tick(s, user(s, row, "@dsh answer"))
    assert [c["runtimeId"] for c in s.calls] == ["dsh"]
    s.calls.clear()
    row = tick(s, user(s, row, "@all answer", "user-operation-002"))
    assert sorted(c["runtimeId"] for c in s.calls) == ["claude", "codex", "dsh"]
    s.calls.clear()
    row = tick(s, user(s, row, "continue with active members", "user-operation-003"))
    assert all(c["runtimeId"] == "codex" for c in s.calls)


def test_bounded_mentions_and_new_user_group(setup):
    s = setup
    row = create(s, max_rounds=2)
    s.response_mentions = ["codex", "claude"]
    row = tick(s, row, 20)
    assert row["status"] == "finished" and row["round"] == 2
    assert len(s.calls) == 4
    tick(s, row, 20)
    assert len(s.calls) == 4
    row = tick(s, user(s, row, "@all new authorization"), 20)
    assert row["group"] == 2 and len(s.calls) == 8
    with pytest.raises(ValueError):
        create(s, max_rounds=6)


def test_prompt_is_committee_only_summary_is_signed_and_costs_linked(setup):
    s = setup
    row = tick(s, create(s))
    for call in s.calls:
        assert "Only committee" not in call["prompt"] or "records" in call["prompt"]
        assert "records" in call["prompt"]
        assert (
            "externalSessionId" not in call["prompt"]
            and "native_" not in call["prompt"]
            and "connectorId" not in call["prompt"]
            and s.connector not in call["prompt"]
        )
    summary = row["summary"]
    assert "共识" in summary["text"] and "分歧" in summary["text"]
    assert {v["sender"] for v in summary["views"]} == {"codex", "claude"}
    assert summary["consensus"] == ["review carefully"]
    assert all(u["committeeId"] == row["id"] for u in row["usageLinks"])
    assert all(u["cost"] is None for u in row["usageLinks"])


def test_owner_and_user_operation_idempotency(setup):
    s = setup
    row = tick(s, create(s))
    user(s, row, "@all repeat")
    user(s, row, "@all repeat")
    state = next(
        r
        for r in asyncio.run(s.store.list_committees(s.user_id))
        if r["id"] == row["id"]
    )
    assert state["group"] == 2
    with pytest.raises(ValueError):
        asyncio.run(
            s.committee.message(
                row["id"],
                Message(operationId="wrong-owner-001", content="bad"),
                "other",
            )
        )


def test_committee_cost_aggregation_never_guesses_unknown_cost(setup):
    s = setup
    row = tick(s, create(s))
    totals = row["costSummary"]
    assert totals["committeeId"] == row["id"] and totals["cost"] is None
    assert {m["runtimeId"] for m in totals["byMember"]} == {"codex", "claude"}
    assert all(
        m["inputTokens"] == 5 and m["outputTokens"] == 2 for m in totals["byMember"]
    )


def test_members_can_participate_across_owned_connectors(setup):
    from test_connector_deletion import create_device

    s = setup
    other = create_device(s.client, s.headers)
    row = asyncio.run(
        s.committee.create(
            Create(
                connectorId=s.connector,
                topic="Cross device",
                members=[
                    {"runtimeId": "codex"},
                    {"runtimeId": "claude", "connectorId": other},
                ],
            ),
            s.user_id,
        )
    )
    assert row["members"][1]["connectorId"] == other
    assert tick(s, row)["status"] == "finished"


def test_creation_does_not_wake_silent_member(setup):
    s = setup
    row = tick(s, create(s, {"codex": "mentioned", "claude": "silent"}))
    assert [c["runtimeId"] for c in s.calls] == ["codex"]
    s.calls.clear()
    tick(s, user(s, row, "@claude 请发言"))
    assert [c["runtimeId"] for c in s.calls] == ["claude"]


def test_mentions_do_not_displace_active_members_in_following_round(setup):
    s = setup
    s.response_mentions = ["claude"]
    row = tick(
        s, create(s, {"codex": "active", "claude": "mentioned", "dsh": "mentioned"})
    )
    assert row["round"] == 2 and row["status"] == "finished"
    ids = [c["runtimeId"] for c in s.calls]
    assert (
        ids.count("codex") == 2 and ids.count("claude") == 2 and ids.count("dsh") == 1
    )


def test_unavailable_member_has_explicit_chinese_reason(setup):
    s = setup

    async def unavailable(*args, **kwargs):
        return {"members": []}

    s.committee.rpc.request = unavailable
    with pytest.raises(ValueError, match="仅原生 OAuth 成员暂不可参加"):
        create(s)
