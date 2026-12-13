"""Frozen-candidate full Node checks, reuse only own cache with identical manifests."""
import datetime,glob,hashlib,json,os,pathlib,subprocess
base=pathlib.Path(__file__).resolve().parent;root=base.parent;repo=root/'ui-pr1-final-7865af22';audit=root/'ui-pr1-final-codex-takeover';out=audit/'docs/design/ui-2026-12/test-logs/pr1-final-regression-de0';node='/opt/node24/bin/node';npm='/opt/node24/bin/npm';runs=[]
env=dict(os.environ,PATH='/opt/node24/bin:/usr/local/bin:/usr/bin:/bin',TZ='Asia/Shanghai',NEXT_TELEMETRY_DISABLED='1',NEXT_OUTPUT='export',TMPDIR='/var/lib/ai-agents/codex/tmp/pr1-final28dd')
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip();assert head=='de0ef02561665293c13890ffd17f64f80a16aeb4'
def run(label,args,cwd):
 start=datetime.datetime.now(datetime.UTC).isoformat()
 with (out/(label+'.log')).open('xb') as f:p=subprocess.run(list(map(str,args)),env=env,cwd=cwd,stdout=f,stderr=subprocess.STDOUT)
 meta={'head':head,'command':list(map(str,args)),'cwd':str(cwd),'startedUTC':start,'finishedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'exitCode':p.returncode,'node':subprocess.check_output([node,'--version'],text=True).strip(),'TZ':'Asia/Shanghai','SHA256':hashlib.sha256((out/(label+'.log')).read_bytes()).hexdigest(),'environment':'ARM full Node automated tests/build; no Windows install or GUI/model acceptance'}
 (out/(label+'.json')).write_text(json.dumps(meta,indent=2)+'\n');runs.append(p.returncode);print(label,'exit='+str(p.returncode),flush=True);return p.returncode
# No borrowed credentials/cache account; every cache directory is owned by this UID.
cache={'web-next':root/'ui-pr1-final-codex/web-next','desktop-workbench':root/'integration-2.8.0/desktop-workbench'}
for name,src in cache.items():
 dst=repo/name;a=json.loads((src/'package.json').read_text());b=json.loads((dst/'package.json').read_text());assert a.get('dependencies')==b.get('dependencies') and a.get('devDependencies')==b.get('devDependencies')
 assert (src/'node_modules').stat().st_uid==os.getuid()
 if name=='desktop-workbench':
  ar=json.loads((src/'renderer/package.json').read_text());br=json.loads((dst/'renderer/package.json').read_text());assert ar['dependencies']==br['dependencies'] and ar['devDependencies']==br['devDependencies']
 if not (dst/'node_modules').exists():assert run(name+'-cache-copy',['cp','-a','--reflink=auto',src/'node_modules',dst/'node_modules'],repo)==0
 # Record actual installed dependency versions, not only semver declarations.
 script="const fs=require('fs');let p=JSON.parse(fs.readFileSync('package.json'));let d={};for(let n of Object.keys({...p.dependencies,...p.devDependencies})){try{d[n]=JSON.parse(fs.readFileSync('node_modules/'+n+'/package.json')).version}catch(e){d[n]='MISSING'}}console.log(JSON.stringify(d,null,2))"
 assert run(name+'-resolved-deps',[node,'-e',script],dst)==0
web=repo/'web-next';desktop=repo/'desktop-workbench';renderer=desktop/'renderer'
for label,script in [('web-test','test'),('web-typecheck','typecheck'),('web-protocol','protocol:check'),('web-build','build')]:run(label,[npm,'run',script],web)
# Expand test:main exactly: build:info + tsc + all generated main/backend tests;
# no Yarn installation/state mutation needed to execute the declared commands.
run('desktop-build-info',[npm,'run','build:info'],desktop)
run('desktop-main-build',[node,desktop/'node_modules/typescript/bin/tsc','-p','tsconfig.json'],desktop)
main_tests=sorted((desktop/'dist/electron').glob('*.test.js'))+sorted((desktop/'dist/electron/backend').glob('*.test.js'))
if main_tests:run('desktop-main-test',[node,'--test',*main_tests],desktop)
else:run('desktop-main-test-missing-output',[node,'-e','throw new Error("no compiled main tests")'],desktop)
for label,script in [('desktop-renderer-test','test'),('desktop-renderer-typecheck','typecheck'),('desktop-renderer-protocol','protocol:check'),('desktop-renderer-build','build')]:run(label,[npm,'run',script],renderer)
(out/'node-source-status.json').write_text(json.dumps({'head':head,'trackedChanges':subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=repo,text=True),'note':'all build outputs and node_modules are ignored; no product edits'},indent=2)+'\n')
raise SystemExit(1 if any(runs) else 0)
