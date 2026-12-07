import json,pathlib,psutil,socket
b=pathlib.Path(__file__).resolve().parent;d=json.loads((b/'environment.json').read_text());p=psutil.Process(d['webPid']);created=p.create_time();exe=p.exe()
assert created==1796621571.04
assert pathlib.Path(p.cwd()).resolve()==pathlib.Path(d['repo'])/'web-next'
assert p.name()=='next-server (v16.5.0)'
assert any(c.laddr.port==18877 and c.status==psutil.CONN_LISTEN for c in p.net_connections())
assert p.create_time()==created and p.exe()==exe
p.terminate()
try:p.wait(10)
except psutil.TimeoutExpired:
 assert p.create_time()==created and p.exe()==exe;p.kill();p.wait(10)
ports={}
for port in (18876,18877,56469):
 with socket.socket()as s:ports[str(port)]=s.connect_ex(('127.0.0.1',port))!=0
result={'priorCleanup':'cleanup.json retained as failed','registeredWebPid':p.pid,'createTime':created,'portsClosed':ports,'restored':all(ports.values()),'processIdentity':'exact recorded PID, start time, executable, owned cwd and listener; next changes process title so port absent from argv'}
(b/'cleanup-confirm.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result));assert result['restored']
