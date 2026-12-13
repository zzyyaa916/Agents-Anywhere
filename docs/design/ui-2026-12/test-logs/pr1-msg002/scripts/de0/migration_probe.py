"""Disposable real PostgreSQL migration/classifier/backup tests, no live update."""
import asyncio,os,json,uuid,subprocess,hashlib
from pathlib import Path
import asyncpg
from alembic import command
from agent_server.infra.db.migrations import upgrade_database,_alembic_config,classify_database
from agent_server.infra.repositories.facade import Store
sock='/var/lib/ai-agents/codex/pr1-winlink-sockets';db='aa_pr1_v76_'+uuid.uuid4().hex[:8]+'_test';checks=[];clones=[]
url=lambda d:'postgresql+asyncpg://codex_takeover_test@/'+d+'?host=%2Fvar%2Flib%2Fai-agents%2Fcodex%2Fpr1-winlink-sockets&port=56621'
async def query(sql,*args,database=None):
 c=await asyncpg.connect(user='codex_takeover_test',host=sock,port=56621,database=database or db,command_timeout=30)
 try:return [dict(r) for r in await c.fetch(sql,*args)]
 finally:await c.close()
def q(sql,*args,**kwargs):return asyncio.run(query(sql,*args,**kwargs))
def check(name,ok,**detail):checks.append({'check':name,'ok':bool(ok),**detail});print(('PASS ' if ok else 'FAIL ')+name+' '+json.dumps(detail,default=str),flush=True)
def clone(suffix,source=db):
 n=db.replace('_test','_'+suffix+'_test');q('CREATE DATABASE '+n+' TEMPLATE '+source,database='postgres');clones.append(n);return n
q('CREATE DATABASE '+db,database='postgres');os.environ['AGENT_SERVER_DB_URL']=url(db)
upgrade_database(db_url=url(db),revision='v2_74')
async def seed():
 s=Store()
 try:
  await s.create_user(user_id='audit_v76',password='test-only-not-a-login')
  con,_,_=await s.create_connector(name='migration-only',user_id='audit_v76')
  p=await s.create_project(user_id='audit_v76',connector_id=con.id,name='migration',workspace_path='/work/migration',manually_created=True)
  ss=[await s.create_session(connector_id=con.id,project_id=p.id,runtime='codex',external_session_id='v76-'+v,title=v,cwd=None) for v in ['a','b']]
  return [s.id for s in ss]
 finally:await s.engine.dispose()
a,b=asyncio.run(seed())
q("INSERT INTO session_runtime_event_receipts(session_id,source_event_id,event_digest) VALUES($1,'client:legacy','digest-a'),($2,'client:legacy','digest-b'),($1,'runtime:event','runtime-digest')",a,b)
upgrade_database(db_url=url(db),revision='v2_75');check('actual v74 to v75 chain',q('SELECT version_num FROM alembic_version')[0]['version_num']=='v2_75')
for state in ['claimed','dispatched','failed','unknown']:
 q("INSERT INTO client_message_receipts(session_id,client_message_id,content_digest,state,attempt_id,created_at,updated_at,result_json) VALUES($1,$2,$3,$4,$5,'t','t',$6)",a,'seed-'+state,'digest-'+state,state,'att-'+state,'{"accepted":true}' if state=='dispatched' else None)
