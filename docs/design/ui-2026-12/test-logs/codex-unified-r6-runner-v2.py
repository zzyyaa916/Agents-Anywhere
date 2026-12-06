import datetime,hashlib,json,os,pathlib,subprocess,sys,re
base=pathlib.Path(__file__).resolve().parent
repo=base.parent/'ui-pr1-release-defects'
label,cwd,*command=sys.argv[1:]
folder=repo/'docs/design/ui-2026-12/test-logs'
log=folder/('codex-unified-r6-'+label+'.log')
pg=pathlib.Path('/tmp/aa280-verify.xuusHF/pkg/usr/lib/postgresql/18/bin')
database=os.environ.get('AA_EVIDENCE_DATABASE','aa_unified_r6_test')
env={**os.environ,'TZ':os.environ.get('TZ','Asia/Shanghai'),'PY_COLORS':'0','NO_COLOR':'1','TMPDIR':'/var/tmp/aa-unified-r6-tests','PYTHONPATH':str(repo/'server')+':'+str(repo/'connector'),'AGENT_SERVER_TEST_DB_URL':'postgresql+asyncpg://unified_r6_test@127.0.0.1:56447/'+database,'AGENT_SERVER_PG_DUMP':str(pg/'pg_dump'),'AGENT_SERVER_TEST_PG_RESTORE':str(pg/'pg_restore'),'PATH':'/opt/node24/bin:'+str(pg)+':'+os.environ['PATH'],'LD_LIBRARY_PATH':str(base.parent/'.ui-pr0-tools/pg-libs')+':'+str(base.parent/'.ui-pr0-tools/venv/lib/python3.12/site-packages/psycopg_binary.libs')+':/tmp/aa280-verify.xuusHF/pkg/usr/lib/aarch64-linux-gnu','PLAYWRIGHT_BROWSERS_PATH':'/var/tmp/aa-block5-browser','FONTCONFIG_FILE':str(base.parent/'.ui-block5-tools/fonts.conf')}
pathlib.Path(env['TMPDIR']).mkdir(exist_ok=True)
source_start=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()
diff_start=hashlib.sha256(subprocess.check_output(['git','diff','HEAD'],cwd=repo)).hexdigest()
scripts={}
for arg in command:
    candidate=pathlib.Path(arg)
    if not candidate.is_absolute(): candidate=pathlib.Path(cwd)/candidate
    if candidate.is_file() and candidate.suffix in {'.py','.mjs'}:
        scripts[str(candidate.resolve())]=hashlib.sha256(candidate.read_bytes()).hexdigest()
started=datetime.datetime.now(datetime.UTC).isoformat()
with log.open('xb') as out: result=subprocess.run(command,cwd=cwd,env=env,stdout=out,stderr=subprocess.STDOUT)
raw=log.read_bytes()
redacted,count=re.subn(rb'(setup-token:[ \t]*)([^\s\r\n]+)',rb'\1[REDACTED_TEMP_SETUP_TOKEN]',raw)
redaction=None
if count:
    private=base/(log.name+'.raw');private.write_bytes(raw);private.chmod(0o600)
    redaction={'originalSHA256':hashlib.sha256(raw).hexdigest(),'replacements':count,'privateRawPath':str(private)}
    raw=redacted;log.write_bytes(raw)
m={'sourceCommit':source_start,'trackedDiffSHA256':diff_start,'endCommit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),'command':command,'cwd':cwd,'startedAtUTC':started,'finishedAtUTC':datetime.datetime.now(datetime.UTC).isoformat(),'timezone':env['TZ'],'exitCode':result.returncode,'log':log.name,'sha256':hashlib.sha256(raw).hexdigest(),'database':env.get('AA_EVIDENCE_DATABASE','aa_unified_r6_test'),'clusterDirectory':'/dev/shm/aa-unified-r6-pg','postgresPort':56447,'runnerSHA256':hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),'scriptSHA256':scripts,'sourceTrees':{p:subprocess.check_output(['git','rev-parse',source_start+':'+p],cwd=repo,text=True).strip() for p in ['server','connector','web-next/src','web-next/test']},'scenarioEnvironment':{k:v for k,v in env.items() if k in {'AA_PREVIEW_ENTRY_SELECTOR','AA_USAGE_BROWSER_TZ','AA_EVIDENCE_DATABASE','AA_DRAFT_BASELINE','AA_MARKDOWN_BASELINE','AA_PERF_ACTIONS_BASELINE','AGENTS_ANYWHERE_API','HOME'}},'redaction':redaction,'validationStatus':('final A-series regression; R1 architecture remains unapproved/unimplemented' if os.environ.get('AA_FINAL_SCOPE')=='1' else 'interim working-tree run; not final integrated acceptance')}
(base/(label+'.json')).write_text(json.dumps(m,indent=2)+'\n')
print(json.dumps(m)); print('\n'.join(raw.decode(errors='replace').splitlines()[-18:]))
sys.exit(result.returncode)
