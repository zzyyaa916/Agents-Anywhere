"""Real PostgreSQL v74->75, transactional DDL failure, refusal and classifier probe."""
import asyncio,os,json,datetime,uuid
from pathlib import Path
import asyncpg
from alembic import command
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from agent_server.infra.db.migrations import upgrade_database,_alembic_config,classify_database
from agent_server.infra.repositories.facade import Store
from agent_server.services.session_run import SessionRunService
from types import SimpleNamespace
sock='/var/lib/ai-agents/codex/pr1-winlink-sockets';db='aa_pr1_mig_'+uuid.uuid4().hex[:8]+'_test';checks=[]
url=lambda d:'postgresql+asyncpg://codex_takeover_test@/'+d+'?host=%2Fvar%2Flib%2Fai-agents%2Fcodex%2Fpr1-winlink-sockets&port=56621'
async def query(sql,*args,database=None):
 c=await asyncpg.connect(user='codex_takeover_test',host=sock,port=56621,database=database or db,command_timeout=15)
 try:return [dict(r) for r in await c.fetch(sql,*args)]
 finally:await c.close()
def q(sql,*args,**kwargs):return asyncio.run(query(sql,*args,**kwargs))
def check(name,ok,**detail):
 checks.append({'check':name,'ok':bool(ok),**detail});print(('PASS ' if ok else 'FAIL ')+name+' '+json.dumps(detail,default=str),flush=True)
q('CREATE DATABASE '+db,database='postgres');os.environ['AGENT_SERVER_DB_URL']=url(db)
upgrade_database(db_url=url(db),revision='v2_74')
async def seed():
 s=Store()
 try:
  await s.create_user(user_id='audit_mig',password='test-only-not-a-login')
  conn,_,_=await s.create_connector(name='migration-only',user_id='audit_mig')
  p=await s.create_project(user_id='audit_mig',connector_id=conn.id,name='migration',workspace_path='/work/migration',manually_created=True)
  a=await s.create_session(connector_id=conn.id,project_id=p.id,runtime='codex',external_session_id='migration-a',title='a',cwd=None)
  b=await s.create_session(connector_id=conn.id,project_id=p.id,runtime='codex',external_session_id='migration-b',title='b',cwd=None)
  return a.id,b.id
 finally:await s.engine.dispose()
a,b=asyncio.run(seed())
q("INSERT INTO session_runtime_event_receipts(session_id,source_event_id,event_digest) VALUES($1,'client:legacy','digest-a'),($2,'client:legacy','digest-b'),($1,'runtime:event','runtime-digest')",a,b)
q("CREATE FUNCTION audit_fail_v75() RETURNS event_trigger LANGUAGE plpgsql AS $$ BEGIN IF current_query() LIKE '%CREATE INDEX idx_client_message_receipts_state%' THEN RAISE EXCEPTION 'audit injected PostgreSQL DDL failure'; END IF; END $$")
q('CREATE EVENT TRIGGER audit_fail_v75 ON ddl_command_start EXECUTE FUNCTION audit_fail_v75()')
failed=False
try:upgrade_database(db_url=url(db))
except Exception as e:failed=True;print('EXPECTED injected migration error:',type(e).__name__,str(e).splitlines()[0],flush=True)
check('actual PostgreSQL DDL failure rolled back v75 table and version',failed and q("SELECT version_num FROM alembic_version")[0]['version_num']=='v2_74' and q("SELECT to_regclass('client_message_receipts') IS NULL AS absent")[0]['absent'])
q('DROP EVENT TRIGGER audit_fail_v75');q('DROP FUNCTION audit_fail_v75()');upgrade_database(db_url=url(db))
rows=q('SELECT session_id,client_message_id,content_digest,state FROM client_message_receipts ORDER BY session_id')
check('real upgrade v74 to v75',q('SELECT version_num FROM alembic_version')[0]['version_num']=='v2_75')
check('legacy client receipts become unknown; runtime receipt retained',len(rows)==2 and all(x['state']=='unknown' and x['client_message_id']=='legacy' for x in rows) and len(q('SELECT * FROM session_runtime_event_receipts'))==3,rows=rows)
q("INSERT INTO client_message_receipts(session_id,client_message_id,content_digest,state,attempt_id,created_at,updated_at,result_json) VALUES($1,'new-sent','d','dispatched','a','t','t','{\"accepted\":true}')",a)
before=q('SELECT * FROM client_message_receipts ORDER BY session_id,client_message_id');blocked=False
try:command.downgrade(_alembic_config(url(db)),'v2_74')
except RuntimeError as e:blocked=True;print('EXPECTED downgrade refusal:',str(e),flush=True)
check('downgrade refuses without data/version loss (not application rollback proof)',blocked and before==q('SELECT * FROM client_message_receipts ORDER BY session_id,client_message_id') and q('SELECT version_num FROM alembic_version')[0]['version_num']=='v2_75')
partial=db.replace('_test','_partial_test');q('CREATE DATABASE '+partial+' TEMPLATE '+db,database='postgres');q('DROP TABLE alembic_version',database=partial);q('ALTER TABLE client_message_receipts DROP CONSTRAINT client_message_receipts_pkey',database=partial)
state=asyncio.run(classify_database(url(partial)));check('unversioned v75 missing receipt primary key must be rejected',state.kind=='unknown',actualKind=state.kind,actualRevision=state.revision)
upgrade_database(db_url=url(partial))
async def broken_claim():
 e=create_async_engine(url(partial),poolclass=NullPool)
 try:await SessionRunService(SimpleNamespace(_engine=e),None,None)._claim_client_message(a,'probe','d')
 finally:await e.dispose()
try:asyncio.run(broken_claim());claim_error=None
except Exception as e:claim_error=str(e).splitlines()[0];print('ACTUAL accepted partial-schema claim error:',claim_error,flush=True)
check('accepted unversioned schema is actually usable',claim_error is None,error=claim_error)
Path(os.environ['MIGRATION_RESULT']).write_text(json.dumps({'candidateHEAD':'28dd7da70c33f8534cadc614148367d59fda4f38','database':db,'partialDatabase':partial,'checks':checks,'allPass':all(c['ok'] for c in checks)},indent=2)+'\n')
raise SystemExit(0 if all(c['ok'] for c in checks) else 1)
