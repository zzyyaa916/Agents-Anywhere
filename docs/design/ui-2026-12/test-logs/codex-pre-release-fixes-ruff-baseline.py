"""Compare inherited lint findings without editing historical source."""
import subprocess,sys
for path in ['connector/connector/runtimes/codex/usage.py','connector/connector/runtimes/codex/usage_protocol.py']:
 source=subprocess.check_output(['git','show','d3a9836b:'+path])
 result=subprocess.run([sys.executable,'-m','ruff','check','--stdin-filename',path,'-'],input=source,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 print('BASELINE',path,'exit',result.returncode,flush=True)
 print(result.stdout.decode(),flush=True)
