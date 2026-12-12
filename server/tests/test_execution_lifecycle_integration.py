"""R1 execution lifecycle on real PostgreSQL: migration, CAS, notifications, board."""

import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from test_connector_deletion import add_session, create_device, create_project
from test_connector_deletion import api as api_fixture

from agent_server.core import execution_lifecycle as lc
from agent_server.services.connector_notifications import (
    ExecutionLifecycleNotificationHandler,
)

api = api_fixture


@pytest.fixture
def r1(api):
    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "R1")
    sid = add_session(client, device, project, "native-r1")
    store = client.app.state.store
    asyncio.run(store.set_session_status(sid, "idle"))
    # The live connection registers its process as the trusted lifecycle host.
    asyncio.run(store.record_connector_connection(device, instance_id="host-1"))
    return client, headers, store, device, sid


def column(client, headers, sid):
    response = client.get("/api/v2/task-groups/board", headers=headers)
    assert response.status_code == 200, response.text
    card = next(c for col in response.json()["columns"] for c in col["cards"] if c["id"] == sid)
    return card["automaticColumn"], card["workRevision"]


def notify(store, device, sid, event, binding=None, *, seq, native="turn-1", host="host-1", **extra):
    params = {"sessionId": sid, "runtime": "codex", "runtimeId": "codex", "event": event,
              "instanceId": host, "hostEpoch": host, "nativeExecutionId": native,
              "observationSeq": seq, **extra}
    if binding:
        params["executionBinding"] = {"version": 1, **binding}
    return asyncio.run(ExecutionLifecycleNotificationHandler(store).apply(
        connector_id=device, method="session.executionLifecycle", params=params))


def accept(store, sid):
    reg = asyncio.run(store.transition_execution_lifecycle(
        sid, lambda cur: lc.accept_work(cur, source="user", accepted_at=1.0, attempt_id=lc.new_id()),
        repair_invalid=True))
    return {"workId": reg["work"]["workId"], "attemptId": reg["work"]["attemptId"]}


def finish(store, device, sid, binding, *, base=1, native="turn-1"):
    notify(store, device, sid, "started", binding, seq=base, native=native)
    notify(store, device, sid, "terminal", binding, seq=base + 1, native=native,
           outcome="normal", normalSource="codex.turn.completed")
    notify(store, device, sid, "drained", binding, seq=base + 2, native=native)


def test_legacy_session_without_lifecycle_never_auto_completes(r1):
    client, headers, _store, _device, sid = r1
    assert column(client, headers, sid) == ("todo", None)


def test_native_normal_end_and_drain_complete_then_new_work_reopens(r1):
    client, headers, store, device, sid = r1
    binding = accept(store, sid)
    assert column(client, headers, sid)[0] != "done"
    notify(store, device, sid, "started", binding, seq=1)
    notify(store, device, sid, "terminal", binding, seq=2, outcome="normal", normalSource="codex.turn.completed")
    assert column(client, headers, sid)[0] != "done"  # terminal is not drain
    notify(store, device, sid, "drained", binding, seq=3)
    done, revision = column(client, headers, sid)
    assert done == "done" and revision == 4
    nxt = accept(store, sid)
    assert column(client, headers, sid)[0] != "done"
    # Late duplicate/old-binding events cannot restore completion.
    notify(store, device, sid, "drained", binding, seq=9)
    notify(store, device, sid, "terminal", binding, seq=10, outcome="normal", normalSource="codex.turn.completed")
    assert column(client, headers, sid)[0] != "done"
    finish(store, device, sid, nxt, base=11, native="turn-2")
    assert column(client, headers, sid)[0] == "done"


@pytest.mark.parametrize("outcome", ["failed", "cancelled", "interrupted", "unknown"])
def test_stopping_outcomes_go_to_review(r1, outcome):
    client, headers, store, device, sid = r1
    binding = accept(store, sid)
    notify(store, device, sid, "started", binding, seq=1)
    notify(store, device, sid, "terminal", binding, seq=2, outcome=outcome)
    notify(store, device, sid, "drained", binding, seq=3)
    assert column(client, headers, sid)[0] == "review"


def test_running_status_beats_completion_and_native_autonomous_start_reopens(r1):
    client, headers, store, device, sid = r1
    finish(store, device, sid, accept(store, sid))
    asyncio.run(store.set_session_status(sid, "running"))
    assert column(client, headers, sid)[0] == "doing"
    asyncio.run(store.set_session_status(sid, "idle"))
    assert column(client, headers, sid)[0] == "done"
    notify(store, device, sid, "nativeStarted", seq=20, native="goal-turn-2", source="goal")
    assert column(client, headers, sid)[0] != "done"


