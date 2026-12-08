"""Database upgrade -> rollback -> re-upgrade on a dedicated PostgreSQL DB.

base (v2_72, the last pre-PR1 schema) -> head -> seed PR1 data -> v2_72 -> head.
Checks: single head, schema fingerprint identical after re-upgrade, pre-existing
rows survive rollback, PR1 columns/tables removed on rollback and recreated.
Env TA03_PG. Prints receipt JSON to argv[1]/receipt.json; exit 0 only if all pass.
"""
from __future__ import annotations

import asyncio, json, os, secrets, sys
import asyncpg
from alembic import command
from alembic.script import ScriptDirectory

PG = os.environ["TA03_PG"]
DB = f"aa_mig_{secrets.token_hex(4)}_test"
URL = f"{PG.replace('postgresql://', 'postgresql+asyncpg://')}/{DB}"
checks = []


def check(name, ok, **d):
    checks.append({"check": name, "ok": bool(ok), **d})
    print(("PASS " if ok else "FAIL ") + name, json.dumps(d, default=str), flush=True)


async def q(sql, *a):
    c = await asyncpg.connect(f"{PG}/{DB}")
    try:
        return await c.fetch(sql, *a)
    finally:
        await c.close()


async def fingerprint():
    cols = await q("SELECT table_name,column_name,data_type,is_nullable,column_default FROM information_schema.columns "
                   "WHERE table_schema='public' ORDER BY 1,2")
    cons = await q("SELECT conrelid::regclass::text,conname,pg_get_constraintdef(oid) FROM pg_constraint "
                   "WHERE connamespace='public'::regnamespace ORDER BY 1,2")
    idx = await q("SELECT tablename,indexname,indexdef FROM pg_indexes WHERE schemaname='public' ORDER BY 1,2")
    return [list(map(str, r)) for r in cols + cons + idx]


async def version():
    return (await q("SELECT version_num FROM alembic_version"))[0][0]


def main():
    os.environ["AGENT_SERVER_DB_URL"] = URL
    from agent_server.infra.db.migrations import _alembic_config, upgrade_database
    cfg = _alembic_config(URL)
    heads = ScriptDirectory.from_config(cfg).get_heads()
    check("single migration head", heads == ["v2_74"], heads=heads)
    upgrade_database(db_url=URL, revision="v2_72")
    command.upgrade(cfg, "head")
    check("upgrade to head", asyncio.run(version()) == "v2_74")
    fp1 = asyncio.run(fingerprint())

    async def seed():
        from agent_server.infra.repositories.facade import Store
        s = Store()
        await s.create_user(user_id="u_mig", password="mig-password")
        connector, _, _ = await s.create_connector(name="mig", user_id="u_mig")
        project = await s.create_project(user_id="u_mig", connector_id=connector.id, name="mig",
                                         workspace_path="/work/mig", manually_created=True)
        sess = await s.create_session(connector_id=connector.id, project_id=project.id, runtime="codex",
                                      external_session_id="mig", title="mig", cwd=None)
        return sess.id
    sid = asyncio.run(seed())
    counts = lambda: asyncio.run(q("SELECT (SELECT count(*) FROM users),(SELECT count(*) FROM sessions)"))[0]
    n_users = tuple(counts())
    command.downgrade(cfg, "v2_72")
    check("rollback to v2_72", asyncio.run(version()) == "v2_72")
    gone = asyncio.run(q("SELECT to_regclass('session_file_grants') IS NULL AND NOT EXISTS (SELECT 1 FROM "
                         "information_schema.columns WHERE table_name='sessions' AND column_name='execution_lifecycle_json')"))[0][0]
    check("PR1 schema removed on rollback", gone)
    check("existing rows survive rollback", tuple(counts()) == n_users, rows=n_users, session=sid)
    command.upgrade(cfg, "head")
    fp2 = asyncio.run(fingerprint())
    check("re-upgrade to head", asyncio.run(version()) == "v2_74")
    diff = [x for x in fp1 if x not in fp2] + [x for x in fp2 if x not in fp1]
    check("schema identical after re-upgrade", not diff, objects=len(fp1), diff=diff[:10])
    check("rows survive re-upgrade", tuple(counts()) == n_users)


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    os.makedirs(out, exist_ok=True)
    async def admin(sql):
        c = await asyncpg.connect(f"{PG}/postgres"); await c.execute(sql); await c.close()
    asyncio.run(admin(f'CREATE DATABASE "{DB}"'))
    try:
        main()
    except Exception as exc:
        check("harness completed", False, error=f"{type(exc).__name__}: {exc}")
    finally:
        asyncio.run(admin(f'DROP DATABASE IF EXISTS "{DB}" WITH (FORCE)'))
    ok = bool(checks) and all(c["ok"] for c in checks)
    json.dump({"db": DB, "ok": ok, "checks": checks}, open(f"{out}/receipt.json", "w"), indent=1, default=str)
    sys.exit(0 if ok else 1)
