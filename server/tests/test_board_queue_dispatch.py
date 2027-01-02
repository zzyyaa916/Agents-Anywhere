"""A-9: a queued mirror row needs a real Server-side dispatcher to count as doing."""

import asyncio
import json

from sqlalchemy import text
from test_connector_deletion import api as api_fixture
from test_execution_lifecycle_integration import accept, column, finish, r1  # noqa: F401

from agent_server.core.models import TimelineItemIn

api = api_fixture


def sql(store, statement, **params):
    async def run():
        async with store._engine.begin() as conn:
            await conn.execute(text(statement), params)
    asyncio.run(run())


def queue(store, sid, state, qid="q1"):
    sql(store, "INSERT INTO session_resume_queue(session_id,id,origin,state,payload,digest) "
               "VALUES (:s,:i,'browser-1',:st,'{}','d')", s=sid, i=qid, st=state)


def active_run(store, sid):
    sql(store, "INSERT INTO session_active_runs(session_id,runtime,runtime_id,external_session_id,status,"
               "started_at,updated_at) SELECT id,runtime,runtime_id,external_session_id,'running','t','t' "
               "FROM sessions WHERE id=:s", s=sid)


def recovery(store, sid, generation=0):
    async def run():
        async with store._engine.begin() as conn:
            row = (await conn.execute(text("SELECT external_session_id, runtime_id FROM sessions WHERE id=:s"),
                                      {"s": sid})).one()
            payload = json.dumps({"generation": generation, "externalSessionId": row[0], "runtimeId": row[1]})
            await conn.execute(text("INSERT INTO session_auto_resumes(id,session_id,state,payload,next_check_at,"
                                    "lease_until) VALUES ('r1',:s,'waiting',:p,0,0)"), {"s": sid, "p": payload})
    asyncio.run(run())


def add_work(store, sid):
    asyncio.run(store.upsert_timeline_item(session_id=sid, item=TimelineItemIn(
        id="prior-work", sessionId=sid, type="message", role="user", status="done",
        content={"text": "earlier"}, source={"runtime": "platform"}, orderSeq=0, contentHash="w"), append=True))


def test_queued_without_dispatcher_is_not_doing(r1):  # noqa: F811
    client, headers, store, _device, sid = r1
    queue(store, sid, "queued")
    assert column(client, headers, sid)[0] == "todo"  # paused / browser closed, nothing started
    add_work(store, sid)
    assert column(client, headers, sid)[0] == "todo"  # paused queue, no human decision


def test_queued_blocks_r1_completion(r1):  # noqa: F811
    client, headers, store, device, sid = r1
    finish(store, device, sid, accept(store, sid))
    assert column(client, headers, sid)[0] == "done"
    queue(store, sid, "queued")
    assert column(client, headers, sid)[0] == "todo"  # paused queue, no human decision


def test_queued_with_valid_recovery_waits_in_todo(r1):  # noqa: F811
    client, headers, store, _device, sid = r1
    queue(store, sid, "queued")
    recovery(store, sid)
    assert column(client, headers, sid)[0] == "todo"


def test_queued_with_stale_generation_recovery_is_not_doing(r1):  # noqa: F811
    client, headers, store, _device, sid = r1
    queue(store, sid, "queued")
    recovery(store, sid, generation=7)
    assert column(client, headers, sid)[0] == "todo"


def test_sending_claimed_by_running_run_is_doing_but_stale_marker_is_not(r1):  # noqa: F811
    client, headers, store, _device, sid = r1
    queue(store, sid, "sending")
    assert column(client, headers, sid)[0] == "todo"  # historical dispatch marker only
    active_run(store, sid)
    assert column(client, headers, sid)[0] == "doing"
