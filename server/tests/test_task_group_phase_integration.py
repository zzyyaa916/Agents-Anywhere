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
    ("ready", "pending_review", None, "doing"),
    ("ready", "reviewing", None, "doing"),
    ("ready", "needs_changes", None, "doing"),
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


@pytest.mark.parametrize('statuses,recovery,expected', [
    (['error'],None,'todo'), (['error','error'],None,'todo'),
    (['error','running'],None,'doing'), (['error','error'],'waiting','doing'),
    (['error','error'],'claimed','doing'), (['error','error'],'sending','doing'),
    (['error','error'],'cancelled','todo'), (['error','error'],'capped','todo'),
    (['error','error'],'unknown','todo'), (['error','idle'],None,'todo'),
    (['idle','idle'],None,'review'),
])
def test_group_stopped_errors_and_real_recovery_preserve_aggregation(setup,statuses,recovery,expected):
    from agent_server.infra.db.schema import session_auto_resumes
    from sqlalchemy import insert
    s=setup
    row=create(s)
    for slot in range(len(statuses)):
        row=asyncio.run(s.svc.start(row['id'],slot,user_id=s.user_id))
    async def seed():
        for slot,status in enumerate(statuses):
            await s.store.set_session_status(row['candidates'][slot]['sessionId'],status)
        # Discard unstarted slots so all stopped includes exactly the tested candidates.
        for slot in range(len(statuses),len(row['candidates'])):
            await s.store.change_task_group(row['id'],user_id=s.user_id,slot=slot,patch={'phase':'discarded'})
        if recovery:
            sid=row['candidates'][len(statuses)-1]['sessionId']
            session=await s.store.get_session(sid)
            async with s.store._engine.begin() as conn:
                await conn.execute(insert(session_auto_resumes).values(id='group-durable-recovery',
                    session_id=sid,state=recovery,payload=json.dumps({'generation':0,
                        'externalSessionId':session.externalSessionId,'runtimeId':session.runtimeId}),
                    next_check_at=0,lease_until=0))
    asyncio.run(seed())
    for _ in range(2):
        assert card(s,row['id'])['automaticColumn']==expected
    # The projection never rewrites original errors; new genuine execution wins.
    sid=row['candidates'][0]['sessionId']
    assert asyncio.run(s.store.get_session(sid)).status==statuses[0]
    asyncio.run(s.store.set_session_status(sid,'running'))
    assert card(s,row['id'])['automaticColumn']=='doing'


def test_passed_loop_leaves_only_the_group_selection_for_a_human(setup):
    from agent_server.core.models import TimelineItemIn

    s = setup
    gid = create(s)["id"]
    row = asyncio.run(s.svc.start(gid, 0, user_id=s.user_id))
    sid = row["candidates"][0]["sessionId"]

    def append(key, role):
        asyncio.run(s.store.upsert_timeline_item(
            session_id=sid, append=True, item=TimelineItemIn(
                id=key, sessionId=sid, type="system" if role == "system" else "message",
                role=role, status="done", content={"text": key}, source={"runtime": "platform"},
                orderSeq=0, contentHash=key)))

    def columns():
        return tuple(card(s, key)["automaticColumn"] for key in (sid, gid))

    append("reply", "assistant")
    loop = dict(id="board-projection", userId=s.user_id, authorSessionId=sid,
                projectId=row["projectId"], state="pending_review", enabled=True, history=[])
    asyncio.run(s.store.create_review_loop(loop))
    assert columns() == ("doing", "doing")
    loop.update(stage="awaiting_tests")
    asyncio.run(s.store.save_review_loop(loop))
    assert columns() == ("review", "review")
    loop.update(stage="pending", state="decision_required", enabled=False)
    asyncio.run(s.store.save_review_loop(loop))
    assert columns() == ("review", "review")
    loop.update(pauseReason="user_stop")
    asyncio.run(s.store.save_review_loop(loop))
    assert "review" not in columns()
    append("review-consensus-board-projection-1", "system")
    loop.update(state="pending_review", enabled=False, outcome="pass", history=[{"round": 1}])
    asyncio.run(s.store.save_review_loop(loop))
    assert columns() == ("done", "review")
    append("next-request", "user")
    assert columns() == ("todo", "todo")