before=q('SELECT * FROM client_message_receipts ORDER BY session_id,client_message_id');pre75=clone('pre75')
q("CREATE FUNCTION audit_fail_v76() RETURNS event_trigger LANGUAGE plpgsql AS $$ BEGIN IF current_query() LIKE '%CREATE INDEX idx_client_message_receipts_lease%' THEN RAISE EXCEPTION 'audit injected v76 PostgreSQL DDL failure'; END IF; END $$")
q('CREATE EVENT TRIGGER audit_fail_v76 ON ddl_command_start EXECUTE FUNCTION audit_fail_v76()');failed=False
try:upgrade_database(db_url=url(db))
except Exception as e:failed=True;print('EXPECTED injected failure:',type(e).__name__,flush=True)
cols=q("SELECT column_name FROM information_schema.columns WHERE table_name='client_message_receipts'")
check('v76 failed DDL all-or-nothing version/columns/data',failed and q('SELECT version_num FROM alembic_version')[0]['version_num']=='v2_75' and not any(r['column_name']=='phase' for r in cols) and before==q('SELECT * FROM client_message_receipts ORDER BY session_id,client_message_id'))
q('DROP EVENT TRIGGER audit_fail_v76');q('DROP FUNCTION audit_fail_v76()');upgrade_database(db_url=url(db))
after=q('SELECT * FROM client_message_receipts ORDER BY session_id,client_message_id')
check('actual v75 to v76 upgrade',q('SELECT version_num FROM alembic_version')[0]['version_num']=='v2_76')
claimed=next(r for r in after if r['client_message_id']=='seed-claimed');check('historical claimed conservatively unknown',claimed['state']=='unknown' and claimed['phase']=='unknown' and claimed['lease_expires_at'] is None)
check('all historical identities/digests/results retained',len(before)==len(after) and all(all(x[k]==y[k] for k in ['session_id','client_message_id','content_digest','attempt_id','result_json','created_at']) for x,y in zip(before,after)))
check('non-claimed states unchanged and legacy rows intact',all(x['state']==y['state'] for x,y in zip(before,after) if x['state']!='claimed') and len(q('SELECT * FROM session_runtime_event_receipts'))==3)
blocked=False
try:command.downgrade(_alembic_config(url(db)),'v2_75')
except RuntimeError:blocked=True
check('downgrade refusal preserves v76 data/version ONLY',blocked and after==q('SELECT * FROM client_message_receipts ORDER BY session_id,client_message_id') and q('SELECT version_num FROM alembic_version')[0]['version_num']=='v2_76')
# Test actual schema variants. Missing PK also removes its unique enforcement.
variants={
 'complete':None,
 'missingpk':'ALTER TABLE client_message_receipts DROP CONSTRAINT client_message_receipts_pkey',
 'missingfk':'ALTER TABLE client_message_receipts DROP CONSTRAINT client_message_receipts_session_id_fkey',
 'missingcheck':'ALTER TABLE client_message_receipts DROP CONSTRAINT ck_client_message_receipts_state',
 'weakcheck':"ALTER TABLE client_message_receipts DROP CONSTRAINT ck_client_message_receipts_state; ALTER TABLE client_message_receipts ADD CONSTRAINT audit_weak CHECK (state <> 'claimed' OR true)",
 'missingresult':'ALTER TABLE client_message_receipts DROP COLUMN result_json',
 'nullablephase':'ALTER TABLE client_message_receipts ALTER COLUMN phase DROP NOT NULL',
 'wrongtype':'ALTER TABLE client_message_receipts ALTER COLUMN content_digest TYPE INTEGER USING 0',
 'uniqueonly':'ALTER TABLE client_message_receipts DROP CONSTRAINT client_message_receipts_pkey; ALTER TABLE client_message_receipts ADD UNIQUE (session_id,client_message_id)',
}
# Exercise complete structural validation beyond the four original counterexamples.
variants.update({
 'unvalidatedcheck': "ALTER TABLE client_message_receipts DROP CONSTRAINT ck_client_message_receipts_state; ALTER TABLE client_message_receipts ADD CONSTRAINT ck_client_message_receipts_state CHECK (state IN ('claimed','dispatched','failed','unknown')) NOT VALID",
 'partialindex': "DROP INDEX idx_client_message_receipts_state; CREATE INDEX idx_client_message_receipts_state ON client_message_receipts(state,updated_at) WHERE state='claimed'",
 'missinglease': 'ALTER TABLE client_message_receipts DROP COLUMN lease_expires_at',
 'wrongfkcolumn': "ALTER TABLE client_message_receipts DROP CONSTRAINT client_message_receipts_session_id_fkey; UPDATE sessions SET external_session_id=id; ALTER TABLE sessions ADD UNIQUE(external_session_id); ALTER TABLE client_message_receipts ADD FOREIGN KEY(session_id) REFERENCES sessions(external_session_id) ON DELETE CASCADE",
})
# Actual migration may name check differently; discover exact identifier.
ck=q("SELECT conname FROM pg_constraint WHERE conrelid='client_message_receipts'::regclass AND contype='c'")[0]['conname']
for tag,sql in variants.items():
 n=clone(tag);q('DROP TABLE alembic_version',database=n)
 if sql:
  for statement in sql.replace('ck_client_message_receipts_state',ck).split(';'):q(statement,database=n)
 state=asyncio.run(classify_database(url(n)));expected='v2' if tag=='complete' else 'unknown'
 check('unversioned structure '+tag,state.kind==expected,actualKind=state.kind,actualRevision=state.revision,database=n)
 if tag!='complete':
  refused=False
  try:upgrade_database(db_url=url(n))
  except Exception:refused=True
  stamp=q("SELECT to_regclass('alembic_version') IS NOT NULL present",database=n)[0]['present']
  check('incomplete schema refuses stamp '+tag,refused and not stamp,stampPresent=stamp)
# Real custom-format backup/restore on v75; isolated old application readiness next script.
private=Path(__file__).parent/'private';private.mkdir(mode=0o700,exist_ok=True);private.chmod(0o700)
pg=Path('/tmp/aa280-verify.xuusHF/pkg/usr/lib/postgresql/18/bin');dump=private/'v75-before-v76.dump';env=dict(os.environ);state=json.loads((Path(__file__).resolve().parent.parent/'.ui-pr1-takeover-tools/windows-link-private/state.json').read_text());env['LD_LIBRARY_PATH']=json.loads(Path(state['candidateEnvironment']).read_text()).get('LD_LIBRARY_PATH','')
baseargs=['-h',sock,'-p','56621','-U','codex_takeover_test']
p=subprocess.run([str(pg/'pg_dump'),*baseargs,'-Fc','-f',str(dump),pre75],env=env,capture_output=True,text=True);assert p.returncode==0,p.stderr;dump.chmod(0o600)
restore=db.replace('_test','_restore75_test');q('CREATE DATABASE '+restore,database='postgres');clones.append(restore)
p=subprocess.run([str(pg/'pg_restore'),*baseargs,'--exit-on-error','--no-owner','--no-privileges','-d',restore,str(dump)],env=env,capture_output=True,text=True);assert p.returncode==0,p.stderr
check('actual v75 backup restore receipt data and version',q('SELECT * FROM client_message_receipts ORDER BY session_id,client_message_id',database=restore)==before and q('SELECT version_num FROM alembic_version',database=restore)[0]['version_num']=='v2_75',restore=restore,backupSHA256=hashlib.sha256(dump.read_bytes()).hexdigest())
Path(os.environ['MIGRATION_RESULT']).write_text(json.dumps({'candidateHEAD':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'database':db,'preV75Database':pre75,'restore75Database':restore,'clones':clones,'checks':checks,'allPass':all(c['ok'] for c in checks)},indent=2)+'\n')
raise SystemExit(0 if all(c['ok'] for c in checks) else 1)
