"""B-2/B-3 disposable PG checks: (1) pg_input_is_valid CHECK alone; (2) read-modify-write lost update vs version guard
under READ COMMITTED with two real connections; (3) v2_72 code (current 24b1458e = v2_72) runs on a DB that still has the
column+constraints (stamp-back rollback) — real repository writes on sessions."""
import asyncio,json,os,asyncpg
DSN='postgresql://r1_test@127.0.0.1:56455/aa_r1_arch_test'
def P(**k): print(json.dumps(k,ensure_ascii=False),flush=True)
async def main():
  a=await asyncpg.connect(DSN); b=await asyncpg.connect(DSN)
  # (1)
  await a.execute("alter table sessions drop constraint ck_execution_lifecycle_object")
  await a.execute("alter table sessions add constraint ck_lifecycle_valid_json check (execution_lifecycle_json is null or (pg_input_is_valid(execution_lifecycle_json,'jsonb') and jsonb_typeof(case when pg_input_is_valid(execution_lifecycle_json,'jsonb') then execution_lifecycle_json::jsonb end)='object'))")
  for v in ['{bad','[]','{"version":1}']:
    try: await a.execute("update sessions set execution_lifecycle_json=$1 where id='sess_arch_5'",v); P(t='pg_input_is_valid',value=v,result='accepted')
    except asyncpg.PostgresError as e: P(t='pg_input_is_valid',value=v,sqlstate=e.sqlstate,constraint=getattr(e,'constraint_name',None))
  await a.execute("alter table sessions drop constraint ck_lifecycle_valid_json")
  await a.execute("alter table sessions add constraint ck_execution_lifecycle_object check (execution_lifecycle_json is null or jsonb_typeof(execution_lifecycle_json::jsonb) = 'object')")
  # (2) lost update: two writers read rev, both write without guard
  sid='sess_arch_7'; await a.execute("update sessions set execution_lifecycle_json=$1 where id=$2",json.dumps({'version':1,'workId':'w1','attemptId':'a1','phase':'running','serverRevision':1}),sid)
  async def rmw(conn,mutate,guard,barrier):
    async with conn.transaction():
      cur=json.loads(await conn.fetchval("select execution_lifecycle_json from sessions where id=$1",sid))
      await barrier.wait()
      new={**cur,**mutate,'serverRevision':cur['serverRevision']+1}
      q="update sessions set execution_lifecycle_json=$1 where id=$2"+(" and (execution_lifecycle_json::jsonb->>'serverRevision')::bigint=$3" if guard else "")
      args=[json.dumps(new),sid]+([cur['serverRevision']] if guard else [])
      return (await conn.execute(q,*args))
  for guard in (False,True):
    await a.execute("update sessions set execution_lifecycle_json=$1 where id=$2",json.dumps({'version':1,'workId':'w1','attemptId':'a1','phase':'running','serverRevision':1}),sid)
    bar=asyncio.Barrier(2)
    # terminal writer (normal end for w1) races with new-work acceptance (w2)
    r=await asyncio.gather(rmw(a,{'phase':'terminal','terminalOutcome':'completed'},guard,bar),rmw(b,{'workId':'w2','attemptId':'a2','phase':'accepted'},guard,bar))
    final=json.loads(await a.fetchval("select execution_lifecycle_json from sessions where id=$1",sid))
    P(t='race terminal(w1) vs accept(w2)',guard=guard,statuses=r,final=final,
      silentLostWrite=r.count('UPDATE 1')==2, loserMustRetry=('UPDATE 0' in r))
  # (3) stamp-back rollback: revision still v2_72 here; column+constraints present. Real repositories.
  os.environ['AGENT_SERVER_DB_URL']='postgresql+asyncpg://r1_test@127.0.0.1:56455/aa_r1_arch_test'; os.environ['AGENT_SERVER_DB_NULL_POOL']='1'
  from agent_server.infra.repositories.facade import Store
  from agent_server.infra.db.migrations import require_current_database
  s=Store()
  try:
    await require_current_database(s._engine); P(t='v2_72 code start check on DB with extra column',ok=True)
    row=await a.fetchrow("select s.connector_id,s.project_id,p.workspace_path from sessions s join projects p on p.id=s.project_id where s.id='sess_c59Ud_XqUUPA_A'")
    x=await s.create_session(connector_id=row['connector_id'],project_id=row['project_id'],user_id='usr_arch',runtime='codex',external_session_id='arch-rollback',title='rb',cwd=row['workspace_path'])
    await s.set_session_status(x.id,'running'); await s.rename_session(x.id,'renamed') if hasattr(s,'rename_session') else None
    await s.set_session_status('sess_arch_7','idle')
    v=await a.fetchval("select execution_lifecycle_json from sessions where id='sess_arch_7'")
    P(t='v2_72 repository writes with column present',created=x.id,newRowLifecycle=await a.fetchval("select execution_lifecycle_json from sessions where id=$1",x.id),
      oldCodeLeftStaleRegister=v is not None, note='old code cannot invalidate register while rolled back -> re-upgrade must reset it')
  finally: await s._engine.dispose()
  await a.close(); await b.close()
asyncio.run(main())
