"""Real PG: automatic group columns and safe handling of historical JSON."""
import asyncio
import json

import pytest
from agent_server.infra.db.schema import task_groups
from sqlalchemy import select, update
from test_task_groups import api, create, setup

__all__ = ["api", "setup"]


def card(s, identifier):
    response = s.client.get("/api/v2/task-groups/board", headers=s.headers)
    assert response.status_code == 200, response.text
    return next(card for col in response.json()["columns"] for card in col["cards"] if card["id"] == identifier)


def test_retired_group_phase_and_safe_legacy_json_cleanup(setup):
    s = setup
    row = create(s)
    async def seed():
        async with s.store._engine.begin() as conn:
            payload = json.loads((await conn.execute(select(task_groups.c.state_json).where(task_groups.c.id == row["id"]))).scalar_one())
            payload.update(manualPhase="done", retained={"nested": {"manualPhase": "business-data"}})
            await conn.execute(update(task_groups).where(task_groups.c.id == row["id"]).values(state_json=json.dumps(payload)))
    asyncio.run(seed())
    assert s.client.patch(f"/api/v2/task-groups/{row['id']}/phase", headers=s.headers, json={"phase": "done"}).status_code in {404, 405}
    assert card(s, row["id"])["automaticColumn"] == "todo"
    reread = s.client.get(f"/api/v2/task-groups/{row['id']}", headers=s.headers).json()
    assert "manualPhase" not in reread
    asyncio.run(s.store.change_task_group(row["id"], user_id=s.user_id, patch={"selected": None}))
    async def raw():
        async with s.store._engine.connect() as conn:
            return json.loads((await conn.execute(select(task_groups.c.state_json).where(task_groups.c.id == row["id"]))).scalar_one())
    saved = asyncio.run(raw())
    assert "manualPhase" not in saved
    assert saved["retained"] == {"nested": {"manualPhase": "business-data"}}
    # Only the top-level retired field is removed, including on subsequent writes.
    asyncio.run(s.store.change_task_group(row["id"], user_id=s.user_id,
                                         patch={"manualPhase": "done"}))
    asyncio.run(s.store.change_task_group(row["id"], user_id=s.user_id, slot=0,
                                         patch={"manualPhase": "nested-business-data"}))
    cleaned = asyncio.run(raw())
    assert "manualPhase" not in cleaned
    assert cleaned["candidates"][0]["manualPhase"] == "nested-business-data"
    assert cleaned["retained"] == saved["retained"]
    assert saved["candidates"] == [{k: v for k, v in c.items() if k != "tests"} for c in reread["candidates"]]


def test_group_business_progress_and_merge_automatically_change_columns(setup):
    s = setup
    row = create(s)
    assert card(s, row["id"])["automaticColumn"] == "todo"
    row = asyncio.run(s.svc.start(row["id"], 0, user_id=s.user_id))
    sid = row["candidates"][0]["sessionId"]
    asyncio.run(s.store.set_session_status(sid, "running"))
    assert card(s, row["id"])["automaticColumn"] == "doing"
    # Other candidates are not started: the group remains unfinished.
    asyncio.run(s.store.set_session_status(sid, "idle"))
    assert card(s, row["id"])["automaticColumn"] == "todo"
    for slot in (1, 2):
        asyncio.run(s.svc.start(row["id"], slot, user_id=s.user_id))
    assert card(s, row["id"])["automaticColumn"] == "review"
    selected = s.client.post(f"/api/v2/task-groups/{row['id']}/select", headers=s.headers, json={"slot": 0})
    assert selected.status_code == 200, selected.text
    merged = s.client.post(f"/api/v2/task-groups/{row['id']}/merge", headers=s.headers, json={"operationId": "automatic-board-merge-001"})
    assert merged.status_code == 200, merged.text
    assert merged.json()["merge"]["status"] == "merged"
    for _ in range(2):
        assert card(s, row["id"])["automaticColumn"] == "done"


@pytest.mark.parametrize("phase,review,merge,expected", [
    ("preparing", None, None, "todo"),
    (None, None, None, "todo"), ("", None, None, "todo"),
    ("future-state", None, None, "todo"),
    ("merging", None, None, "doing"),
    ("ready", "pending_review", None, "review"),
    ("ready", "reviewing", None, "review"),
    ("ready", "needs_changes", None, "review"),
    ("ready", "decision_required", None, "review"),
    ("ready", None, "conflict", "review"),
    ("ready", None, "blocked", "review"),
    ("ready", "pending_review", "merged", "done"),
])
def test_real_group_state_and_review_projection(setup, phase, review, merge, expected):
    s = setup
    row = create(s)
    patch = {"phase": phase, "reviewState": review}
    if merge: patch["merge"] = {"status": merge}
    asyncio.run(s.store.change_task_group(row["id"], user_id=s.user_id, patch=patch))
    for _ in range(2):
        assert card(s, row["id"])["automaticColumn"] == expected