def test_other_connector_cannot_write_lifecycle(r1):
    client, headers, store, _device, sid = r1
    other = create_device(client, headers, name="Other")
    binding = accept(store, sid)
    from agent_server.services.connector_notifications import (
        NotificationValidationError,
    )
    with pytest.raises(NotificationValidationError):
        notify(store, other, sid, "started", binding, seq=1)
    reg, ok = asyncio.run(store.read_execution_lifecycle(sid))
    assert ok and reg["execution"] is None


def test_concurrent_cas_serialises_every_transition(r1):
    _client, _headers, store, _device, sid = r1

    async def race():
        async def one(_):
            await store.transition_execution_lifecycle(
                sid, lambda cur: lc.accept_work(cur, source="user", accepted_at=1.0), repair_invalid=True)
        await asyncio.gather(*(one(i) for i in range(6)))
        return await store.read_execution_lifecycle(sid)

    reg, ok = asyncio.run(race())
    assert ok and reg["serverRevision"] == 6


def test_stale_writer_cas_updates_zero_rows(r1):
    _client, _headers, store, _device, sid = r1
    accept(store, sid)

    async def run():
        async with store._engine.connect() as conn:
            raw = (await conn.execute(text("SELECT execution_lifecycle_json FROM sessions WHERE id=:s"),
                                      {"s": sid})).scalar_one()
        await store.transition_execution_lifecycle(
            sid, lambda cur: lc.accept_work(cur, source="user", accepted_at=2.0), repair_invalid=True)
        async with store._engine.begin() as conn:
            result = await conn.execute(text(
                "UPDATE sessions SET execution_lifecycle_json=:n WHERE id=:s "
                "AND execution_lifecycle_json IS NOT DISTINCT FROM :e"), {"n": raw, "s": sid, "e": raw})
            return result.rowcount

    assert asyncio.run(run()) == 0


def test_unreadable_register_is_not_completed_and_new_work_repairs(r1):
    client, headers, store, device, sid = r1

    async def corrupt():
        async with store._engine.begin() as conn:
            await conn.execute(text("UPDATE sessions SET execution_lifecycle_json=:v WHERE id=:s"),
                               {"v": '{"version":99}', "s": sid})
    asyncio.run(corrupt())
    assert column(client, headers, sid)[0] != "done"
    with pytest.raises(lc.LifecycleRejected):
        asyncio.run(store.transition_execution_lifecycle(sid, lambda cur: lc.require_review(cur)))
    finish(store, device, sid, accept(store, sid))
    assert column(client, headers, sid)[0] == "done"


def test_database_constraints_reject_invalid_and_oversize(r1):
    _client, _headers, store, _device, sid = r1

    async def write(value):
        async with store._engine.begin() as conn:
            await conn.execute(text("UPDATE sessions SET execution_lifecycle_json=:v WHERE id=:s"),
                               {"v": value, "s": sid})

    for bad in ("not json", "[]", '{"a":"' + "x" * 8200 + '"}'):
        with pytest.raises(IntegrityError) as err:
            asyncio.run(write(bad))
        assert getattr(err.value.orig, "sqlstate", None) == "23514" or "23514" in str(err.value)


def test_v2_73_migration_round_trip(fresh_database_url):
    from alembic import command

    from agent_server.infra.db.migrations import _alembic_config, upgrade_database

    upgrade_database(db_url=fresh_database_url, revision="v2_74")

    async def columns():
        engine = create_async_engine(fresh_database_url)
        try:
            async with engine.connect() as conn:
                col = (await conn.execute(text(
                    "SELECT count(*) FROM information_schema.columns WHERE table_name='sessions' "
                    "AND column_name='execution_lifecycle_json'"))).scalar_one()
                cons = (await conn.execute(text(
                    "SELECT count(*) FROM pg_constraint WHERE conrelid='sessions'::regclass "
                    "AND conname LIKE 'ck_sessions_execution_lifecycle_%' AND convalidated"))).scalar_one()
                ver = (await conn.execute(text("SELECT version_num FROM alembic_version"))).scalar_one()
                return col, cons, ver
        finally:
            await engine.dispose()

    assert asyncio.run(columns()) == (1, 2, "v2_74")
    command.downgrade(_alembic_config(fresh_database_url), "v2_72")
    assert asyncio.run(columns()) == (0, 0, "v2_72")
    command.upgrade(_alembic_config(fresh_database_url), "v2_73")
    assert asyncio.run(columns()) == (1, 2, "v2_73")


