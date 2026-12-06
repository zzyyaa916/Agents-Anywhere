"""Review-only SQL partial-upgrade recovery and existing legacy recognition.
Uses an already seeded disposable prototype DB, never production.
"""
import asyncio,json,os
from pathlib import Path
import asyncpg
from agent_server.infra.db.migrations import classify_database,require_current_database
from agent_server.infra.repositories.facade import Store

async def main():
 url=os.environ['AGENT_SERVER_TEST_DB_URL'];os.environ['AGENT_SERVER_DB_URL']=url;conn=await asyncpg.connect(url.replace('postgresql+asyncpg','postgresql'));store=Store()
 def report(**data):print(json.dumps(data,ensure_ascii=False),flush=True)
 try:
  ddl=Path('docs/design/ui-2026-12/test-logs/codex-unified-r6-r1-migration-draft-v2.sql').read_text()
  original=await conn.fetch('SELECT id,status FROM sessions ORDER BY id');assert len(original)>=2
  messages=await conn.fetchval('SELECT count(*) FROM timeline_items')
  await conn.execute('ALTER TABLE sessions DROP CONSTRAINT ck_sessions_execution_lifecycle_size; ALTER TABLE sessions DROP CONSTRAINT ck_sessions_execution_lifecycle_object')
  await conn.execute('UPDATE sessions SET execution_lifecycle_json=$1 WHERE id=$2','{bad',original[0]['id'])
  await conn.execute('UPDATE sessions SET execution_lifecycle_json=$1 WHERE id=$2',json.dumps({'oversize':'x'*9000}),original[1]['id'])
  await conn.execute(ddl.split('COMMIT;\nBEGIN;',1)[0]+'COMMIT;')
  assert await conn.fetchval("SELECT count(*) FROM pg_constraint WHERE conrelid='sessions'::regclass AND conname LIKE 'ck_sessions_execution_lifecycle_%' AND NOT convalidated")==2
  report(test='stop-after-committed-phase-one',constraintsNotValidated=2,invalidAndOversizeFactsCleared=True)
  await conn.execute(ddl)
  assert await conn.fetchval("SELECT count(*) FROM pg_constraint WHERE conrelid='sessions'::regclass AND conname LIKE 'ck_sessions_execution_lifecycle_%' AND convalidated")==2
  assert await conn.fetchval('SELECT count(*) FROM sessions WHERE execution_lifecycle_json IS NOT NULL')==0
  assert await conn.fetch('SELECT id,status FROM sessions ORDER BY id')==original
  assert await conn.fetchval('SELECT count(*) FROM timeline_items')==messages
  report(test='partial-phase-restart',allConstraintsValidated=True,businessRowsUnchanged=True)
  await conn.execute('DELETE FROM alembic_version')
  legacy=await classify_database(url)
  assert legacy.kind=='v2' and legacy.revision=='v2_72'
  report(test='existing-v272-unversioned-recognition',kind=legacy.kind,revision=legacy.revision,note='Existing recognizer unchanged. Future v273 recognizer must additionally verify full new column/constraints before reset-and-upgrade; not implemented.')
  await conn.execute("INSERT INTO alembic_version(version_num)VALUES('v2_999')")
  try:await require_current_database(store._engine)
  except Exception as e:report(test='unknown-database-revision-rejected',error=type(e).__name__,ok=True)
  else:raise AssertionError('unknown revision accepted')
  await conn.execute("UPDATE alembic_version SET version_num='v2_72'")
 finally:await store._engine.dispose();await conn.close()
asyncio.run(main())
