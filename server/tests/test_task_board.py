from types import SimpleNamespace as Row
from typing import get_args

from agent_server.core.models import SessionStatus
from agent_server.services.task_board import REVIEW, task_board


def session(id, status="idle", project="p", runtime="r"):
    return Row(
        id=id,
        status=status,
        archived=False,
        title=id,
        projectId=project,
        runtime=runtime,
        runtimeId=runtime,
        lastActivityAt="2026-12-01",
    )


def group(phase):
    return dict(
        id=phase,
        phase=phase,
        createdAt="2026-11-01",
        candidates=[{"sessionId": "idle"}],
        projectId="p",
        request={"content": phase, "candidates": [{"runtimeId": "r"}]},
    )


def columns(rows, groups=(), **filters):
    board = task_board(rows, groups, [], **filters)
    return {col["state"]: col for col in board["columns"]}


def test_all_states_and_inventory_counts():
    inventory = [session(status, status) for status in get_args(SessionStatus)]
    archived = session("archived")
    archived.archived = True
    groups = [group("ready"), group("preparing")]
    result = columns([*inventory, archived], groups)
    for row in inventory:
        assert [card["id"] for card in result[row.status]["cards"]] == [row.id]
    assert sum(col["sessions"] for col in result.values()) == len(inventory)
    for row in groups:
        assert result[row["phase"]]["cards"][0]["sessionId"] == "idle"
    assert sum(col["groups"] for col in result.values()) == len(groups)


def test_review_transitions_and_empty_columns():
    row = session("author")
    task = group("ready")
    for state in REVIEW:
        row.reviewState = task["reviewState"] = state
        result = columns([row], [task])
        assert result[state]["sessions"] == result[state]["groups"] == 1
        assert all(col["cards"] == [] for key, col in result.items() if key != state)


def test_filters_apply_before_counting():
    rows = [
        session("a"),
        session("b", runtime="other"),
        session("c", project="elsewhere"),
    ]
    for filters, count in [
        ({}, 3),
        ({"project_id": "p"}, 2),
        ({"runtime_id": "r"}, 2),
        ({"project_id": "p", "runtime_id": "r"}, 1),
    ]:
        col = columns(rows, **filters)["idle"]
        assert col["sessions"] == len(col["cards"]) == count


def test_group_merge_states():
    for state in ("merging", "merged", "conflict", "blocked"):
        task = group("merging" if state == "merging" else "ready")
        if state != "merging":
            task["merge"] = {"status": state}
        assert columns([], [task])["merge_blocked" if state == "blocked" else state]["groups"] == 1


def test_http_counts_match_list_and_respect_archiving_and_runtime_projection():
    from unittest.mock import AsyncMock

    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from agent_server.api import sessions, task_groups
    from agent_server.core.models import SessionView
    from agent_server.deps import (
        current_user_id,
        get_store,
        get_rpc,
        get_timeline_write_buffer,
        get_session_runtime_state_cache,
    )

    app = FastAPI()
    app.include_router(sessions.router)
    app.include_router(task_groups.router)
    records = [
        SessionView(
            id=str(i),
            connectorId="c",
            projectId="p",
            connectorStatus="online",
            runtime="codex",
            takeover=True,
            updatedSeq=1,
            archived=(i == 2),
            status="idle",
        )
        for i in range(3)
    ]
    store = Row(
        list_owned_session_ids=AsyncMock(return_value=[]),
        list_session_inventory=AsyncMock(return_value=records),
        board_task_groups=AsyncMock(return_value=[]),
        board_session_progress=AsyncMock(return_value={}),
        list_projects=AsyncMock(return_value=[]),
    )
    app.dependency_overrides.update(
        {
            current_user_id: lambda: "user",
            get_store: lambda: store,
            task_groups.service: lambda: Row(store=store),
            get_rpc: lambda: Row(online_statuses=AsyncMock(return_value={"c": True})),
            get_timeline_write_buffer: lambda: Row(
                dirty_session_ids=AsyncMock(return_value=[])
            ),
            get_session_runtime_state_cache: lambda: Row(
                get_many=AsyncMock(
                    return_value={"1": Row(externalSessionId=None, status="running")}
                )
            ),
        }
    )
    with TestClient(app) as client:
        inventory = client.get("/sessions/list").json()["sessions"]
        columns = client.get("/task-groups/board").json()["columns"]
        for col in columns:
            expected = {
                row["id"]
                for row in inventory
                if not row["archived"] and row["status"] == col["state"]
            }
            assert {card["id"] for card in col["cards"]} == expected
            assert col["sessions"] == len(expected)