def test_http_create_and_send_accept_work_before_dispatch_and_bind(api, monkeypatch):
    """Real API path: PG acceptance precedes RPC; binding is sent; failure records control."""
    from test_backend_mvp import seed_codex_model_catalog, seed_runtime_capabilities

    client, headers = api
    connector = create_device(client, headers)
    project = create_project(client, headers, connector, "bind")
    seed_codex_model_catalog(client.app, connector)
    seed_runtime_capabilities(client.app, connector, "codex", "catalog.model", "session.send_message")
    store = client.app.state.store
    seen = []
    fail = {"on": False}

    async def is_online(cid):
        return cid == connector

    async def request(cid, method, params, *, timeout=30, late_callback=None):
        if method == "session.capabilities":
            return {"capabilitySet": {"revision": 1, "capabilities": [{
                "capabilityId": "session.send_message", "scope": "session", "runtime": "codex",
                "sessionId": params["sessionId"], "supported": True, "available": True, "allowed": True}]}}
        if method not in {"session.create", "session.send_message"}:
            return {"ok": True}
        reg, _ = await store.read_execution_lifecycle(params["sessionId"])
        seen.append((method, dict(params), reg))
        if fail["on"]:
            return {"ok": False, "code": "boom", "message": "boom"}
        return {"sessionId": params["sessionId"], "externalSessionId": "native-" + params["sessionId"], "turnId": "t"}

    monkeypatch.setattr(client.app.state.rpc, "is_online", is_online)
    monkeypatch.setattr(client.app.state.rpc, "request", request)
    response = client.post("/api/v2/sessions/create-and-start", headers=headers, json={
        "connectorId": connector, "projectId": project, "runtime": "codex", "content": "go", "cwd": "/work/bind"})
    assert response.status_code == 200, response.text
    sid = response.json()["session"]["id"]
    method, params, reg = seen[-1]
    assert method == "session.create"
    # Accepted in PG before the RPC was issued, and the RPC carries the same binding.
    assert reg is not None and params["executionBinding"] == {
        "version": 1, "workId": reg["work"]["workId"], "attemptId": reg["work"]["attemptId"]}
    asyncio.run(store.clear_active_run(sid))
    asyncio.run(store.set_session_status(sid, "idle"))
    response = client.post(f"/api/v2/sessions/{sid}/runtime/messages", headers=headers, json={"content": "next"})
    assert response.status_code == 200, response.text
    method, params, reg2 = seen[-1]
    assert method == "session.send_message" and reg2["work"]["workId"] != reg["work"]["workId"]
    assert params["executionBinding"]["workId"] == reg2["work"]["workId"]
    fail["on"] = True
    response = client.post(f"/api/v2/sessions/{sid}/runtime/messages", headers=headers, json={"content": "again"})
    assert response.status_code == 409, response.text
    final, ok = asyncio.run(store.read_execution_lifecycle(sid))
    assert ok and final["control"]["kind"] == "failed"


@pytest.mark.parametrize("damage", ["drop_object", "not_valid", "none"])
def test_unversioned_v2_73_only_recognised_when_complete(fresh_database_url, damage):
    from sqlalchemy import create_engine
    from test_database_migrations import _sync_url

    from agent_server.infra.db.migrations import UnversionedDatabase, classify_database

    upgrade_database_url = fresh_database_url
    from agent_server.infra.db.migrations import upgrade_database
    upgrade_database(db_url=upgrade_database_url, revision="v2_73")
    engine = create_engine(_sync_url(fresh_database_url))
    try:
        with engine.begin() as conn:
            conn.execute(text("DROP TABLE alembic_version"))
            if damage == "drop_object":
                conn.execute(text("ALTER TABLE sessions DROP CONSTRAINT ck_sessions_execution_lifecycle_object"))
            if damage == "not_valid":
                conn.execute(text("ALTER TABLE sessions DROP CONSTRAINT ck_sessions_execution_lifecycle_size"))
                conn.execute(text("ALTER TABLE sessions ADD CONSTRAINT ck_sessions_execution_lifecycle_size "
                                  "CHECK (execution_lifecycle_json IS NULL OR "
                                  "octet_length(execution_lifecycle_json) <= 8192) NOT VALID"))
    finally:
        engine.dispose()
    expected = UnversionedDatabase("v2", "v2_73") if damage == "none" else UnversionedDatabase("unknown")
    assert asyncio.run(classify_database(fresh_database_url)) == expected



