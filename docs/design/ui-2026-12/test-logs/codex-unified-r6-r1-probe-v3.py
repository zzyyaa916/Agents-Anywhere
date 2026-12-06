"""Disposable PG prototype only: no product schema/protocol modifications."""
import asyncio, json, os, pathlib, sys
import asyncpg
sys.path.insert(0,str(pathlib.Path.cwd()/'server/tests'))
from conftest import make_test_client
from test_connector_deletion import create_device, create_project, add_session
from agent_server.infra.db.migrations import require_current_database, upgrade_database
from agent_server.infra.repositories.facade import Store

def report(**fields):print(json.dumps(fields,ensure_ascii=False),flush=True)
upgrade_database()
with make_test_client() as client:
    r=client.post('/auth/register',json={'email':'r1-prototype-v3@example.invalid','displayName':'R1 prototype','password':'isolated-prototype-password','setupToken':client.app.state.setup_token.peek()});assert r.status_code==200,r.text
    headers={'Authorization':'Bearer '+r.json()['accessToken']}
    device=create_device(client,headers);project=create_project(client,headers,device,'r1-prototype')
    sid=add_session(client,device,project,'prototype-existing')
    dsn=os.environ['AGENT_SERVER_TEST_DB_URL'].replace('postgresql+asyncpg','postgresql')
    async def probe():
        a=await asyncpg.connect(dsn);b=await asyncpg.connect(dsn)
        ddl=pathlib.Path('docs/design/ui-2026-12/test-logs/codex-unified-r6-r1-migration-draft-v2.sql').read_text()
        try:
            report(test='database',version=await a.fetchval('SELECT version()'),revision=await a.fetchval('SELECT version_num FROM alembic_version'))
            await a.execute(ddl)
            for raw in ['{bad','[]','{"v":"'+'x'*8200+'"}']:
                try:await a.execute('UPDATE sessions SET execution_lifecycle_json=$1 WHERE id=$2',raw,sid)
                except asyncpg.CheckViolationError as e:report(test='invalid-or-oversize',bytes=len(raw.encode()),sqlstate=e.sqlstate,ok=True)
                else:raise AssertionError('invalid data accepted')
            initial=json.dumps({'version':1,'serverRevision':1,'work':{'workId':'first'}})
            await a.execute('UPDATE sessions SET execution_lifecycle_json=$1 WHERE id=$2',initial,sid)
            barrier=asyncio.Barrier(2)
            async def writer(conn,work):
                current=await conn.fetchval('SELECT execution_lifecycle_json FROM sessions WHERE id=$1',sid)
                await barrier.wait()
                return await conn.execute("UPDATE sessions SET execution_lifecycle_json=$1 WHERE id=$2 AND execution_lifecycle_json=$3 AND (execution_lifecycle_json::jsonb->>'serverRevision')::bigint=$4",json.dumps({'version':1,'serverRevision':2,'work':{'workId':work}}),sid,current,1)
            result=await asyncio.gather(writer(a,'new-work'),writer(b,'old-terminal'))
            assert sorted(result)==['UPDATE 0','UPDATE 1'];report(test='real-two-connection-CAS',results=result,ok=True)
            await a.execute("UPDATE alembic_version SET version_num='v2_73'")
            try:await require_current_database(client.app.state.store._engine)
            except Exception as e:report(test='v272-rejects-v273-revision',error=type(e).__name__,ok=True)
            else:raise AssertionError('strict revision check bypassed')
            await a.execute("UPDATE alembic_version SET version_num='v2_72'")
            await require_current_database(client.app.state.store._engine)
            await client.app.state.store.set_session_status(sid,'running')
            assert await a.fetchval('SELECT execution_lifecycle_json IS NOT NULL FROM sessions WHERE id=$1',sid)
            report(test='v272-start-and-real-repository-update-with-retained-column',ok=True)
            await a.execute(ddl)
            assert await a.fetchval('SELECT execution_lifecycle_json IS NULL FROM sessions WHERE id=$1',sid)
            assert await a.fetchval('SELECT status FROM sessions WHERE id=$1',sid)=='running'
            report(test='re-upgrade-clears-stale-facts-preserves-business-status',ok=True)
            report(test='constraints-validated',rows=[dict(r)for r in await a.fetch("SELECT conname,convalidated FROM pg_constraint WHERE conrelid='sessions'::regclass AND conname LIKE 'ck_sessions_execution_lifecycle_%'")])
            # Missing constraint after a partial installation must be repaired and validated.
            await a.execute('ALTER TABLE sessions DROP CONSTRAINT ck_sessions_execution_lifecycle_object')
            await a.execute(ddl)
            assert await a.fetchval("SELECT bool_and(convalidated) FROM pg_constraint WHERE conrelid='sessions'::regclass AND conname LIKE 'ck_sessions_execution_lifecycle_%'")
            report(test='partial-missing-constraint-recovery',ok=True)
            # Same name but permissive expression is not an authorized schema.
            definition=await a.fetchval("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conrelid='sessions'::regclass AND conname='ck_sessions_execution_lifecycle_object'")
            await a.execute('ALTER TABLE sessions DROP CONSTRAINT ck_sessions_execution_lifecycle_object')
            await a.execute('ALTER TABLE sessions ADD CONSTRAINT ck_sessions_execution_lifecycle_object CHECK (true)')
            try:await a.execute(ddl)
            except asyncpg.RaiseError:
                await a.execute('ROLLBACK');report(test='same-name-wrong-constraint-rejected',ok=True)
            else:raise AssertionError('wrong constraint accepted')
            await a.execute('ALTER TABLE sessions DROP CONSTRAINT ck_sessions_execution_lifecycle_object')
            await a.execute('ALTER TABLE sessions ADD CONSTRAINT ck_sessions_execution_lifecycle_object '+definition)
            # The actual configured 3s DDL lock timeout, not a mocked clock.
            await a.execute('BEGIN')
            await a.fetch('SELECT id FROM sessions LIMIT 1')
            try:await b.execute(ddl)
            except asyncpg.LockNotAvailableError as e:
                await b.execute('ROLLBACK');report(test='actual-lock-timeout',sqlstate=e.sqlstate,ok=True)
            else:raise AssertionError('DDL ignored conflicting table lock')
            finally:await a.execute('ROLLBACK')
            await a.execute(ddl)
            report(test='recovery-after-lock-timeout',ok=True)

        finally:await a.close();await b.close()
    asyncio.run(probe())
    second=add_session(client,device,project,'prototype-new-during-rollback')
    report(test='v272-real-repository-create-session',ok=bool(second))
