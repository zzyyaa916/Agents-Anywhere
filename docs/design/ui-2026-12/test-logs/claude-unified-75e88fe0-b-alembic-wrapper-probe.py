"""Task B: throwaway v2_73 Alembic wrapper (two phases via autocommit_block) on disposable PG 16.16.
Run with PYTHONPATH=<throwaway server copy>. Not product code."""
import asyncio,json,os,subprocess,asyncpg
from agent_server.infra.db.migrations import upgrade_database, _alembic_config, require_current_database
from alembic import command
B='postgresql://s1_test@127.0.0.1:56457/'
def P(**k): print(json.dumps(k,ensure_ascii=False),flush=True)
async def state(db):
  c=await asyncpg.connect(B+db)
  try:
    rev=await c.fetchval("select version_num from alembic_version")
    col=await c.fetchval("select count(*) from information_schema.columns where table_name='sessions' and column_name='execution_lifecycle_json'")
    cons=await c.fetch("select conname,convalidated from pg_constraint where conrelid='sessions'::regclass and conname like 'ck_sessions_execution%' order by 1")
    nonnull=await c.fetchval("select count(*) from sessions where execution_lifecycle_json is not null") if col else None
    return {'revision':rev,'column':bool(col),'constraints':{r['conname']:r['convalidated'] for r in cons},'nonNullFacts':nonnull}
  finally: await c.close()
def up(db,**env):
  os.environ.update(env)
  try: upgrade_database(db_url='postgresql+asyncpg://s1_test@127.0.0.1:56457/'+db); return 'ok'
  except Exception as e: return f'{type(e).__name__}: {str(e)[:120]}'
  finally:
    for k in env: os.environ.pop(k,None)
F='aa_s1_alembic_fresh_test'; U='aa_s1_alembic_up_test'
P(step='fresh empty -> head',result=up(F),state=asyncio.run(state(F)))
P(step='empty -> head with injected failure before VALIDATE',result=up(U,CLAUDE_FAIL_BEFORE_VALIDATE='1'),state=asyncio.run(state(U)))
P(step='rerun upgrade after partial failure',result=up(U),state=asyncio.run(state(U)))
cfg=_alembic_config('postgresql+asyncpg://s1_test@127.0.0.1:56457/'+U)
async def seed():
  c=await asyncpg.connect(B+U)
  try:
    await c.execute("insert into users(id,password_hash,role,disabled,created_at,updated_at) values('u1','x','member',0,'t','t') on conflict do nothing") if False else None
  finally: await c.close()
command.stamp(cfg,'v2_72'); P(step='stamp-back to v2_72 (migrator that knows v2_73), column kept',state=asyncio.run(state(U)))
r=subprocess.run(['/var/lib/ai-agents/claude/tmp/rv5/sv/bin/python','-c',
  "import asyncio;from sqlalchemy.ext.asyncio import create_async_engine;from agent_server.infra.db.migrations import require_current_database as r;"
  "e=create_async_engine('postgresql+asyncpg://s1_test@127.0.0.1:56457/"+U+"');asyncio.run(r(e));print('real v2_72 code start check ok')"],
  env={**os.environ,'PYTHONPATH':'/var/lib/ai-agents/claude/rv/s1/server'},capture_output=True,text=True)
P(step='real repo (v2_72) require_current_database on stamped-back DB',stdout=r.stdout.strip(),stderr=r.stderr.strip()[-200:])
P(step='re-upgrade after stamp-back',result=up(U),state=asyncio.run(state(U)))
command.downgrade(cfg,'v2_72'); P(step='alembic downgrade v2_72',state=asyncio.run(state(U)))
P(step='upgrade again after downgrade',result=up(U),state=asyncio.run(state(U)))