def test_retired_host_cannot_reopen_after_reconnect(r1):
    """R1-CX-02 on real PG: only the live connection's registered process is trusted."""
    _client, _headers, store, device, sid = r1
    notify(store, device, sid, "nativeStarted", seq=1, native="old-turn")
    old, _ = asyncio.run(store.read_execution_lifecycle(sid))
    # Connector restarts: the new connection registers a new process instance.
    asyncio.run(store.record_connector_connection(device, instance_id="host-2"))
    notify(store, device, sid, "nativeStarted", seq=1, native="new-turn", host="host-2")
    current, _ = asyncio.run(store.read_execution_lifecycle(sid))
    assert current["work"]["workId"] != old["work"]["workId"]
    # Late/replayed facts from the retired process are dropped.
    notify(store, device, sid, "nativeStarted", seq=99, native="old-turn", host="host-1")
    after, _ = asyncio.run(store.read_execution_lifecycle(sid))
    assert after == current
    # A connection that registers no instance (older Connector) trusts nobody.
    asyncio.run(store.record_connector_connection(device, instance_id=None))
    notify(store, device, sid, "nativeStarted", seq=100, native="x", host="host-2")
    assert asyncio.run(store.read_execution_lifecycle(sid))[0] == current


def _admit(store, sid, source):
    from agent_server.services.session_run import SessionRunService

    service = SessionRunService.__new__(SessionRunService)
    service._store = store
    return asyncio.run(service._accept_execution_work(sid, source=source))


def test_auto_resume_continues_unfinished_work_but_new_work_after_completion(r1):
    client, headers, store, device, sid = r1
    first = _admit(store, sid, "user")
    notify(store, device, sid, "started", first, seq=1)
    notify(store, device, sid, "terminal", first, seq=2, outcome="failed")  # e.g. quota interruption
    resumed = _admit(store, sid, "autoResume")
    assert resumed["workId"] == first["workId"] and resumed["attemptId"] != first["attemptId"]
    reg, _ = asyncio.run(store.read_execution_lifecycle(sid))
    assert reg["terminal"] is None and reg["control"] is None and reg["work"]["source"] == "user"
    finish(store, device, sid, resumed, base=3, native="turn-2")
    assert column(client, headers, sid)[0] == "done"
    again = _admit(store, sid, "autoResume")  # nothing unfinished: this is new work
    assert again["workId"] != first["workId"]
    reg, _ = asyncio.run(store.read_execution_lifecycle(sid))
    assert reg["work"]["source"] == "autoResume"


@pytest.mark.parametrize("source", ["queue", "review", "scheduled", "forward"])
def test_entry_sources_recorded(r1, source):
    _client, _headers, store, _device, sid = r1
    _admit(store, sid, source)
    reg, _ = asyncio.run(store.read_execution_lifecycle(sid))
    assert reg["work"]["source"] == source


def test_review_pass_binds_to_reviewed_work():
    from agent_server.infra.repositories.review_loop import _review_matches_work

    reg = lc.accept_work(None, source="user", accepted_at=1.0)
    assert _review_matches_work(None, None)  # legacy session keeps the timeline rule
    assert _review_matches_work(reg, reg["work"]["workId"])
    assert not _review_matches_work(reg, None)
    newer = lc.accept_work(reg, source="user", accepted_at=2.0)
    assert not _review_matches_work(newer, reg["work"]["workId"])


def _goal(store, sid, status, *, current, ended_at=None):
    async def run():
        async with store._engine.begin() as conn:
            await conn.execute(text("DELETE FROM session_goal_state WHERE session_id=:s"), {"s": sid})
            await conn.execute(text("DELETE FROM session_goals WHERE session_id=:s"), {"s": sid})
            await conn.execute(text(
                "INSERT INTO session_goals(session_id,goal_id,status,source_revision,payload,created_at,updated_at,"
                "ended_at) VALUES (:s,'g1',:st,1,'{}','t','t',:e)"), {"s": sid, "st": status, "e": ended_at})
            await conn.execute(text(
                "INSERT INTO session_goal_state(session_id,current_goal_id,last_outcome_goal_id,payload,observed_at,"
                "updated_at) VALUES (:s,:c,:o,'{}','t','t')"),
                {"s": sid, "c": "g1" if current else None, "o": None if current else "g1"})
    asyncio.run(run())


