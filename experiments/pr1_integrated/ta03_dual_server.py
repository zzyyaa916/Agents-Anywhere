"""TA-03: two real Server processes + dedicated PostgreSQL + real Redis.

Interleaves R1 execution-lifecycle facts, auth and realtime state across two
uvicorn instances that share only the database and Redis. Run from server/
with server/.venv/bin/python inside an admitted (aa-task-run) task.

Env: TA03_PG (postgresql://user@host:port, maintenance access), TA03_REDIS
(redis://host:port/db). Prints one JSON receipt; exit 0 only if every check passed.
"""
from __future__ import annotations

import asyncio, json, os, secrets, signal, subprocess, sys, time
import asyncpg, httpx, redis.asyncio as aioredis, websockets

PG, REDIS = os.environ["TA03_PG"], os.environ["TA03_REDIS"]
RUN = secrets.token_hex(4)
DB = f"aa_ta03_{RUN}_test"
PREFIX = f"ta03-{RUN}"
PORTS = (int(os.environ.get("TA03_PORT_A", 56531)), int(os.environ.get("TA03_PORT_B", 56532)))
A, B = (f"http://127.0.0.1:{p}" for p in PORTS)
checks: list[dict] = []


def check(name, ok, **detail):
    checks.append({"check": name, "ok": bool(ok), **detail})
    print(("PASS " if ok else "FAIL ") + name, json.dumps(detail, default=str), flush=True)


def server_env():
    env = dict(os.environ)
    env.update(AGENT_SERVER_DB_URL=f"{PG.replace('postgresql://', 'postgresql+asyncpg://')}/{DB}",
               AGENT_SERVER_REDIS_URL=REDIS, AGENT_SERVER_REDIS_PREFIX=PREFIX,
               AGENT_SERVER_SECRET=secrets.token_hex(32), TZ="Asia/Shanghai")
    env.pop("AGENT_SERVER_INSECURE_DEV_SECRET", None)
    return env


async def wait_up(base):
    async with httpx.AsyncClient() as c:
        for _ in range(240):
            try:
                if (await c.get(f"{base}/api/v2/auth/config")).status_code == 200:
                    return True
            except httpx.HTTPError:
                pass
            await asyncio.sleep(0.5)
    return False


