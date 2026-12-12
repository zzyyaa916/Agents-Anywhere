import asyncio,json,datetime,os,time,hashlib
from pathlib import Path
import asyncpg,redis
base=Path(__file__).resolve().parent;dest=Path((base/'latest-takeover-snapshot.path').read_text().strip());sock='/var/lib/ai-agents/codex/pr1-winlink-sockets'
async def pg():
 c=await asyncpg.connect(user='codex_takeover_test',host=sock,port=56621,database='aa_pr1_windows_link_test',timeout=5,command_timeout=5)
 try:
  await c.execute('SET default_transaction_read_only = on')
  rows=await c.fetch("select pid,datname,application_name,state,wait_event_type,wait_event,xact_start,query_start,state_change,pg_blocking_pids(pid) blockers,left(query,1800) query from pg_stat_activity where datname='aa_pr1_windows_link_test' order by pid")
  cols=await c.fetch("select table_name,column_name from information_schema.columns where table_schema='public' and table_name in ('sessions','session_active_runs','device_runtimes') order by table_name,ordinal_position")
  selected=await c.fetch("select * from sessions where id=$1",'sess_5O07Lhbvu1lvCA')
  # Session row contains task state, no authentication fields; exclude any unexpected credential names.
  clean=[{k:v for k,v in dict(r).items() if not any(t in k.lower() for t in ['password','secret','token'])} for r in selected]
  active=await c.fetch('select * from session_active_runs where session_id=$1','sess_5O07Lhbvu1lvCA')
  result={'timeUTC':datetime.datetime.now(datetime.UTC).isoformat(),'activity':[dict(r) for r in rows],'columns':[dict(r) for r in cols],'session':clean,'activeRuns':[dict(r) for r in active]}
  (dest/'postgres-readonly-state.json').write_text(json.dumps(result,default=str,indent=2)+'\n')
  print('PG activity:',json.dumps([{k:v for k,v in dict(r).items() if k not in ['query']} for r in rows],default=str));print('session exists',len(selected),'active runs',len(active))
 finally:await c.close()
asyncio.run(pg())
r=redis.Redis(unix_socket_path=sock+'/redis.sock',decode_responses=True,socket_timeout=3,socket_connect_timeout=3)
start=time.monotonic();assert r.ping();locks=[]
for k in r.scan_iter('pr1-windows-dsh-link:lock:*'):
 value=r.get(k);locks.append({'key':k,'pttlMs':r.pttl(k),'tokenSHA256':hashlib.sha256((value or '').encode()).hexdigest()})
info=r.info('stats');persist=r.info('persistence');memory=r.info('memory')
result={'timeUTC':datetime.datetime.now(datetime.UTC).isoformat(),'ping':True,'latencyMs':round((time.monotonic()-start)*1000,3),'locks':locks,'stats':{k:info.get(k) for k in ['total_connections_received','rejected_connections','total_error_replies','instantaneous_ops_per_sec','keyspace_hits','keyspace_misses']},'persistence':{k:persist.get(k) for k in ['loading','rdb_bgsave_in_progress','aof_enabled']},'memory':{k:memory.get(k) for k in ['used_memory','maxmemory','mem_fragmentation_ratio']}}
(dest/'redis-readonly-state.json').write_text(json.dumps(result,indent=2)+'\n');print('Redis:',json.dumps(result))
