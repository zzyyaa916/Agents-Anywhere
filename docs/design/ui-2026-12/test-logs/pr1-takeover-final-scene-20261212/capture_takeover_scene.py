from pathlib import Path
import os,subprocess,json,hashlib,datetime,shutil
base=Path(__file__).resolve().parent;private=base/'windows-link-private';stamp=datetime.datetime.now(datetime.UTC).strftime('%Y%m%dT%H%M%SZ');dest=private/'snapshots'/('takeover-'+stamp);dest.mkdir(mode=0o700)
manifest={}
for name in ['server.private.log','postgres.private.log','redis.private.log','state.json']:
 raw=(private/name).read_bytes();fd=os.open(dest/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,'wb') as f:f.write(raw)
 manifest[name]={'bytes':len(raw),'SHA256':hashlib.sha256(raw).hexdigest()}
commands={'process':['ps','-p','1925740,1925655','-o','pid,ppid,user,stat,pcpu,pmem,etime,nlwp,wchan:25,comm'],'threads':['ps','-T','-p','1925740','-o','pid,tid,stat,wchan:30,comm'],'sockets':['ss','-tnp'],'memory':['cat','/proc/meminfo'],'pressure':['cat','/proc/pressure/memory'],'disk':['df','-h','/','/tmp']}
for name,args in commands.items():
 p=subprocess.run(args,capture_output=True,text=True);(dest/(name+'.log')).write_text(p.stdout+p.stderr)
for name in ['status','cgroup','wchan','schedstat']:
 try:(dest/('proc-'+name+'.log')).write_bytes(Path('/proc/1925740',name).read_bytes())
 except OSError as e:(dest/('proc-'+name+'.log')).write_text(str(e))
cg=next(l[3:] for l in Path('/proc/1925740/cgroup').read_text().splitlines() if l.startswith('0::'))
for name in ['cgroup.events','cgroup.freeze','memory.events','memory.current','memory.max','cpu.stat','pids.current']:
 try:(dest/('cgroup-'+name+'.log')).write_bytes((Path('/sys/fs/cgroup')/cg.lstrip('/')/name).read_bytes())
 except OSError as e:(dest/('cgroup-'+name+'.log')).write_text(str(e))
(dest/'capture-meta.json').write_text(json.dumps({'timeUTC':datetime.datetime.now(datetime.UTC).isoformat(),'sourceHEAD':'175a87ea1213d1a3d9dfd82a5e524c3f2c7df1b9','logs':manifest,'privateSnapshot':str(dest),'noProcessRestarted':True},indent=2)+'\n')
(base/'latest-takeover-snapshot.path').write_text(str(dest)+'\n');print('Private scene preserved:',dest)
