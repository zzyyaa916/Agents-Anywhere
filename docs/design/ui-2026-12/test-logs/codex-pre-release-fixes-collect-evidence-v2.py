import hashlib,json,pathlib,platform,subprocess,datetime
base=pathlib.Path(__file__).resolve().parent
repo=base.parent/'ui-pr1-release-defects';out=repo/'docs/design/ui-2026-12/test-logs'
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()
accepted={'server-full-acceptance','connector-full-acceptance','web-suite','web-build','web-typecheck','web-protocol','usage-UTC','usage-Shanghai','usage-browser','usage-matrix-browser','preview-browser-v4','board-browser-v2','menus-browser','board-migration-special-final','reset-special','precision-original-repro','reset-boundaries','protocol-recovery-R3','web-ui-special','audit-final-v2','browser-bootstrap-v2'}
runs={}
redactions=json.loads((base/'redactions.json').read_text())
for path in sorted(base.glob('*.result.json')):
 m=json.loads(path.read_text())
 if 'log' not in m:continue
 label=path.name.removesuffix('.result.json');log=out/m['log']['path']
 if not log.exists():continue
 actual=hashlib.sha256(log.read_bytes()).hexdigest()
 if log.name in redactions:
  redaction=redactions[log.name]
  assert m['log']['sha256']==redaction['originalSHA256']
  assert actual==redaction['committedSHA256']
  m['originalLogMetadata']=dict(m['log'])
  m['log']={**m['log'],'sha256':actual,'bytes':len(log.read_bytes()),'capture':'explicitly redacted temporary setup-token only; original complete bytes kept privately outside Git'}
  m['redaction']=redaction
 else:assert actual==m['log']['sha256'],path
 m['acceptance']=label in accepted and m['exitCode']==0
 if label in {'server-full','server-full-final'}:m['disposition']='interrupted (-15); excluded from acceptance'
 elif label=='connector-full':m['disposition']='failed during concurrent shared-ACL-directory tests; excluded; serial full required'
 elif label=='web-full':m['disposition']='account-usage single file despite legacy label; actual full suite is web-suite'
 elif label=='ruff-touched':m['disposition']='four pre-existing lint findings, retained; not a green lint check'
 elif not m['acceptance']:m['disposition']='supporting/baseline/exploration; not final acceptance'
 args=m.get('command',[]);script_hashes={}
 for arg in args[1:]:
  if arg.endswith(('.py','.mjs')):
   candidate=pathlib.Path(m['cwd'])/arg
   if candidate.is_file():script_hashes[arg]=hashlib.sha256(candidate.read_bytes()).hexdigest()
 m['testScriptSHA256']=script_hashes
 if label.startswith('browser-bootstrap'):
  suffix='v2_' if label.endswith('-v2') else ''
  m['actualDatabase']='aa_release_bootstrap_'+suffix+'test'
  m['additionalEnvironment']={'AGENT_SERVER_DB_URL':'postgresql+asyncpg://defects_test@127.0.0.1:56444/'+m['actualDatabase'],'AGENT_SERVER_DB_NULL_POOL':'1','AGENT_SERVER_FILES_LOCAL_ROOT':'/var/tmp/aa-release-bootstrap'+('-v2' if suffix else '')+'-files','AA_RELEASE_BROWSER_AUTH_FILE':'/var/tmp/aa-release-review-bootstrap'+('-v2' if suffix else '')+'-credentials.json'}
 elif label=='usage-real-writers' or ('browser' in label and label!='menus-browser'):
  m['actualDatabase']='aa_release_browser_test'
  m['additionalEnvironment']={'AGENT_SERVER_DB_URL':'postgresql+asyncpg://defects_test@127.0.0.1:56444/aa_release_browser_test','AGENT_SERVER_DB_NULL_POOL':'1'}
 elif label=='menus-browser':m['actualDatabase']=None

 if label=='server-full-acceptance':
  assert not subprocess.check_output(['git','diff',m['sourceCommit'],head,'--','server'],cwd=repo,text=True)
  m['scopeEquivalence']='Complete server/ tree unchanged between run source and final harness; any captured dirty diff is connector-only test fixture isolation.'
 elif label in {'web-suite','web-build','web-typecheck','web-protocol','usage-UTC','usage-Shanghai','web-ui-special'}:
  assert not subprocess.check_output(['git','diff',m['sourceCommit'],head,'--','web-next'],cwd=repo,text=True)
  m['scopeEquivalence']='Complete web-next/ tree unchanged between run source and final harness.'
 elif label=='connector-full-acceptance':
  assert not subprocess.check_output(['git','diff',m['sourceCommit'],head,'--','connector'],cwd=repo,text=True)
  m['scopeEquivalence']='Complete connector/ tree matches final harness.'
 m['summaryLines']=[line for line in log.read_text(errors='replace').splitlines() if (' passed' in line or ' failed' in line or line.startswith('ℹ ') or 'ACTUAL_TIME_SAMPLE' in line or 'Compiled successfully' in line)][-18:]
 runs[label]=m
