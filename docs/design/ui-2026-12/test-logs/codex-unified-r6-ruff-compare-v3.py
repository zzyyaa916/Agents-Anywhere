import pathlib,subprocess,tarfile,io,json,os
from collections import Counter
repo=pathlib.Path(__file__).resolve().parents[4];base=repo.parent/'.ui-unified-r6-tools';folder=repo/'docs/design/ui-2026-12/test-logs';before=base/'ruff-baseline-src';before.mkdir(exist_ok=True)
data=subprocess.check_output(['git','archive','c4acdbcc35816b6a9304724a6f6a6a006910e85e','server/','connector/'],cwd=repo)
with tarfile.open(fileobj=io.BytesIO(data))as t:t.extractall(before,filter='data')
ruff=str(base.parent/'.ui-pr0-tools/venv/bin/ruff');result={}
for project,args in [('server',['.','--exclude','.venv']),('connector',['connector','tests'])]:
 modes={}
 for mode,root in [('baseline',before),('current',repo)]:
  p=subprocess.run([ruff,'check',*args,'--output-format','json'],cwd=root/project,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
  log=folder/f'codex-unified-r6-final-ruff-{project}-{mode}.json';log.write_bytes(p.stdout);(folder/f'codex-unified-r6-final-ruff-{project}-{mode}.stderr.log').write_bytes(p.stderr)
  rows=json.loads(p.stdout);modes[mode]={'exitCode':p.returncode,'count':len(rows),'findings':Counter((os.path.relpath(r['filename'],root/project),r['code'],r['message'],pathlib.Path(r['filename']).read_text().splitlines()[r['location']['row']-1].strip())for r in rows)}
 new=modes['current']['findings']-modes['baseline']['findings'];removed=modes['baseline']['findings']-modes['current']['findings']
 result[project]={'baselineExitCode':modes['baseline']['exitCode'],'currentExitCode':modes['current']['exitCode'],'baselineCount':modes['baseline']['count'],'currentCount':modes['current']['count'],'newFindings':sorted(new.elements()),'resolvedFindingSignatures':sorted(removed.elements()),'baselineSource':'c4acdbcc35816b6a9304724a6f6a6a006910e85e','currentSource':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),'commands':{'baseline':[ruff,'check',*args,'--output-format','json'],'current':[ruff,'check',*args,'--output-format','json']},'projectCwd':str(repo/project)}
 p=subprocess.run([ruff,'check','--show-settings',('tests/test_auto_reset_settings.py'if project=='server'else'tests/test_codex_account_activity.py')],cwd=repo/project,stdout=subprocess.PIPE,stderr=subprocess.STDOUT);(folder/f'codex-unified-r6-final-ruff-{project}-resolved-settings.txt').write_bytes(p.stdout)
(folder/'codex-unified-r6-final-ruff-comparison.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
assert all(not r['newFindings']for r in result.values())