def _goal_turn(store, device, sid, native, base, outcome="normal"):
    notify(store, device, sid, "nativeStarted", seq=base, native=native, source="goal")
    notify(store, device, sid, "terminal", seq=base + 1, native=native, outcome=outcome,
           normalSource="codex.turn.completed" if outcome == "normal" else None)
    notify(store, device, sid, "drained", seq=base + 2, native=native)


def test_ta02_goal_completes_only_after_goal_complete_and_drained_turn(r1):
    client, headers, store, device, sid = r1
    _goal(store, sid, "active", current=True)
    _goal_turn(store, device, sid, "goal-turn-1", 1)
    assert column(client, headers, sid)[0] != "done"  # Goal still open
    _goal(store, sid, "complete", current=True, ended_at="2999-01-01T00:00:00Z")
    assert column(client, headers, sid)[0] == "done"
    # A new Goal continuation turn invalidates the completion until it drains.
    notify(store, device, sid, "nativeStarted", seq=10, native="goal-turn-2", source="goal")
    assert column(client, headers, sid)[0] != "done"
    notify(store, device, sid, "terminal", seq=11, native="goal-turn-2", outcome="normal",
           normalSource="codex.turn.completed")
    notify(store, device, sid, "drained", seq=12, native="goal-turn-2")
    assert column(client, headers, sid)[0] == "done"
    # New user work invalidates the Goal completion.
    accept(store, sid)
    assert column(client, headers, sid)[0] != "done"


@pytest.mark.parametrize("status", ["failed", "cleared"])
def test_ta02_failed_or_cancelled_goal_goes_to_review(r1, status):
    client, headers, store, device, sid = r1
    _goal_turn(store, device, sid, "goal-turn-1", 1)
    _goal(store, sid, status, current=False, ended_at="2999-01-01T00:00:00Z")
    assert column(client, headers, sid)[0] == "review"


def test_ta02_non_normal_goal_turn_never_completes(r1):
    client, headers, store, device, sid = r1
    _goal(store, sid, "complete", current=True, ended_at="2999-01-01T00:00:00Z")
    _goal_turn(store, device, sid, "goal-turn-1", 1, outcome="interrupted")
    assert column(client, headers, sid)[0] == "review"


def test_ta02_unbound_terminal_rejected_for_dispatched_work_and_untrusted_host(r1):
    _client, _headers, store, device, sid = r1
    binding = accept(store, sid)
    notify(store, device, sid, "started", binding, seq=1)
    notify(store, device, sid, "terminal", seq=2, outcome="normal", normalSource="codex.turn.completed")
    reg, _ = asyncio.run(store.read_execution_lifecycle(sid))
    assert reg["terminal"] is None  # Server-dispatched work requires its binding
    asyncio.run(store.record_connector_connection(device, instance_id="host-2"))
    _goal_turn(store, device, sid, "goal-x", 3)  # reported by the retired host-1
    reg2, _ = asyncio.run(store.read_execution_lifecycle(sid))
    assert reg2 == reg


@pytest.mark.parametrize("field,value", [("event", ["terminal"]), ("event", {"a": 1}),
                                         ("source", ["goal"]), ("outcome", ["normal"]), ("outcome", {"x": 1})])
def test_r1cx01_notification_entry_rejects_non_string_enums(r1, field, value):
    from agent_server.services.connector_notifications import (
        NotificationValidationError,
    )

    _client, _headers, store, device, sid = r1
    binding = accept(store, sid)
    params = {"sessionId": sid, "runtime": "codex", "runtimeId": "codex", "event": "terminal",
              "instanceId": "host-1", "hostEpoch": "host-1", "nativeExecutionId": "t", "observationSeq": 2,
              "executionBinding": {"version": 1, **binding}, "outcome": "normal", "source": "native"}
    if field == "source":
        params["event"] = "nativeStarted"
    params[field] = value
    with pytest.raises(NotificationValidationError):
        asyncio.run(ExecutionLifecycleNotificationHandler(store).apply(
            connector_id=device, method="session.executionLifecycle", params=params))


def test_r1cx02_retired_host_rejected_inside_the_transaction(r1):
    _client, _headers, store, device, sid = r1
    notify(store, device, sid, "nativeStarted", seq=1, native="old-turn")
    asyncio.run(store.record_connector_connection(device, instance_id="host-2"))
    before, _ = asyncio.run(store.read_execution_lifecycle(sid))
    with pytest.raises(lc.LifecycleRejected):
        asyncio.run(store.transition_execution_lifecycle(
            sid, lambda cur: lc.record_native_start(cur, accepted_at=2.0, instance_id="host-1", host_epoch="host-1",
                                                    native_execution_id="late", observation_seq=99,
                                                    trusted_instance="host-1"),
            connector_id=device, required_instance="host-1"))
    assert asyncio.run(store.read_execution_lifecycle(sid))[0] == before


