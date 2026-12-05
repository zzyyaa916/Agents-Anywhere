import asyncio

from agent_server.core.models import TimelineItemIn
from test_review_loop import api, enabled, polling, setup, step, task_setup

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
