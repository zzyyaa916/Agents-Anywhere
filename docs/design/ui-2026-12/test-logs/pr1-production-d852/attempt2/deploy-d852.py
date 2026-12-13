"""Approved Guangzhou release; production secrets remain root-private."""
import datetime, hashlib, http.client, json, os, pathlib, re, secrets, shutil, ssl, subprocess, time, traceback, urllib.request, urllib.error
ROOT=pathlib.Path('/opt/agents-anywhere-fork')
BACKUP=ROOT/'backups/pr1-d852-20261213T071641Z/attempt2'
HEAD='d8520cd83d68f2de2b3bcb85659647daa03f9510'
OLD='agents-anywhere-fork:2.8.0-60bc4697'
NEW='agents-anywhere-fork:2.9.0-d8520cd8'
PG='agents-anywhere-fork-postgres-1'
SERVER='agents-anywhere-fork-server-1'
WARM='pr1-d852-warmup'
phase='preflight';stopped=False;opened=False;warm=False
proof={'HEAD':HEAD,'startedUTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'ordinaryWritesOpened':False,'checks':[]}
def cmd(argv, stdin=None):
 r=subprocess.run(argv,input=stdin,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
 if r.returncode:
  p=BACKUP/('failed-'+phase+'.private.log');p.write_bytes(r.stdout+r.stderr);p.chmod(0o600)
  raise RuntimeError('operation failed; private diagnostics retained')
 return r.stdout
ci=json.loads(cmd(['docker','inspect',SERVER]))[0]
e=dict(x.split('=',1) for x in ci['Config']['Env'] if '=' in x)
pc=json.loads(cmd(['docker','inspect',PG]))[0]
pe=dict(x.split('=',1) for x in pc['Config']['Env'] if '=' in x)
role=pe['POSTGRES_USER'];db=pe['POSTGRES_DB']
def q(sql,database=db):
 return cmd(['docker','exec',PG,'psql','-v','ON_ERROR_STOP=1','-U',role,'-d',database,'-Atc',sql]).decode().strip()
def compose(*args):
 return cmd(['docker','compose','--env-file',str(ROOT/'fork.env'),'-f',str(ROOT/'compose.yml'),*args])
def save(name,value):
 p=BACKUP/name;p.write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n');p.chmod(0o600)
def dump(name):
 p=BACKUP/name
 with p.open('wb') as f:
  r=subprocess.run(['docker','exec',PG,'pg_dump','-U',role,'-d',db,'-Fc'],stdout=f,stderr=subprocess.PIPE)
 p.chmod(0o600)
 if r.returncode:raise RuntimeError('database dump failed')
 toc=cmd(['docker','exec','-i',PG,'pg_restore','--list'],p.read_bytes())
 (BACKUP/(name+'.toc.private')).write_bytes(toc)
 return {'file':str(p),'bytes':p.stat().st_size,'SHA256':hashlib.sha256(p.read_bytes()).hexdigest(),'dumpExit':0,'TOCExit':0}
def request(base,path,expected,method='GET',data=None):
 raw=json.dumps(data).encode() if data is not None else None
 req=urllib.request.Request(base+path,data=raw,method=method,headers={'content-type':'application/json'} if raw is not None else {})
 try:
  with urllib.request.urlopen(req,timeout=12) as r:status=r.status;body=r.read();ct=r.headers.get('content-type','')
 except urllib.error.HTTPError as r:status=r.code;body=r.read();ct=r.headers.get('content-type','')
 proof['checks'].append({'base':base,'path':path,'method':method,'status':status,'contentType':ct})
 if status not in expected:raise RuntimeError('HTTP business check failed')
 return body,ct

def check(base):
 body,_=request(base,'/api/v2/health',{200});assert json.loads(body)['version']=='2.9.0'
 body,_=request(base,'/api/v2/auth/config',{200});assert json.loads(body).get('needsBootstrap') is False
 body,_=request(base,'/',{200});html=body.decode()
 for path in ['/login','/app','/dashboard','/install.sh']:request(base,path,{200})
 assets=sorted(set(re.findall(r'(?:src|href)="([^"?#]+\.(?:js|css))',html)))
 assert assets,'no actual Web assets'
 for path in assets:
  content,ct=request(base,path,{200});assert content
  assert 'text/html' not in ct,'SPA fallback masquerades as JS/CSS'
 for path in ['/api/v2/auth/me','/api/v2/sessions/list']:request(base,path,{401})
 request(base,'/api/v2/auth/login',{401},'POST',{'email':'pr1-deploy-probe@invalid.example','password':secrets.token_urlsafe(24)})
 u=urllib.request.urlparse(base) if hasattr(urllib.request,'urlparse') else __import__('urllib.parse',fromlist=['urlparse']).urlparse(base)
 conn=http.client.HTTPSConnection(u.hostname,u.port,timeout=12,context=ssl.create_default_context()) if u.scheme=='https' else http.client.HTTPConnection(u.hostname,u.port,timeout=12)
 conn.request('GET','/api/v2/ws',headers={'Upgrade':'websocket','Connection':'Upgrade','Sec-WebSocket-Version':'13','Sec-WebSocket-Key':'dGhlIHNhbXBsZSBub25jZQ=='})
 res=conn.getresponse();status=res.status;res.read();conn.close()
 proof['checks'].append({'base':base,'path':'/api/v2/ws','kind':'unauthenticated Upgrade rejected; not authenticated-stream acceptance','status':status})
 assert status in {401,403},'WebSocket authentication/upgrade path unhealthy'
try:
 assert ci['Image']=='sha256:75cf92dad7b394e102058591996270e08ff4d498beedf82592635435feb72c65'
 assert q('select version_num from alembic_version')=='v2_66'
 assert pathlib.Path('/opt/agents-anywhere-fork/backups/pr1-d852-20261213T071641Z/clone-migration-proof.json').exists()
 active=q("select id from sessions where status='running' order by id").splitlines()
 assert set(active)<= {'sess_zFEkeQujoraYbA','sess_Xq8vMoxF7OeEDw','sess_lNrWJAlMqy2XIg'},'new unaccounted task; refuse stop'
 assert q("select count(*) from session_resume_queue where state not in ('sent','cancelled')")=='0','pending user queue'
 assert q("select count(*) from runtime_channel_switches where state<>'applied'")=='0','unfinished channel switch'
 assert q("select count(*) from session_goals where status not in ('completed','complete','cancelled','failed')")=='0','active goal'
 assert subprocess.run(['docker','inspect',WARM],capture_output=True).returncode!=0,'warmup name already in use'
 proof['taskBoundary']={'oldClaudeRuns':'owner confirmed ended in this conversation; historical records retained','currentNativeThread':'01a26924-32f6-73d1-a899-76ce0fa77156','currentExecution':'independent native/Connector retained; no stop/restart/replay of native or Connector; control through already-authenticated independent SSH','pendingQueue':0,'unfinishedChannelSwitches':0}
 phase='stop-writer'
 cmd(['docker','stop','--time','60',SERVER]);stopped=True
 assert json.loads(cmd(['docker','inspect',SERVER]))[0]['State']['Running'] is False
 assert q("select count(*) from pg_stat_activity where datname=current_database() and backend_type='client backend' and pid<>pg_backend_pid()")=='0','other DB client; preserve pause'
 proof['writerStoppedUTC']=datetime.datetime.now(datetime.timezone.utc).isoformat()
 phase='final-backup'
 for n in ['compose.yml','fork.env']:
  p=BACKUP/('final-'+n);shutil.copyfile(ROOT/n,p);p.chmod(0o600)
 proof['finalDatabaseBackup']=dump('final-stopped-writer.dump')
 fp=BACKUP/'files-final-stopped-writer.tar.gz'
 with fp.open('wb') as f:r=subprocess.run(['tar','-C','/var/lib/docker/volumes/agents-anywhere-fork_files/_data','-czf','-','.'],stdout=f,stderr=subprocess.PIPE)
 fp.chmod(0o600);assert r.returncode==0;cmd(['tar','-tzf',str(fp)])
 proof['finalFilesBackup']={'file':str(fp),'SHA256':hashlib.sha256(fp.read_bytes()).hexdigest(),'bytes':fp.stat().st_size,'archiveAndListExit':0}
 tables=q("select tablename from pg_tables where schemaname='public' order by tablename").splitlines()
 cols={}
 for row in q("select table_name,string_agg(quote_ident(column_name),',' order by ordinal_position) from information_schema.columns where table_schema='public' group by table_name order by table_name").splitlines():
  t,c=row.split('|',1);cols[t]=c
 def fingerprint(database=db):
  parts=[]
  for t in tables:
   if t=='alembic_version':continue
   sql="select '"+t+"', count(*),encode(sha256(convert_to(coalesce(string_agg(h,'' order by h),''),'UTF8')),'hex') from (select encode(sha256(convert_to(row_to_json(x)::text,'UTF8')),'hex') h from (select "+cols[t]+' from "'+t+'") x) z'
   parts.append(sql)
  return '\n'.join(sorted(q(' union all '.join(parts),database).splitlines()))
 baseline=fingerprint();save('final-old-columns-fingerprints.json',{'schema':'v2_66','facts':baseline})
 phase='final-backup-restore-proof'
 ref='aa_pr1_final_backup_d852_20261213_r2'
 assert q("select count(*) from pg_database where datname='"+ref+"'")=='0'
 cmd(['docker','exec',PG,'createdb','-U',role,'-O',role,ref])
 cmd(['docker','exec','-i',PG,'pg_restore','--exit-on-error','--no-owner','-U',role,'-d',ref],(BACKUP/'final-stopped-writer.dump').read_bytes())
 assert fingerprint(ref)==baseline,'final restored backup differs'
 proof['finalRestore']={'database':ref,'restoreExit':0,'all77OldBusinessTablesMatch':True}
 phase='production-migration'
 ef=BACKUP/'final-production-migration.env'
 assert all('\n' not in v and '\r' not in v for v in e.values())
 ef.write_text(''.join(k+'='+v+'\n' for k,v in e.items()));ef.chmod(0o600)
 r=subprocess.run(['docker','run','--rm','--network','agents-anywhere-fork_default','--memory','384m','--cpus','0.5','--env-file',str(ef),'--entrypoint','/opt/venv/bin/python',NEW,'-m','agent_server.infra.db.migrations','upgrade'],capture_output=True)
 (BACKUP/'production-migration.private.log').write_bytes(r.stdout+r.stderr);(BACKUP/'production-migration.private.log').chmod(0o600)
 assert r.returncode==0,'production migration failed'
 assert q('select version_num from alembic_version')=='v2_76'
 assert fingerprint()==baseline,'migration changed existing data'
 proof['migration']={'from':'v2_66','to':'v2_76','exitCode':0,'all77OldBusinessTablesMatch':True}
 phase='private-warmup'
 cmd(['docker','run','-d','--name',WARM,'--network','agents-anywhere-fork_default','--memory','768m','--cpus','1','--env-file',str(ef),'-e','AGENT_SERVER_STATIC_DIR=/app/web-static','-e','PYTHONPATH=/app/server:/app/connector','-p','127.0.0.1:18501:8000','-v','agents-anywhere-fork_files:/data',NEW]);warm=True
 for _ in range(60):
  try:
   with urllib.request.urlopen('http://127.0.0.1:18501/api/v2/health',timeout=2) as r:
    if r.status==200:break
  except (OSError,urllib.error.URLError):time.sleep(1)
 else:raise RuntimeError('private candidate startup failed')
 check('http://127.0.0.1:18501')
 cmd(['docker','stop','--time','30',WARM]);cmd(['docker','rm',WARM]);warm=False
 phase='open-business-writes'
 envtext=(ROOT/'fork.env').read_text();lines=envtext.splitlines();hits=sum(x.startswith('FORK_IMAGE=') for x in lines);assert hits==1,'image selector ambiguous'
 updated='\n'.join('FORK_IMAGE='+NEW if x.startswith('FORK_IMAGE=') else x for x in lines)+'\n'
 tmp=ROOT/'fork.env.pr1-d852.tmp';tmp.write_text(updated);tmp.chmod(0o600);os.replace(tmp,ROOT/'fork.env')
 # From here no old-backup overwrite: clients may reconnect as soon as compose starts.
 opened=True;proof['ordinaryWritesOpened']=True;proof['writeOpenDecisionUTC']=datetime.datetime.now(datetime.timezone.utc).isoformat()
 compose('up','-d','--no-deps','--force-recreate','server')
 for _ in range(60):
  try:
   with urllib.request.urlopen('http://127.0.0.1:18500/api/v2/health',timeout=2) as r:
    if r.status==200:break
  except (OSError,urllib.error.URLError):time.sleep(1)
 else:raise RuntimeError('formal candidate startup failed')
 phase='formal-TLS-business-checks';check('https://81.71.71.114:9443')
 deployed=json.loads(cmd(['docker','inspect',SERVER]))[0]
 image=json.loads(cmd(['docker','image','inspect',deployed['Image']]))[0]
 assert image['Config']['Labels']['org.opencontainers.image.revision']==HEAD
 assert q('select version_num from alembic_version')=='v2_76'
 proof.update({'status':'DEPLOYED','endedUTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'container':deployed['Id'],'image':deployed['Image'],'version':'2.9.0','address':'https://81.71.71.114:9443','userCount':int(q('select count(*) from users')),'sessionCount':int(q('select count(*) from sessions')),'timelineItems':int(q('select count(*) from timeline_items')),'nativeAndConnectorStopped':False,'oldClaudeRecordsDeleted':False,'rollbackExecuted':False})
 save('deployment-result.json',proof)
 print(json.dumps(proof,ensure_ascii=False))
except Exception:
 (BACKUP/'deployment-exception.private.log').write_text(traceback.format_exc());(BACKUP/'deployment-exception.private.log').chmod(0o600)
 proof.update({'status':'FAILED','failedPhase':phase,'ordinaryWritesOpened':opened})
 try:
  if warm:cmd(['docker','stop','--time','30',WARM]);cmd(['docker','rm',WARM]);warm=False
  if stopped and not opened:
   current=q('select version_num from alembic_version')
   if current!='v2_66':
    dump('failed-before-open-v76.dump')
    assert q("select count(*) from pg_stat_activity where datname=current_database() and backend_type='client backend' and pid<>pg_backend_pid()")=='0'
    cmd(['docker','exec',PG,'dropdb','-U',role,db]);cmd(['docker','exec',PG,'createdb','-U',role,'-O',role,db])
    cmd(['docker','exec','-i',PG,'pg_restore','--exit-on-error','--no-owner','-U',role,'-d',db],(BACKUP/'final-stopped-writer.dump').read_bytes())
   if (BACKUP/'final-fork.env').exists():shutil.copyfile(BACKUP/'final-fork.env',ROOT/'fork.env')
   compose('up','-d','--no-deps','--force-recreate','server')
   proof['safePreWriteRollback']=True
  elif opened:
   cmd(['docker','stop','--time','60',SERVER])
   proof['protectedFailureBackup']=dump('failed-after-open-preserve-v76.dump')
   proof['oldBackupOverwrite']=False;proof['servicePausedToProtectNewData']=True
 except Exception:
  proof['recoveryNeedsAttention']=True
 save('deployment-result.json',proof);print(json.dumps({'status':'FAILED','phase':phase,'ordinaryWritesOpened':opened,'proof':str(BACKUP/'deployment-result.json')}));raise SystemExit(1)