def test_r1cx02_presence_switch_between_read_and_cas_writes_nothing(r1):
    """Deterministic interleaving: host-2 registers after host-1's read passed."""
    from agent_server.infra.repositories import execution_lifecycle as repo

    _client, _headers, store, device, sid = r1
    notify(store, device, sid, "nativeStarted", seq=1, native="turn-a")
    before, _ = asyncio.run(store.read_execution_lifecycle(sid))
    original = repo._CAS
    switched = []

    async def run():
        async with store._engine.begin() as conn:
            class Interleaving:
                async def execute(self, statement, *args, **kwargs):
                    if statement is original and not switched:
                        switched.append(True)
                        async with store._engine.begin() as other:  # B registers and commits now
                            await other.execute(text("UPDATE connectors SET presence_instance_id='host-2' "
                                                     "WHERE id=:c"), {"c": device})
                    return await conn.execute(statement, *args, **kwargs)

            return await repo.transition_lifecycle(
                Interleaving(), sid, lambda cur: lc.record_native_start(
                    cur, accepted_at=3.0, instance_id="host-1", host_epoch="host-1", native_execution_id="late-a",
                    observation_seq=50, trusted_instance="host-1"),
                connector_id=device, required_instance="host-1")

    with pytest.raises(lc.LifecycleRejected):
        asyncio.run(run())
    assert switched and asyncio.run(store.read_execution_lifecycle(sid))[0] == before


@pytest.mark.parametrize("damage", [
    None,
    "ALTER TABLE session_file_grants DROP CONSTRAINT session_file_grants_session_id_fkey",
    "DROP INDEX uq_session_file_grants_active",
    "ALTER TABLE session_file_grants DROP CONSTRAINT ck_session_file_grants_kind",
    "ALTER TABLE session_file_grants ALTER COLUMN root DROP NOT NULL",
    ("ALTER TABLE session_file_grants DROP CONSTRAINT ck_session_file_grants_root; "
    "ALTER TABLE session_file_grants ADD CONSTRAINT ck_session_file_grants_root "
    "CHECK (octet_length(root) BETWEEN 1 AND 4096) NOT VALID"),
])
def test_a12_mig01_unversioned_v2_74_requires_complete_structure(fresh_database_url, damage):
    from sqlalchemy import create_engine
    from test_database_migrations import _sync_url

    from agent_server.infra.db.migrations import (
        UnversionedDatabase,
        classify_database,
        upgrade_database,
    )

    upgrade_database(db_url=fresh_database_url, revision="v2_74")
    engine = create_engine(_sync_url(fresh_database_url))
    try:
        with engine.begin() as conn:
            conn.execute(text("DROP TABLE alembic_version"))
            for statement in (damage or "").split("; "):
                if statement:
                    conn.execute(text(statement))
    finally:
        engine.dispose()
    expected = UnversionedDatabase("v2", "v2_74") if damage is None else UnversionedDatabase("unknown")
    assert asyncio.run(classify_database(fresh_database_url)) == expected


def test_a12_mig01_round_trip_72_73_74_72_74(fresh_database_url):
    from alembic import command

    from agent_server.infra.db.migrations import _alembic_config, upgrade_database

    config = _alembic_config(fresh_database_url)
    upgrade_database(db_url=fresh_database_url, revision="v2_72")
    for step in ("v2_73", "v2_74"):
        command.upgrade(config, step)
    command.downgrade(config, "v2_72")
    command.upgrade(config, "v2_74")

    async def state():
        engine = create_async_engine(fresh_database_url)
        try:
            async with engine.connect() as conn:
                version = (await conn.execute(text("SELECT version_num FROM alembic_version"))).scalar_one()
                grants = (await conn.execute(text("SELECT to_regclass('session_file_grants') IS NOT NULL"))).scalar_one()
                column = (await conn.execute(text(
                    "SELECT count(*) FROM information_schema.columns WHERE table_name='sessions' "
                    "AND column_name='execution_lifecycle_json'"))).scalar_one()
                return version, grants, column
        finally:
            await engine.dispose()

    assert asyncio.run(state()) == ("v2_74", True, 1)