for label in accepted:
 assert label in runs and runs[label]['acceptance'],f'required final run missing or failed: {label}'
manifest='codex-pre-release-fixes-SHA256SUMS'
metadata={'takeoverRemote':'d3a9836b22b6884bc39b4d347aac2a66d7b6cb69','takeoverLocal':'f4ef9b6744af4b8c2dba3e771a06d8c64d67507c','finalProductCommit':'d041dc14f0f3ee31f959f826df99b39438a79b5c','finalTestHarnessCommit':head,'webBuildSource':'32e7040972c47e877e56f0bedb06ede0f275685f','productSourceEquality':{'web-next':'32e70409 == final product','server/agent_server':'32e70409 == final product'},'sourceTrees':{area:subprocess.check_output(['git','rev-parse',f'{head}:{area}'],cwd=repo,text=True).strip() for area in ['server','connector','web-next']},'node':'v24.21.0','yarn':'4.6.0','python':'3.12.16','pytest':'9.2.0','postgresql':'18.6','os':platform.platform(),'hostTimezone':'Etc/UTC','defaultTestTimezone':'Asia/Shanghai','browserTimezones':['UTC','Asia/Shanghai'],'cluster':{'inheritedFromInterruptedSameTask':True,'directory':'/dev/shm/aa-release-defects-pg','host':'127.0.0.1','port':56444,'auth':'local trust, no password','databases':{'aa_release_defects_test':'server full','aa_release_browser_test':'real HTTP/browser','aa_release_special_test':'board/migration and protocol/recovery/R3','aa_release_reset_test':'reset and precision supplemental','aa_release_bootstrap_test':'original bootstrap helper validation','aa_release_bootstrap_v2_test':'credential-banner-suppressed bootstrap helper validation'},'note':'Runner also exports a TEST_DB_URL to non-PG commands; actual browser DB uses AGENT_SERVER_DB_URL/explicit script. Menu geometry intercepts API and does not use PG.'},'runs':runs,'cleanup':json.loads((base/'cleanup.result.json').read_text()),'limitations':['R1 new completion producer/protocol/persistence not approved; not implemented.','No real old 2.8.0 desktop/mobile client connection acceptance.','D4 browser geometry uses declared local filesystem route fixture; not live Connector file RPC acceptance.','Four inherited ruff findings remain; baseline and final original outputs retained.','Intermediate failures and aborted logs are not acceptance.'],'frozenSHA256':'01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7','manifest':manifest,'generatedAtUTC':datetime.datetime.now(datetime.UTC).isoformat()}
(out/'codex-pre-release-fixes-environment.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2)+'\n')
changed=subprocess.check_output(['git','diff','--name-only','d3a9836b','HEAD'],cwd=repo,text=True).splitlines()
new=subprocess.check_output(['git','ls-files','--others','--exclude-standard','docs/design/ui-2026-12','docs/api'],cwd=repo,text=True).splitlines()
files=set(changed+new);files.add(str((out/manifest).relative_to(repo)));files.add(str((out/'codex-pre-release-fixes-files.txt').relative_to(repo)))
(out/'codex-pre-release-fixes-files.txt').write_text('\n'.join(sorted(files))+'\n')
evidence=sorted([p for p in out.iterdir() if p.is_file() and p.name.startswith(('codex-pre-release-fixes-','codex-d1-d4-')) and p.name!=manifest])
evidence += [repo/'docs/design/ui-2026-12'/name for name in ['pr1-pre-release-fixes-report.md','pr1-pre-release-r1-proposal.md','pr1-pre-release-r3-exception.md']]
(out/manifest).write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+str(p.relative_to(out) if p.is_relative_to(out) else pathlib.Path('..')/p.name)+'\n' for p in evidence))
print('Final metadata collected:',len(runs),'runs;',len(evidence),'hashed artifacts')