async def main(env, logdir):
    procs = []
    m = await asyncpg.connect(f"{PG}/postgres")
    await m.execute(f'CREATE DATABASE "{DB}"')
    await m.close()
    os.environ.update(env)  # Store() for fixture seeding reads the same DB
    subprocess.run([sys.executable, "-m", "agent_server.infra.db.migrations", "upgrade"], env=env, check=True)
    r = aioredis.from_url(REDIS, decode_responses=True)
    try:
        for name, port in zip("AB", PORTS):
            log = open(f"{logdir}/server-{name}.log", "w")
            procs.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "agent_server.app:create_app", "--factory",
                                           "--host", "127.0.0.1", "--port", str(port), "--no-access-log"],
                                          env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True))
        check("both servers up", all(await asyncio.gather(wait_up(A), wait_up(B))))
        check("two distinct server processes", procs[0].pid != procs[1].pid, pids=[p.pid for p in procs])
        await run_checks(r, env)
    finally:
        for p in procs:
            try:
                os.killpg(p.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        for p in procs:
            try:
                p.wait(20)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
        keys = [k async for k in r.scan_iter(f"{PREFIX}:*")]
        if keys:
            await r.delete(*keys)
        await r.aclose()
        m = await asyncpg.connect(f"{PG}/postgres")
        await m.execute(f'DROP DATABASE IF EXISTS "{DB}" WITH (FORCE)')
        await m.close()


async def run_checks(r, env):
    from agent_server.core import execution_lifecycle as lc
    from agent_server.infra.repositories.facade import Store

    hc = httpx.AsyncClient(timeout=30)
    # 1. Bootstrap token produced by A lives in Redis; registration happens on B.
    await hc.get(f"{A}/api/v2/auth/config")
    raw = await r.get(f"{PREFIX}:setup-token")
    check("setup token shared via Redis", raw is not None)
    reg = await hc.post(f"{B}/api/v2/auth/register", json={"email": "ta03@example.com", "displayName": "TA03",
                        "password": "ta03-password", "setupToken": json.loads(raw)["value"]})
    check("register on B with A's setup token", reg.status_code == 200, status=reg.status_code)
    user = {"Authorization": f"Bearer {reg.json()['accessToken']}"}
    me_a = await hc.get(f"{A}/api/v2/auth/me", headers=user)
    check("token issued by B accepted by A", me_a.status_code == 200, status=me_a.status_code)
    again = await hc.post(f"{A}/api/v2/auth/register", json={"email": "x@example.com", "displayName": "X",
                          "password": "p", "setupToken": json.loads(raw)["value"]})
    check("consumed setup token rejected on A", again.status_code >= 400, status=again.status_code)

    # 2. Connector created on A, authenticated on B, live socket on A (host-1).
    cr = (await hc.post(f"{A}/api/v2/connectors", headers=user, json={"name": "ta03"})).json()
    device, ctoken = cr["connector"]["id"], cr["connectorToken"]
    tok = await hc.post(f"{B}/api/v2/connector/auth", headers={"Authorization": f"Connector {device}:{ctoken}"})
    check("connector auth on B", tok.status_code == 200, status=tok.status_code)
    access = {"Authorization": f"Bearer {tok.json()['accessToken']}"}

    async def connect(base, instance):
        ws = await websockets.connect(base.replace("http", "ws") + "/api/v2/connector/ws",
                                      additional_headers={**access, "x-connector-instance-id": instance})
        asyncio.create_task(_drain(ws))
        await asyncio.sleep(1.0)
        return ws

    ws1 = await connect(A, "host-1")
    store = Store()
    owner = (await store.get_connector(device)).userId
    project = await store.create_project(user_id=owner, connector_id=device, name="TA03",
                                         workspace_path="/work/ta03", manually_created=True)
    sess = await store.create_session(connector_id=device, project_id=project.id, runtime="codex",
                                      external_session_id="native-ta03", title="ta03", cwd=None)
    sid = sess.id
    await store.set_session_status(sid, "idle")

    async def accept():
        reg = await store.transition_execution_lifecycle(
            sid, lambda cur: lc.accept_work(cur, source="user", accepted_at=time.time(), attempt_id=lc.new_id()),
            repair_invalid=True)
        return {"workId": reg["work"]["workId"], "attemptId": reg["work"]["attemptId"]}

    async def notify(base, event, binding, seq, native="turn-1", host="host-1", **extra):
        params = {"sessionId": sid, "runtime": "codex", "runtimeId": "codex", "event": event, "instanceId": host,
                  "hostEpoch": host, "nativeExecutionId": native, "observationSeq": seq,
                  "executionBinding": {"version": 1, **binding}, **extra}
        resp = await hc.post(f"{base}/api/v2/connector/ingest", headers=access,
                             json={"notifications": [{"method": "session.executionLifecycle", "params": params}]})
        return resp.status_code, resp.json() if resp.headers.get("content-type", "").startswith("application/json") else resp.text

    async def board(base):
        resp = await hc.get(f"{base}/api/v2/task-groups/board", headers=user)
        card = next(c for col in resp.json()["columns"] for c in col["cards"] if c["id"] == sid)
        return card["automaticColumn"], card["workRevision"]

    # 3. Dashboard ticket: issued on A, consumed once on B (Redis), replay on A refused.
    t = (await hc.post(f"{A}/api/v2/ws-ticket", headers=user, json={"clientId": "ta03", "scope": {"dashboard": True}})).json()["ticket"]
    dash = await websockets.connect(B.replace("http", "ws") + f"/api/v2/dashboard/ws?ticket={t}")
    snap = json.loads(await asyncio.wait_for(dash.recv(), 15))
    check("dashboard ticket from A consumed on B", isinstance(snap, dict))
    try:
        replay = await websockets.connect(A.replace("http", "ws") + f"/api/v2/dashboard/ws?ticket={t}")
        await asyncio.wait_for(replay.recv(), 5)
        refused = False
    except (websockets.ConnectionClosed, websockets.InvalidStatus):
        refused = True
    check("ticket replay on A refused", refused)

    # 4. Lifecycle interleaved across instances.
    b1 = await accept()
    s1 = await notify(A, "started", b1, 1)
    s2 = await notify(B, "terminal", b1, 2, outcome="normal", normalSource="codex.turn.completed")
    col_mid = await board(A)
    s3 = await notify(A, "drained", b1, 3)
    col_b, col_a = await board(B), await board(A)
    check("started@A terminal@B not done before drain", col_mid[0] != "done", col=col_mid, ingest=[s1, s2])
    check("drained@A -> done visible on both", col_b == col_a and col_b[0] == "done", A=col_a, B=col_b, ingest=s3)
    msgs = []
    try:
        while True:
            msgs.append(json.loads(await asyncio.wait_for(dash.recv(), 5)))
    except (asyncio.TimeoutError, websockets.ConnectionClosed):
        pass
    check("dashboard on B received updates caused on A (Redis pub/sub)", len(msgs) > 0, messages=len(msgs))

    b2 = await accept()
    late = [await notify(B, "drained", b1, 9), await notify(A, "terminal", b1, 10, outcome="normal",
                                                             normalSource="codex.turn.completed")]
    check("stale binding cannot restore completion", (await board(B))[0] != "done", late=late)

    # 5. Concurrent duplicate deliveries to both instances: idempotent, no lost update.
    rev0 = (await board(A))[1]
    ev = [("started", 11, {}), ("terminal", 12, {"outcome": "normal", "normalSource": "codex.turn.completed"}),
          ("drained", 13, {})]
    for name, seq, extra in ev:  # each phase delivered 8x concurrently, 4 per instance
        await asyncio.gather(*(notify(A if i % 2 else B, name, b2, seq, native="turn-2", **extra) for i in range(8)))
    ca, cb = await board(A), await board(B)
    check("concurrent duplicates across instances converge", ca == cb and ca[0] == "done" and ca[1] == rev0 + 3,
          A=ca, B=cb, rev0=rev0)

    # 6. Concurrent CAS race: 16 accepts split across processes via the shared DB.
    async def accept_in_subprocess():
        code = ("import asyncio,time,sys;from agent_server.core import execution_lifecycle as lc;"
                "from agent_server.infra.repositories.facade import Store\n"
                "async def m():\n s=Store();r=await s.transition_execution_lifecycle(sys.argv[1],lambda c: lc.accept_work(c,source='user',accepted_at=time.time(),attempt_id=lc.new_id()),repair_invalid=True);print(r['serverRevision'])\n"
                "asyncio.run(m())")
        p = await asyncio.create_subprocess_exec(sys.executable, "-c", code, sid, env=dict(os.environ),
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        out, err = await p.communicate()
        return p.returncode, out.decode().strip(), err.decode()[-300:]
    rev1 = (await board(A))[1]
    res = await asyncio.gather(*(accept_in_subprocess() for _ in range(8)))
    revs = sorted(int(o) for rc, o, _ in res if rc == 0 and o.isdigit())
    final = (await board(B))[1]
    check("8 concurrent cross-process CAS writers serialise (no lost update)",
          revs == list(range(rev1 + 1, rev1 + 9)) and final == rev1 + 8, revs=revs, final=final, rev1=rev1,
          errors=[e for rc, _, e in res if rc != 0])

    # 7. Retired host: reconnect via B as host-2; host-1 facts sent to A are refused.
    await ws1.close()
    await asyncio.sleep(1.0)
    ws2 = await connect(B, "host-2")
    b3 = await accept()
    old = [await notify(A, "started", b3, 20, native="turn-3"),
           await notify(A, "terminal", b3, 21, native="turn-3", outcome="normal", normalSource="codex.turn.completed"),
           await notify(A, "drained", b3, 22, native="turn-3")]
    check("retired host-1 cannot complete work after reconnect on B", (await board(A))[0] != "done", ingest=old)
    for name, seq, extra in [("started", 30, {}), ("terminal", 31, {"outcome": "normal", "normalSource": "codex.turn.completed"}),
                             ("drained", 32, {})]:
        await notify(A if seq % 2 else B, name, b3, seq, native="turn-3", host="host-2", **extra)
    check("current host-2 completes via both instances", (await board(B))[0] == "done")
    await ws2.close()
    await dash.close()
    await hc.aclose()


async def _drain(ws):
    try:
        async for _ in ws:
            pass
    except websockets.ConnectionClosed:
        pass


if __name__ == "__main__":
    logdir = sys.argv[1] if len(sys.argv) > 1 else "."
    os.makedirs(logdir, exist_ok=True)
    try:
        asyncio.run(main(server_env(), logdir))
    except Exception as exc:  # recorded, never hidden
        check("harness completed", False, error=f"{type(exc).__name__}: {exc}")
    ok = bool(checks) and all(c["ok"] for c in checks)
    json.dump({"run": RUN, "db": DB, "redisPrefix": PREFIX, "ok": ok, "checks": checks},
              open(f"{logdir}/receipt.json", "w"), indent=1, default=str)
    sys.exit(0 if ok else 1)
