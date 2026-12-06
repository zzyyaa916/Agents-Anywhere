"""Stop only this round's verified processes and delete its isolated test data."""
import datetime,json,os,pathlib,shutil,signal,subprocess,time
import psutil
repo=pathlib.Path(__file__).resolve().parents[4]
private=repo.parent/'.ui-unified-r6-tools'
report={'startedAtUTC':datetime.datetime.now(datetime.UTC).isoformat(),'processes':[],'removed':[]}
for name,port in [('connector',None),('web',18777),('server',18776)]:
 f=private/(name+'.pid');pid=int(f.read_text())
 try:p=psutil.Process(pid)
 except psutil.NoSuchProcess:
  report['processes'].append({'name':name,'pid':pid,'alreadyExited':True});continue
 assert p.uids().real==os.getuid() and os.getpgid(pid)==pid
 assert p.create_time()<=f.stat().st_mtime+2
 assert p.cwd()==str(repo/('web-next' if name=='web' else ''))
 if port:assert any(c.status=='LISTEN' and c.laddr.port==port for c in p.net_connections())
 else:assert 'connector' in ' '.join(p.cmdline()).lower()
 os.killpg(pid,signal.SIGTERM)
 try:p.wait(timeout=15)
 except psutil.TimeoutExpired:raise RuntimeError('Own service did not exit; refusing broad kill')
 report['processes'].append({'name':name,'pid':pid,'stopped':True})
pg=pathlib.Path('/tmp/aa280-verify.xuusHF/pkg/usr/lib/postgresql/18/bin/pg_ctl')
cluster=pathlib.Path('/dev/shm/aa-unified-r6-pg')
assert cluster.is_dir() and cluster.stat().st_uid==os.getuid()
r=subprocess.run([str(pg),'-D',str(cluster),'stop','-m','fast','-w','-t','15'],capture_output=True,text=True)
report['postgres']={'exitCode':r.returncode,'output':r.stdout+r.stderr};assert r.returncode==0
shutil.rmtree(cluster);report['removed'].append(str(cluster))
for name in ['credentials.json','account-b.json','connector.json','server-signing-key']:
 f=private/name
 if f.exists():assert f.is_file() and not f.is_symlink();f.unlink();report['removed'].append(str(f))
for name in ['connector-home','server-home','connector-project','unauthorized-fixture','uploads','redis-data']:
 p=private/name
 if p.exists():assert p.is_dir() and not p.is_symlink();shutil.rmtree(p);report['removed'].append(str(p))
p=pathlib.Path('/var/tmp/aa-unified-r6-tests')
if p.exists():assert p.is_dir() and p.stat().st_uid==os.getuid();shutil.rmtree(p);report['removed'].append(str(p))
listeners=[]
for c in psutil.net_connections(kind='tcp'):
 if c.status=='LISTEN' and c.laddr.port in {18776,18777,56447,56448}:listeners.append(c.laddr.port)
assert not listeners,listeners
report.update(finishedAtUTC=datetime.datetime.now(datetime.UTC).isoformat(),remainingRoundListeners=listeners,retained='Private original logs/source evidence only; no credential files or active test DB. Other projects/worktrees and /var/tmp/aa-review-* untouched.')
out=pathlib.Path(__file__).with_name('codex-unified-r6-cleanup.json');out.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
