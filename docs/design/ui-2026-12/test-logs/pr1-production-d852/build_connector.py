import pathlib,subprocess,tarfile,io,hashlib,json,os
root=pathlib.Path(__file__).resolve().parent.parent
stage=root/'.ui-pr1-production-d852/private/wheel-source'
stage.mkdir(exist_ok=False)
raw=subprocess.check_output(['git','-C',str(root/'ui-pr1-msg002'),'archive','d8520cd83d68f2de2b3bcb85659647daa03f9510','connector'])
with tarfile.open(fileobj=io.BytesIO(raw)) as t:t.extractall(stage,filter='data')
r=subprocess.run([str(root/'.ui-pr0-tools/venv/bin/python'),'-m','hatchling','build','-t','wheel'],cwd=stage/'connector',capture_output=True,text=True)
(root/'.ui-pr1-production-d852/private/connector-build.log').write_text(r.stdout+r.stderr)
assert r.returncode==0,'wheel failed; original log retained'
p=next((stage/'connector/dist').glob('*.whl'))
print(json.dumps({'wheel':str(p),'bytes':p.stat().st_size,'SHA256':hashlib.sha256(p.read_bytes()).hexdigest(),'exitCode':r.returncode,'HEAD':'d8520cd83d68f2de2b3bcb85659647daa03f9510'}))
