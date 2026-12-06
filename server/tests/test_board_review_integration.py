import asyncio

from test_review_loop import api, enabled, polling, setup, step, task_setup

from agent_server.core.models import TimelineItemIn

__all__ = ["api", "polling", "setup", "task_setup"]


def test_real_review_pass_moves_session_but_group_still_requires_merge(setup):
    s = setup
    def columns():
        response = s.client.get("/api/v2/task-groups/board", headers=s.headers)
        assert response.status_code == 200, response.text
        return {c["id"]: c["automaticColumn"] for col in response.json()["columns"] for c in col["cards"]}
    row = enabled(s)
    assert columns()[s.sid] == columns()[s.group_id] == "review"
    row = step(s, row, 5)
    assert row["outcome"] == "pass" and not row["enabled"]
    for _ in range(2):
        result = columns()
        assert result[s.sid] == "done"
        assert result[s.group_id] == "review"
    # A new real message invalidates old completion, even after going idle again.
    asyncio.run(s.store.upsert_timeline_item(session_id=s.sid, item=TimelineItemIn(
        id="next-business-request", sessionId=s.sid, type="message", role="user", status="done",
        content={"text": "new work"}, source={"runtime": "platform"}, orderSeq=0, contentHash="new-work"), append=True))
    asyncio.run(s.store.set_session_status(s.sid, "running"))
    assert columns()[s.sid] == "doing"
    asyncio.run(s.store.set_session_status(s.sid, "idle"))
    assert columns()[s.sid] == "review"


def test_current_review_blocks_a_dispatch_marker_but_not_real_running_work(setup):
    s = setup
    enabled(s)
    asyncio.run(s.store.change_task_group(s.group_id, user_id=s.user_id, slot=0, patch={'phase':'dispatching'}))
    def column():
        response=s.client.get('/api/v2/task-groups/board',headers=s.headers)
        assert response.status_code==200,response.text
        return next(card['automaticColumn'] for col in response.json()['columns'] for card in col['cards'] if card['id']==s.group_id)
    assert column()=='review'
    asyncio.run(s.store.set_session_status(s.sid,'running'))
    assert column()=='doing'
    asyncio.run(s.store.set_session_status(s.sid,'idle'))
    assert column()=='review'


def test_historical_group_review_does_not_hide_a_new_candidate_dispatch(setup):
    s=setup
    asyncio.run(s.store.change_task_group(s.group_id,user_id=s.user_id,patch={'reviewState':'reviewing'}))
    asyncio.run(s.store.change_task_group(s.group_id,user_id=s.user_id,slot=0,patch={'phase':'dispatching'}))
    response=s.client.get('/api/v2/task-groups/board',headers=s.headers)
    assert response.status_code==200,response.text
    card=next(card for col in response.json()['columns'] for card in col['cards'] if card['id']==s.group_id)
    assert card['automaticColumn']=='doing'


def test_candidate_review_without_group_review_overrides_stale_dispatch(setup):
    s = setup
    enabled(s)
    asyncio.run(s.store.change_task_group(
        s.group_id, user_id=s.user_id, patch={"reviewState": None}
    ))
    asyncio.run(s.store.change_task_group(
        s.group_id, user_id=s.user_id, slot=0, patch={"phase": "dispatching"}
    ))

    def columns():
        response = s.client.get("/api/v2/task-groups/board", headers=s.headers)
        assert response.status_code == 200, response.text
        return {card["id"]: card["automaticColumn"]
                for column in response.json()["columns"] for card in column["cards"]}

    assert columns()[s.sid] == columns()[s.group_id] == "review"
    asyncio.run(s.store.set_session_status(s.sid, "running"))
    assert columns()[s.group_id] == "doing"
    asyncio.run(s.store.set_session_status(s.sid, "idle"))
    assert columns()[s.group_id] == "review"



def test_other_candidate_durable_queue_beats_review_but_review_blocks_its_own_queue(setup):
    from agent_server.core.auto_resume import Queued

    s = setup
    enabled(s)
    asyncio.run(s.store.change_task_group(s.group_id, user_id=s.user_id, patch={"reviewState": None}))
    row = asyncio.run(s.svc.start(s.group_id, 1, user_id=s.user_id))
    sibling = row["candidates"][1]["sessionId"]

    def columns():
        response = s.client.get("/api/v2/task-groups/board", headers=s.headers)
        assert response.status_code == 200, response.text
        return {card["id"]: card["automaticColumn"]
                for column in response.json()["columns"] for card in column["cards"]}

    def queue(sid, revision, items):
        response = s.client.put(f"/sessions/{sid}/auto-resume/queue", headers=s.headers,
                               json={"origin": "r6-board-queue", "revision": revision, "items": items})
        assert response.status_code == 200, response.text

    queue(s.sid, 0, [{"id": "blocked-by-review", "content": "review must finish first"}])
    assert columns()[s.sid] == columns()[s.group_id] == "review"
    message = Queued(id="other-candidate-work", content="queued actual work")
    queue(sibling, 0, [message.model_dump()])
    result = columns()
    assert result[s.sid] == "review"
    # A-9 (P2-A9): a queued mirror row with no Server-side dispatcher (paused
    # queue, closed browser) is not running work; it only blocks completion.
    assert result[sibling] != "doing" and result[sibling] != "done"
    assert result[s.group_id] == "review"
    assert sibling not in asyncio.run(s.store.board_session_progress(user_id="not-the-owner"))
    assert asyncio.run(s.store.claim_manual_resume_queue(sibling, message.message())) == "claimed"
    # A sending marker alone is not proof of valid dispatch.
    assert columns()[s.group_id] == "review"
    session = asyncio.run(s.store.get_session(sibling))
    asyncio.run(s.store.start_active_run(session_id=sibling, runtime=session.runtime,
                                       runtime_id=session.runtimeId, external_session_id=session.externalSessionId))
    assert columns()[sibling] == columns()[s.group_id] == "doing"
    asyncio.run(s.store.clear_active_run(sibling))
    assert columns()[s.group_id] == "review"

    for runtime_id, external_id in [("rti_other", session.externalSessionId),
                                     (session.runtimeId, "old-native-execution")]:
        asyncio.run(s.store.start_active_run(session_id=sibling, runtime=session.runtime,
                                           runtime_id=runtime_id, external_session_id=external_id))
        assert columns()[s.group_id] == "review"
        asyncio.run(s.store.clear_active_run(sibling))
