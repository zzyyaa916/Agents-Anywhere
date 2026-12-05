import datetime,hashlib,json,os,pathlib,subprocess,sys
base=pathlib.Path(__file__).resolve().parent
repo=base.parent/'ui-pr1-release-defects'
label,cwd,*command=sys.argv[1:]
source_root=pathlib.Path(os.environ.get('DEFECTS_SOURCE_ROOT',repo))
folder=repo/'docs/design/ui-2026-12/test-logs'
log=folder/('codex-pre-release-fixes-'+label+'-20261205.log')
node=base/'node-v24.21.0-linux-arm64/bin';pg=pathlib.Path('/tmp/aa280-verify.xuusHF/pkg/usr/lib/postgresql/18/bin')
env={**os.environ,'TZ':os.environ.get('TZ','Asia/Shanghai'),'PY_COLORS':'0','NO_COLOR':'1','TMPDIR':'/var/tmp/aa-release-defects-tests','PYTHONPATH':str(source_root/'server')+':'+str(source_root/'connector'),'AGENT_SERVER_TEST_DB_URL':os.environ.get('DEFECTS_TEST_DB_URL','postgresql+asyncpg://defects_test@127.0.0.1:56444/aa_release_defects_test'),'AGENT_SERVER_PG_DUMP':str(pg/'pg_dump'),'AGENT_SERVER_TEST_PG_RESTORE':str(pg/'pg_restore'),'PATH':str(node)+':'+str(pg)+':'+os.environ['PATH'],'LD_LIBRARY_PATH':str(base.parent/'.ui-pr0-tools/pg-libs')+':'+str(base.parent/'.ui-pr0-tools/venv/lib/python3.12/site-packages/psycopg_binary.libs')+':/tmp/aa280-verify.xuusHF/pkg/usr/lib/aarch64-linux-gnu','PLAYWRIGHT_BROWSERS_PATH':'/var/tmp/aa-block5-browser','FONTCONFIG_FILE':str(base.parent/'.ui-block5-tools/fonts.conf')}
source=subprocess.check_output(['git','-c','safe.directory=*','rev-parse','HEAD'],cwd=cwd,text=True).strip()
start=datetime.datetime.now(datetime.UTC).isoformat()
with log.open('xb') as out: result=subprocess.run(command,cwd=cwd,env=env,stdout=out,stderr=subprocess.STDOUT)
raw=log.read_bytes()
raw_capture=None
if b'\r\n' in raw:
    original=log.with_suffix('.raw-output.bin');original.write_bytes(raw)
    raw_capture={'path':original.name,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
    raw=raw.replace(b'\r\n',b'\n');log.write_bytes(raw)
m={'sourceCommit':source,'cwd':cwd,'command':command,'startedAtUTC':start,'finishedAtUTC':datetime.datetime.now(datetime.UTC).isoformat(),'timezone':env['TZ'],'node':subprocess.check_output([str(node/'node'),'--version'],text=True).strip(),'python':subprocess.check_output([str(base.parent/'.ui-pr0-tools/venv/bin/python'),'--version'],text=True).strip(),'postgresql':subprocess.check_output([str(pg/'postgres'),'--version'],env=env,text=True).strip(),'exitCode':result.returncode,'log':{'path':log.name,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'capture':'complete combined stdout and stderr; repository LF line endings; original bytes retained separately when normalization was necessary'},'environment':{k:env[k] for k in ['TZ','TMPDIR','PY_COLORS','AGENT_SERVER_TEST_DB_URL','AGENT_SERVER_PG_DUMP','AGENT_SERVER_TEST_PG_RESTORE','PYTHONPATH']}}
m['rawCapture']=raw_capture
m['gitTrackedDiff']=subprocess.check_output(['git','diff','HEAD','--','server','connector','web-next/src','web-next/messages','web-next/test'],cwd=repo,text=True)
m['clusterDirectory']='/dev/shm/aa-release-defects-pg'
m['postgresPort']=56444
m['testRunnerSHA256']=hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()
(base/(label+'.result.json')).write_text(json.dumps(m,ensure_ascii=False,indent=2)+'\n')
print(label,'exit',result.returncode,'log',log.name,flush=True)
print('\n'.join(raw.decode(errors='replace').splitlines()[-12:]),flush=True)
sys.exit(result.returncode)
