import asyncio,datetime,json,os,pwd
from pathlib import Path
import asyncpg

async def main():
 r={'observedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'operation':'connect as own OS identity to existing isolated PG56501, read-only metadata only; no password guess, config reads, writes, truncation, deletion or reset','host':'127.0.0.1','port':56501,'requestedRole':pwd.getpwuid(os.getuid()).pw_name,'maintenanceDatabase':'postgres','databases':None}
 try:
  c=await asyncpg.connect(host=r['host'],port=r['port'],user=r['requestedRole'],database='postgres',timeout=3,server_settings={'default_transaction_read_only':'on','application_name':'aa_codex_readonly_inventory','statement_timeout':'3000'})
  try:
   r['effectiveRole']=await c.fetchval('SELECT current_user');r['transactionReadOnly']=await c.fetchval('SHOW transaction_read_only')
   r['databases']=[dict(x) for x in await c.fetch("SELECT datname,pg_get_userbyid(datdba) AS owner,datallowconn FROM pg_database WHERE datname LIKE 'aa%test%' ORDER BY datname")]
   r['exitCode']=0
  finally:await c.close()
 except Exception as e:r.update(exitCode=1,errorType=type(e).__name__)
 r['conclusion']='No database is authorized for destructive tests merely by its name; ownership, dedicated use and permission still require confirmation.'
 out=Path(__file__).resolve().parents[2]/'ui-pr1-final-codex/docs/design/ui-2026-12/test-logs/codex-remediation-review-pg-readonly-v1.json';out.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n');print(json.dumps(r,ensure_ascii=False))
asyncio.run(main())
