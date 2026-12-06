"""Actual archived v2_72 Server startup/writes on a disposable DB with extra R1 column.
No production migration file is created. Unknown-version purge is strictly guarded.
"""
import asyncio
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile

import asyncpg

BASELINE='c4acdbcc35816b6a9304724a6f6a6a006910e85e'
PRIVATE=Path(__file__).resolve().parents[5]/'.ui-unified-r6-tools'
ARCHIVE=PRIVATE/'r1-v272-baseline'
DSN=os.environ['AGENT_SERVER_TEST_DB_URL'].replace('postgresql+asyncpg','postgresql')

def report(**record):print(json.dumps(record,ensure_ascii=False),flush=True)

async def old_writes():
    from agent_server.infra.db.migrations import require_current_database
    from agent_server.infra.repositories.facade import Store
    from agent_server.core.models import TimelineItemIn
    import agent_server.infra.db.migrations as migration_module
    assert Path(migration_module.__file__).is_relative_to(ARCHIVE)
    conn=await asyncpg.connect(DSN);store=Store()
    try:
        await require_current_database(store._engine)
        row=await conn.fetchrow('SELECT s.id,s.connector_id,s.project_id,c.user_id,p.workspace_path FROM sessions s JOIN connectors c ON c.id=s.connector_id JOIN projects p ON p.id=s.project_id ORDER BY s.id LIMIT 1')
        await store.set_session_status(row['id'],'running')
        assert await conn.fetchval('SELECT execution_lifecycle_json IS NOT NULL FROM sessions WHERE id=$1',row['id'])
        added=await store.create_session(connector_id=row['connector_id'],project_id=row['project_id'],user_id=row['user_id'],runtime='codex',external_session_id='actual-old-code-rollback-fixture',title='Old-code rollback fixture',cwd=row['workspace_path'])
        assert await conn.fetchval('SELECT execution_lifecycle_json IS NULL FROM sessions WHERE id=$1',added.id)
        await store.upsert_timeline_item(session_id=added.id,item=TimelineItemIn(id='rollback-new-business-message',sessionId=added.id,type='message',role='user',status='done',content={'text':'isolated rollback business data'},source={'runtime':'platform'},orderSeq=0,contentHash='rollback-fixture'),append=True)
        report(test='actual-archived-v272-repository-writes',sourceCommit=BASELINE,newSessionLifecycleNull=True,oldCodeLeavesStaleFacts=True,businessMessageWritten=True)
    finally:await store._engine.dispose();await conn.close()

async def main():
    if not ARCHIVE.exists():
        ARCHIVE.mkdir()
        data=subprocess.check_output(['git','archive',BASELINE,'server'])
        with tarfile.open(fileobj=io.BytesIO(data))as archive:archive.extractall(ARCHIVE,filter='data')
    conn=await asyncpg.connect(DSN)
    try:
        await conn.execute('UPDATE sessions SET execution_lifecycle_json=$1',json.dumps({'version':1,'serverRevision':5,'work':{'workId':'before-rollback'},'terminal':{'outcome':'normal'}}))
        await conn.execute("UPDATE alembic_version SET version_num='v2_73'")
        from alembic import command
        from agent_server.infra.db.migrations import _alembic_config,postgres_migration_lock
        url=os.environ['AGENT_SERVER_TEST_DB_URL']
        # Old migration sources do not contain v2_73. Plain stamp cannot resolve it.
        try:await asyncio.to_thread(command.stamp,_alembic_config(url),'v2_72')
        except Exception as error:report(test='old-migrator-plain-stamp-unknown-v273',rejected=True,error=type(error).__name__)
        else:raise AssertionError('old source unexpectedly knows v2_73')
        assert await conn.fetchval('SELECT version_num FROM alembic_version')=='v2_73'
        # Only an operator-confirmed exact v2_73 shape is eligible for this purge fallback.
        assert await conn.fetchval("SELECT count(*) FROM pg_constraint WHERE conrelid='sessions'::regclass AND convalidated AND conname IN ('ck_sessions_execution_lifecycle_size','ck_sessions_execution_lifecycle_object')")==2
        with postgres_migration_lock(url,timeout_seconds=5):
            assert await conn.fetchval('SELECT version_num FROM alembic_version')=='v2_73'
            await asyncio.to_thread(command.stamp,_alembic_config(url),'v2_72',purge=True)
        assert await conn.fetchval('SELECT version_num FROM alembic_version')=='v2_72'
        report(test='actual-guarded-alembic-purge-stamp-v272',retainedColumn=True,retainedConstraints=True)
        env={**os.environ,'PYTHONPATH':str(ARCHIVE/'server')+':'+str(Path.cwd()/'connector'),'AGENT_SERVER_DB_URL':url,'AGENT_SERVER_DB_NULL_POOL':'1','AGENT_SERVER_EVENT_WORKERS':'0','AGENT_SERVER_ACCOUNT_USAGE_POLLING':'0','AGENT_SERVER_FILES_DIR':str(PRIVATE/'old-server-files')}
        result=await asyncio.create_subprocess_exec(sys.executable,str(Path(__file__).resolve()),'--old-worker',env=env,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.STDOUT)
        output,_=await result.communicate();print(output.decode(),end='');assert result.returncode==0
        rows_before=await conn.fetchval("SELECT count(*) FROM timeline_items WHERE id='rollback-new-business-message'");assert rows_before>0
        status_before=await conn.fetch('SELECT id,status FROM sessions ORDER BY id')
        await conn.execute(Path('docs/design/ui-2026-12/test-logs/codex-unified-r6-r1-migration-draft-v2.sql').read_text())
        assert await conn.fetchval('SELECT count(*) FROM sessions WHERE execution_lifecycle_json IS NOT NULL')==0
        assert await conn.fetchval("SELECT count(*) FROM timeline_items WHERE id='rollback-new-business-message'")==rows_before
        assert await conn.fetch('SELECT id,status FROM sessions ORDER BY id')==status_before
        report(test='re-upgrade-DDL-clears-facts-preserves-old-code-business-writes',preservedMessages=rows_before,preservedSessionStatuses=True,note='review SQL applied; no production v2_73 revision file or product code exists')
    finally:await conn.close()

if len(sys.argv)>1 and sys.argv[1]=='--old-worker':
    sys.path.insert(0,str(ARCHIVE/'server'))
    from fastapi.testclient import TestClient
    from agent_server.app import create_app
    with TestClient(create_app())as client:
        assert client.get('/api/v2/health').status_code==200
        report(test='actual-archived-v272-app-start-and-health',sourceCommit=BASELINE,healthStatus=200)
        asyncio.run(old_writes())
else:asyncio.run(main())
