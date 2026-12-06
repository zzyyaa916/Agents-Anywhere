import datetime,hashlib,json,os,pathlib,subprocess,sys
private=pathlib.Path(__file__).resolve().parent
repo=private.parent/'ui-pr1-a8-account-proof'
label,cwd,*command=sys.argv[1:]
out=repo/'docs/design/ui-2026-12/test-logs';log=out/('codex-a8-proof-'+label+'.log')
env={'PATH':'/opt/node24/bin:/usr/local/bin:/usr/bin:/bin','HOME':str(private/'test-home'),'LANG':'C.UTF-8','PYTHONPATH':str(repo/'connector')+':'+str(repo/'server'),'TZ':'Asia/Shanghai','PY_COLORS':'0','NO_COLOR':'1'}
pathlib.Path(env['HOME']).mkdir(exist_ok=True,mode=0o700)
t=datetime.datetime.now(datetime.UTC).isoformat()
with log.open('xb') as f:r=subprocess.run(command,cwd=cwd,env=env,stdout=f,stderr=subprocess.STDOUT)
m={'sourceCommit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),'trackedDiffSHA256':hashlib.sha256(subprocess.check_output(['git','diff','HEAD'],cwd=repo)).hexdigest(),'command':command,'cwd':cwd,'startedAtUTC':t,'finishedAtUTC':datetime.datetime.now(datetime.UTC).isoformat(),'exitCode':r.returncode,'log':log.name,'logSHA256':hashlib.sha256(log.read_bytes()).hexdigest(),'timezone':'Asia/Shanghai','scope':'Isolated investigation only; no production debit, no actual ChatGPT account/desktop client test','environmentIsolation':'allowlist env, private HOME, no auth environment inherited'}
(out/('codex-a8-proof-'+label+'.environment.json')).write_text(json.dumps(m,indent=2)+'\n');print(json.dumps(m));print('\n'.join(log.read_text().splitlines()[-12:]));sys.exit(r.returncode)