def test_merge_blocked_is_separate_from_blocked_session_and_filters():
    task = group("ready")
    task["merge"] = {"status": "blocked"}
    board = columns([session("blocked-session", "blocked")], [task])
    assert board["merge_blocked"]["label"] == "合并受阻"
    assert board["merge_blocked"]["groups"] == 1
    assert board["merge_blocked"]["sessions"] == 0
    assert board["blocked"]["sessions"] == 1
    assert board["blocked"]["groups"] == 0
    filtered = columns([session("blocked-session", "blocked")], [task], project_id="other")
    assert all(not c["cards"] for c in filtered.values())


def test_unknown_and_empty_states_never_complete_or_crash():
    for status in ("future-status", "", None):
        row = session("unknown", status)
        card = columns([row])["unknown"]["cards"][0]
        assert card["automaticColumn"] == "todo"
    for status in ("", None, "future-status"):
        task = group(status)
        task["manualPhase"] = "done"
        assert columns([], [task])["unknown"]["cards"][0]["automaticColumn"] == "todo"


def test_idle_requires_work_and_review_completion_evidence():
    from agent_server.services.task_board import automatic_column
    assert automatic_column("idle") == "todo"
    assert automatic_column("idle", has_work=True) == "todo"
    assert automatic_column("idle", has_work=True, completed_reply=True) == "done"
    assert automatic_column("idle", has_work=True, completed_reply=True, execution_stopped=True) == "todo"
    assert automatic_column("idle", has_work=True, completed_reply=True, goal_open=True) == "todo"
    assert automatic_column("pending_review", has_work=True, review_passed=True) == "done"
    assert automatic_column("running", review_passed=True) == "doing"
    for state in REVIEW:
        assert automatic_column(state) == ("review" if state == "decision_required" else "doing")


def test_candidate_review_is_not_hidden_by_historical_dispatch_marker():
    from agent_server.services.task_board import group_column

    author = session("author")
    author.reviewState = "pending_review"
    task = group("ready")
    task["candidates"] = [{"sessionId": "author", "phase": "dispatching"}]
    assert group_column(task, {"author": author}) == "doing"
    for status, recovering in [("running", False), ("error", True)]:
        sibling = session("sibling", status)
        task["candidates"].append({"sessionId": "sibling", "phase": "sent"})
        assert group_column(task, {"author": author, "sibling": sibling},
                            {"sibling": {"recovering": recovering}}) == "doing"
        task["candidates"].pop()
    task["merge"] = {"status": "merged"}
    assert group_column(task, {"author": author}) == "done"



def test_durable_queue_prevents_completion_without_bypassing_review_or_stopped_error():
    from agent_server.services.task_board import automatic_column

    assert automatic_column("idle", review_passed=True, pending_work=True) == "doing"
    assert automatic_column("pending_review", review_passed=True, pending_work=True) == "doing"
    assert automatic_column("error", pending_work=True) == "todo"
    assert automatic_column("error", pending_work=True, recovering=True) == "todo"
    assert automatic_column("idle", recovering=True, completed_reply=True, has_work=True) == "todo"
    assert automatic_column("running", recovering=True) == "doing"
    assert automatic_column("waiting_approval", pending_work=True) == "review"


def test_waiting_for_credit_does_not_hide_a_running_sibling_or_human_approval():
    from agent_server.services.task_board import group_column

    task = group("ready")
    task["candidates"] = [{"sessionId": key, "phase": "sent"} for key in ("a", "b")]
    progress = {"a": {"recovering": True}}
    for status, column in [("idle", "todo"), ("running", "doing"), ("waiting_approval", "review")]:
        sessions = {"a": session("a", "limited"), "b": session("b", status)}
        assert group_column(task, sessions, progress) == column
