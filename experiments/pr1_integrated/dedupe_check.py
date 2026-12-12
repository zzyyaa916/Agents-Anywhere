"""C1/C2 real-chain check of client-message idempotency on the isolated ARM test Server.

Real Server API + real Connector + real Codex binary (isolated, empty CODEX_HOME, no model
login: turns are dispatched and recorded, the model call itself fails). Evidence per step:
HTTP result, user-message items in the Server timeline (by marker text), Connector dispatch
log lines, and the DB receipt rows. Usage (inside aa-task-run, from server/):
  python dedupe_check.py OUT_DIR
Env: ACCOUNT_FILE (test account JSON), SERVER_URL, PG_URL (read-only receipt queries),
     CONNECTOR_PY, WIN_SERVER_SH (restart script), WORK (scratch dir on disk).
"""
from __future__ import annotations

import asyncio, json, os, subprocess, sys, time, uuid
from pathlib import Path

import asyncpg, httpx

OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
URL = os.environ["SERVER_URL"].rstrip("/") + "/api/v2"
WORK = Path(os.environ["WORK"]); WORK.mkdir(parents=True, exist_ok=True)
REPO = Path(__file__).resolve().parents[2]
results, log = [], open(OUT / "steps.jsonl", "w")


def record(name, ok, **detail):
    row = {"step": name, "ok": bool(ok), **detail}
    results.append(row); log.write(json.dumps(row, ensure_ascii=False, default=str) + "\n"); log.flush()
    print(("PASS " if ok else "FAIL ") + name, json.dumps(detail, ensure_ascii=False, default=str)[:400], flush=True)


acct = json.loads(Path(os.environ["ACCOUNT_FILE"]).read_text())
http = httpx.Client(timeout=60)
tok = http.post(URL + "/auth/login", json={"email": acct["email"], "password": acct["password"]}).json()["accessToken"]
http.headers["Authorization"] = "Bearer " + tok


def api(method, path, **kw):
    r = http.request(method, URL + path, **kw)
    try:
        body = r.json()
    except ValueError:
        body = r.text
    return r.status_code, body


connector_proc = None


def start_connector(cfg, codex_home, logname):
    global connector_proc
    env = dict(os.environ, CODEX_HOME=str(codex_home), TZ="Asia/Shanghai")
    env.pop("AA_CONNECTOR_PROFILE", None)
    connector_proc = subprocess.Popen([os.environ["CONNECTOR_PY"], "-m", "connector.cli", "start", "--config", str(cfg)],
                                      cwd=REPO / "connector", env=env, stdout=open(OUT / logname, "ab"), stderr=subprocess.STDOUT)


def stop_connector():
    if connector_proc and connector_proc.poll() is None:
        connector_proc.terminate()
        try:
            connector_proc.wait(20)
        except subprocess.TimeoutExpired:
            connector_proc.kill()


def wait(pred, limit=120, step=2):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        v = pred()
        if v:
            return v
        time.sleep(step)
    return None


def user_items(sid, marker):
    _, body = api("GET", f"/sessions/{sid}/timeline", params={"limit": 500})
    items = body.get("items", []) if isinstance(body, dict) else []
    return sum(1 for i in items if i.get("type") == "message" and i.get("role") == "user"
               and marker in json.dumps(i.get("content"), ensure_ascii=False))


def dispatch_lines(marker_id):
    text = "".join((OUT / f).read_text(errors="replace") for f in os.listdir(OUT) if f.startswith("connector"))
    return text.count(marker_id)


async def receipts(sid):
    c = await asyncpg.connect(os.environ["PG_URL"])
    try:
        await c.execute("SET default_transaction_read_only = on")
        rows = await c.fetch("select source_event_id from session_runtime_event_receipts where session_id=$1 and source_event_id like 'client:%'", sid)
        return sorted(r[0] for r in rows)
    finally:
        await c.close()


def send(sid, cmid, content):
    return api("POST", f"/sessions/{sid}/runtime/messages", json={"content": content, "clientMessageId": cmid})


