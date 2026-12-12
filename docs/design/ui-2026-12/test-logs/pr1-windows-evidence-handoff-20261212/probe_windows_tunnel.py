from pathlib import Path
import subprocess,time,json,urllib.request,datetime
root=Path(__file__).resolve().parent.parent;r=root/'ui-pr1-final-codex-takeover';out=r/'docs/design/ui-2026-12/test-logs/pr1-windows-evidence-handoff-20261212'
cmd=['ai-ssh','arm','-N','-T','-o','BatchMode=yes','-o','ExitOnForwardFailure=yes','-o','StrictHostKeyChecking=yes','-L','127.0.0.1:56642:127.0.0.1:56641']
with (out/'ssh-tunnel-probe-retry.stderr.log').open('xb') as log:
 p=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT)
 try:
  for _ in range(40):
   assert p.poll() is None,'Tunnel process exited; see log'
   try:
    with urllib.request.urlopen('http://127.0.0.1:56642/api/v2/auth/config',timeout=2) as response:
     body=json.load(response);assert response.status==200;assert body['needsBootstrap'] is False
     result={'command':cmd,'timeUTC':datetime.datetime.now(datetime.UTC).isoformat(),'sourceHEAD':'175a87ea1213d1a3d9dfd82a5e524c3f2c7df1b9','TZ':'Asia/Shanghai','httpStatus':response.status,'needsBootstrap':body['needsBootstrap'],'identity':'ai-codex UID-bound ai-ssh only','scope':'SSH forwarding readiness, not Windows execution or regression rerun'}
     break
   except OSError:time.sleep(.2)
  else:raise RuntimeError('Tunnel readiness timeout')
 finally:
  if p.poll() is None:p.terminate()
  p.wait(timeout=10)
 result['probeExitCode']=0;result['sshCleanupExitCode']=p.returncode
 (out/'ssh-tunnel-probe.json').write_text(json.dumps(result,indent=2)+'\n')
print('Own-identity SSH forward auth/config=200; temporary tunnel closed.')
for name,c in {'listeners':['ss','-ltn'],'credential-file-acl':['getfacl','-cp',str(root/'.ui-pr1-takeover-tools/windows-dsh-handoff/test-server-account.json')],'credential-directory-acl':['getfacl','-cp',str(root/'.ui-pr1-takeover-tools/windows-dsh-handoff')]}.items():
 q=subprocess.run(c,capture_output=True,text=True);(out/(name+'.log')).write_text(q.stdout+q.stderr);assert q.returncode==0
