"""Task B: run Codex review-only draft v2 SQL (verbatim file) on disposable PG 16.16 with 1,000,000 sessions rows and
measure how long ordinary single-row reads/writes on sessions are blocked, plus WAL volume. Two runs: fresh upgrade
(column absent) and re-upgrade (column present with facts on every row, as after a stamp-back rollback)."""
import asyncio,json,subprocess,time,os,asyncpg
DSN='postgresql://s1_test@127.0.0.1:56457/aa_s1_arch_test'
SQL=os.environ['DRAFT']; PSQL=os.environ['PSQL']
def P(**k): print(json.dumps(k,ensure_ascii=False),flush=True)
async def prober(stop,samples):
  c=await asyncpg.connect(DSN)
  while not stop.is_set():
    t=time.monotonic()
    try:
      async with c.transaction():
        await c.execute("set local lock_timeout='60s'")
        await c.execute("update sessions set title=title where id='sess_arch_7'")
      samples.append(time.monotonic()-t)
    except Exception as e: samples.append(('err',str(e)[:80]))
    await asyncio.sleep(0.02)
  await c.close()
async def run(label):
  a=await asyncpg.connect(DSN); w0=await a.fetchval("select pg_current_wal_lsn()")
  stop=asyncio.Event(); samples=[]; task=asyncio.create_task(prober(stop,samples)); await asyncio.sleep(0.5)
  t=time.monotonic(); proc=await asyncio.create_subprocess_exec(PSQL,'-h','127.0.0.1','-p','56457','-U','s1_test','-d','aa_s1_arch_test','-v','ON_ERROR_STOP=1','-f',SQL,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.STDOUT)
  out,_=await proc.communicate(); dur=time.monotonic()-t
  await asyncio.sleep(0.5); stop.set(); await task
  w1=await a.fetchval("select pg_current_wal_lsn()"); wal=await a.fetchval("select pg_wal_lsn_diff($1,$2)",w1,w0)
  lat=[s for s in samples if not isinstance(s,tuple)]
  P(run=label,psqlExit=proc.returncode,draftSeconds=round(dur,3),walBytes=int(wal),probeSamples=len(samples),
    probeMaxBlockedMs=round(max(lat)*1000,1) if lat else None,probeErrors=[s for s in samples if isinstance(s,tuple)][:3],psqlTail=out.decode()[-300:])
  await a.close()
async def main():
  a=await asyncpg.connect(DSN)
  n=await a.fetchval("select count(*) from sessions")
  if n<1000000:
    await a.execute("""insert into sessions select ('sess_arch_'||g), connector_id, runtime, origin, model_selection_id, permission_selection_id, ('arch-'||g), title, cwd, status, takeover, pinned, pinned_at, archived, archived_at, last_read_seq, last_synced_at, source_observed_at, last_activity_at, seq, updated_seq, created_at, updated_at, timeline_reset_seq, source_state, source_state_at, source_scan_token, dsh_archive_legacy, runtime_id, latest_turn_end_seq, sort_at, source_state_reason, source_observation_origin, seq_allocated_high, project_id, title_source, source_changed_seq, quota_json, review_state, auto_resume_json, manual_phase from sessions, generate_series(1,1000000) g where id not like 'sess_arch_%' limit 1000000""")
  await a.execute("vacuum analyze sessions")
  P(rows=await a.fetchval("select count(*) from sessions"),pg=await a.fetchval("select version()"))
  await a.close()
  await run('fresh-upgrade(column absent)')
  a=await asyncpg.connect(DSN)
  await a.execute("""update sessions set execution_lifecycle_json='{"version":1,"serverRevision":3,"work":{"workId":"wwwwwwwwwwwwwwwwwwwwww"}}'""")
  await a.execute("vacuum analyze sessions"); await a.close()
  await run('re-upgrade(column present, facts on every row)')
asyncio.run(main())
