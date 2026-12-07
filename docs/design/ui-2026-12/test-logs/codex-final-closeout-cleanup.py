import json,os,pathlib,psutil,subprocess
base=pathlib.Path(__file__).resolve().parent;d=json.loads((base/'environment.json').read_text());repo=pathlib.Path(d['repo']).resolve();registered=[];failures=[]
for label,key,port in [('web','webPid',18877),('server','serverPid',18876)]:
 try:
  parent=psutil.Process(d[key]);assert pathlib.Path(parent.cwd()).resolve()in {repo,repo/'web-next'}
  expected=str(port);assert expected in parent.cmdline()
  owned=[*parent.children(recursive=True),parent]
  rows=[(p.pid,p.create_time(),p.exe())for p in owned];registered.extend(rows)
  for pid,created,exe in rows:
   try:
    p=psutil.Process(pid);assert p.create_time()==created and p.exe()==exe;p.terminate()
   except psutil.NoSuchProcess:pass
  gone,alive=psutil.wait_procs(owned,timeout=10)
  for p in alive:
   row=next(row for row in rows if row[0]==p.pid);assert p.create_time()==row[1] and p.exe()==row[2];p.kill()
  psutil.wait_procs(alive,timeout=10)
 except psutil.NoSuchProcess:pass
 except Exception as error:failures.append({'role':label,'errorType':type(error).__name__})
assert pathlib.Path(d['data']).resolve()==base/'pg'
env={'PATH':'/usr/bin:/bin','HOME':str(base/'home'),'LD_LIBRARY_PATH':d['libs'],'LANG':'C.UTF-8'}
r=subprocess.run([d['pg']+'/pg_ctl','-D',d['data'],'-m','fast','stop'],env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
(base/'cleanup-pg.log').write_bytes(r.stdout)
if r.returncode:failures.append({'role':'own PostgreSQL','exitCode':r.returncode})
remaining=[]
for pid,created,exe in registered:
 try:
  p=psutil.Process(pid)
  if p.create_time()==created and p.status()!=psutil.STATUS_ZOMBIE:remaining.append(pid)
 except psutil.NoSuchProcess:pass
result={'registered':registered,'failures':failures,'remaining':remaining,'pgStopped':r.returncode==0,'restored':not failures and not remaining and r.returncode==0,'preserved':'raw evidence and task database files only; no production services touched'}
(base/'cleanup.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result));assert result['restored']
