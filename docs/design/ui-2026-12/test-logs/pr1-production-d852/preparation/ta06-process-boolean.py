import pathlib,json
found=[]
for p in pathlib.Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  a=(p/'cmdline').read_bytes().split(b'\0')
  if b'agent_server.main' not in a:continue
  e=dict(x.decode().split('=',1) for x in (p/'environ').read_bytes().split(b'\0') if b'=' in x)
  v=e.get('AGENT_SERVER_SECRET','')
  found.append({'PID':int(p.name),'source':'actual Server /proc/PID/environ; signing code uses os.environ','exists':bool(v),'min32':len(v.strip())>=32,'notPublicDefault':v.strip() not in {'agent-server-dev-secret','change-me-before-production','change-me-too'},'insecureFlagOff':e.get('AGENT_SERVER_INSECURE_DEV_SECRET')!='1'})
 except (FileNotFoundError,ProcessLookupError,PermissionError):pass
assert found,'Server process not identified'
assert all(all(x[k] for k in ['exists','min32','notPublicDefault','insecureFlagOff']) for x in found),'unsafe'
print(json.dumps({'SAFE':True,'processes':found}))