def idle(sid):
    s = api("GET", f"/sessions/{sid}/meta")[1].get("session", {})
    return s.get("status") in {"idle", "error"} and s


try:
    # ---- environment: device, connector, runtime, project, session ----
    code, created = api("POST", "/connectors", json={"name": "arm-dedupe-" + time.strftime("%H%M%S")})
    dev, token = created["connector"]["id"], created["connectorToken"]
    cfg = WORK / "connector.json"; codex_home = WORK / "codex"; codex_home.mkdir(exist_ok=True)
    subprocess.run([os.environ["CONNECTOR_PY"], "-m", "connector.cli", "configure", "--config", str(cfg),
                    "--server-url", os.environ["SERVER_URL"], "--connector-id", dev, "--connector-token", token],
                   cwd=REPO / "connector", check=True, capture_output=True)
    start_connector(cfg, codex_home, "connector-1.log")
    record("connector online", wait(lambda: api("GET", f"/connectors/{dev}")[1]["connector"]["status"] == "online"), device=dev)
    wait(lambda: any(t.get("runtimeType") == "codex" for t in (api("GET", f"/connectors/{dev}/runtime-types")[1] or {}).get("types", [])), 60)
    code, rt = api("POST", f"/connectors/{dev}/runtimes", json={"runtimeType": "codex", "name": "codex", "config": {}, "active": True})
    rid = rt.get("id") or rt.get("runtimeId")
    record("codex runtime created", code == 201, status=code, runtime=rid)
    record("runtime running", wait(lambda: (api("GET", f"/connectors/{dev}/runtimes/{rid}")[1] or {}).get("status") == "running", 120))
    code, cat = api("GET", f"/connectors/{dev}/runtimes/{rid}/catalogs/model")
    (OUT / "model-catalog.json").write_text(json.dumps(cat, ensure_ascii=False, indent=1))
    def pick(c):
        for mdl in (c.get("models") or c.get("items") or []):
            for e in mdl.get("reasoningItems") or mdl.get("reasoning") or []:
                if e.get("enabled", True) and e.get("selectionId"):
                    return e["selectionId"]
            if mdl.get("enabled", True) and mdl.get("selectionId") and not (mdl.get("reasoningItems") or []):
                return mdl["selectionId"]
    SEL = {"model": pick((cat or {}).get("catalog") or {})}
    record("model catalog", bool(SEL["model"]), status=code, selection=SEL)
    ws = WORK / "ws"; ws.mkdir(exist_ok=True)
    code, proj = api("POST", "/projects", json={"name": "arm-dedupe-" + uuid.uuid4().hex[:6], "connectorId": dev, "workspacePath": str(ws)})
    pid = (proj.get("project") or proj).get("id")
    record("project created", bool(pid), status=code, body=proj)
    code, made = api("POST", "/sessions/create-and-start", json={"connectorId": dev, "projectId": pid, "runtimeId": rid, "selections": SEL,
                     "content": "seed-" + uuid.uuid4().hex[:6], "clientMessageId": "seed-" + uuid.uuid4().hex})
    sid = (made.get("session") or {}).get("id")
    record("session created", bool(sid), status=code, session=sid, body=made)
    if not sid:
        raise SystemExit("session create failed")
    wait(lambda: idle(sid), 120)

    # ---- C1 ----
    A = "c1a-" + uuid.uuid4().hex; m = "MARK-" + A[-6:]
    r1, r2 = send(sid, A, m), send(sid, A, m)
    wait(lambda: idle(sid), 90)
    record("C1 same id+content twice: executed once", user_items(sid, m) == 1 and r2[1].get("result", {}).get("duplicate") is True,
           first=r1, second=r2, userItems=user_items(sid, m), receipts=asyncio.run(receipts(sid)).count("client:" + A))
    B = "c1b-" + uuid.uuid4().hex; mb = "MARK-" + B[-6:]
    async def burst():
        async with httpx.AsyncClient(timeout=60, headers=dict(http.headers)) as c:
            return await asyncio.gather(*(c.post(URL + f"/sessions/{sid}/runtime/messages", json={"content": mb, "clientMessageId": B}) for _ in range(8)))
    rs = asyncio.run(burst())
    wait(lambda: idle(sid), 90)
    dup = sum(1 for r in rs if r.status_code == 200 and r.json().get("result", {}).get("duplicate"))
    record("C1 8 concurrent same id: executed once", user_items(sid, mb) == 1, statuses=[r.status_code for r in rs], duplicates=dup, userItems=user_items(sid, mb))
    record("C1 same id different content: 409", send(sid, A, m + "-changed")[0] == 409)
    C = "c1c-" + uuid.uuid4().hex; mc = "MARK-" + C[-6:]
    send(sid, C, mc); wait(lambda: idle(sid), 90)
    record("C1 new id executes", user_items(sid, mc) == 1)
    code, made2 = api("POST", "/sessions/create-and-start", json={"connectorId": dev, "projectId": pid, "runtimeId": rid, "selections": SEL,
                      "content": "seed2", "clientMessageId": "seed2-" + uuid.uuid4().hex})
    sid2 = (made2.get("session") or {}).get("id"); wait(lambda: idle(sid2), 120)
    X = "c1x-" + uuid.uuid4().hex; mx = "MARK-" + X[-6:]
    send(sid, X, mx); wait(lambda: idle(sid), 90); send(sid2, X, mx); wait(lambda: idle(sid2), 90)
    record("C1 same id in two sessions: both execute", user_items(sid, mx) == 1 and user_items(sid2, mx) == 1)
    subprocess.run(["bash", os.environ["WIN_SERVER_SH"], "stop"], check=False, capture_output=True)
    subprocess.run(["bash", os.environ["WIN_SERVER_SH"], "start"], check=False, capture_output=True, timeout=200)
    wait(lambda: api("GET", f"/connectors/{dev}")[1]["connector"]["status"] == "online", 120)
    tok = http.post(URL + "/auth/login", json={"email": acct["email"], "password": acct["password"]}).json()["accessToken"]
    http.headers["Authorization"] = "Bearer " + tok
    r = send(sid, A, m); wait(lambda: idle(sid), 60)
    record("C1 after Server restart: still duplicate, not re-executed", user_items(sid, m) == 1 and r[1].get("result", {}).get("duplicate") is True, resp=r)
    stop_connector(); start_connector(cfg, codex_home, "connector-2.log")
    wait(lambda: api("GET", f"/connectors/{dev}")[1]["connector"]["status"] == "online", 120); wait(lambda: idle(sid), 60)
    r = send(sid, A, m); time.sleep(5)
    record("C1 after Connector restart: still duplicate, not re-executed", user_items(sid, m) == 1, resp=r)

    # ---- C2: definite failure AFTER the receipt is claimed, then a retry ----
    L = "c2-" + uuid.uuid4().hex; ml = "MARK-" + L[-6:]
    api("PUT", f"/connectors/{dev}/runtimes/{rid}/active", json={"active": False})
    wait(lambda: (api("GET", f"/connectors/{dev}/runtimes/{rid}")[1] or {}).get("status") != "running", 60)
    first = send(sid, L, ml)
    rec_after_fail = asyncio.run(receipts(sid)).count("client:" + L)
    api("PUT", f"/connectors/{dev}/runtimes/{rid}/active", json={"active": True})
    wait(lambda: (api("GET", f"/connectors/{dev}/runtimes/{rid}")[1] or {}).get("status") == "running", 120); wait(lambda: idle(sid), 60)
    retry = send(sid, L, ml); time.sleep(10)
    lost = first[0] >= 400 and retry[0] == 200 and retry[1].get("result", {}).get("duplicate") is True and user_items(sid, ml) == 0
    record("C2 failed-before-dispatch message can be retried (no silent loss)", not lost,
           firstAttempt=first, receiptAfterFailure=rec_after_fail, retry=retry, userItemsForMessage=user_items(sid, ml))
finally:
    stop_connector()
    json.dump(results, open(OUT / "results.json", "w"), indent=1, ensure_ascii=False, default=str)
    sys.exit(0 if results and all(r["ok"] for r in results) else 1)
