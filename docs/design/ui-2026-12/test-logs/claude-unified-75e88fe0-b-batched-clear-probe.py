"""Task B: throwaway two-phase wrapper re-upgrade on 1,000,001 rows with facts on every row (stamped-back state),
concurrent single-row writer measures blocking; plus real repo v2_72 start check from a neutral cwd."""
import asyncio,json,os,subprocess,time,asyncpg
D='aa_s1_arch_test'; DSN='postgresql://s1_test@127.0.0.1:56457/'+D
def P(**k): print(json.dumps(k,ensure_ascii=False),flush=True)
async def main():
  a=await asyncpg.connect(DSN)
  await a.execute("""update sessions set execution_lifecycle_json='{"version":1,"serverRevision":3,"work":{"workId":"wwwwwwwwwwwwwwwwwwwwww"}}'""")
  await a.execute("vacuum analyze sessions")
  P(before={'revision':await a.fetchval('select version_num from alembic_version'),'facts':await a.fetchval('select count(*) from sessions where execution_lifecycle_json is not null')})
  r=subprocess.run(['/var/lib/ai-agents/claude/tmp/rv5/sv/bin/python','-I','-c',"import sys;sys.path.insert(0,'/var/lib/ai-agents/claude/rv/s1/server');import asyncio;from sqlalchemy.ext.asyncio import create_async_engine;import agent_server.infra.db.migrations as m;asyncio.run(m.require_current_database(create_async_engine('postgresql+asyncpg://s1_test@127.0.0.1:56457/"+D+"')));print('real repo',m.__file__,'CURRENT',m.CURRENT_SCHEMA_REVISION,'start check ok')"],cwd='/',capture_output=True,text=True)
  P(step='real repo v2_72 start check on DB with column+constraints',stdout=r.stdout.strip(),stderr=r.stderr.strip()[-160:])
  w0=await a.fetchval('select pg_current_wal_lsn()'); stop=asyncio.Event(); lat=[]
  async def prober():
    c=await asyncpg.connect(DSN)
    while not stop.is_set():
      t=time.monotonic(); await c.execute("update sessions set title=title where id='sess_arch_7'"); lat.append(time.monotonic()-t); await asyncio.sleep(.02)
    await c.close()
  task=asyncio.create_task(prober()); t=time.monotonic()
  p=await asyncio.create_subprocess_exec('/var/lib/ai-agents/claude/tmp/rv5/sv/bin/python','-c',"from agent_server.infra.db.migrations import upgrade_database;upgrade_database(db_url='postgresql+asyncpg://s1_test@127.0.0.1:56457/"+D+"')",
     cwd='/var/tmp/s1-alembic/server',env={**os.environ,'PYTHONPATH':'/var/tmp/s1-alembic/server'},stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.PIPE)
  _,err=await p.communicate(); dur=time.monotonic()-t; stop.set(); await task
  wal=await a.fetchval('select pg_wal_lsn_diff(pg_current_wal_lsn(),$1)',w0)
  P(step='two-phase wrapper re-upgrade (batched clear 50k)',exit=p.returncode,seconds=round(dur,2),walBytes=int(wal),probeSamples=len(lat),probeMaxBlockedMs=round(max(lat)*1000,1),
    after={'revision':await a.fetchval('select version_num from alembic_version'),'facts':await a.fetchval('select count(*) from sessions where execution_lifecycle_json is not null'),
           'validated':[dict(r) for r in await a.fetch("select conname,convalidated from pg_constraint where conrelid='sessions'::regclass and conname like 'ck_sessions_execution%'")]},stderrTail=err.decode()[-200:] if p.returncode else '')
  await a.close()
asyncio.run(main())
