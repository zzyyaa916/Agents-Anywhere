import datetime,hashlib,importlib.metadata,json,os,pathlib,platform,re,subprocess
base=pathlib.Path(__file__).resolve().parent;repo=base.parent/'ui-pr1-release-defects';out=repo/'docs/design/ui-2026-12/test-logs'
runs={}
for p in sorted(base.glob('*.json')):
 try:m=json.loads(p.read_text())
 except (ValueError,OSError):continue
 if not isinstance(m,dict) or 'command' not in m or 'log' not in m:continue
 name=p.stem;log=out/m['log'];assert log.is_file()
 assert hashlib.sha256(log.read_bytes()).hexdigest()==m['sha256'],name
 text=log.read_text();m['rawSummaryLines']=[line for line in text.splitlines() if re.search(r'\b\d+ passed\b|ℹ (?:tests|pass|fail|skipped|cancelled|todo|duration_ms) ',line)][-10:]
 if m['cwd'].endswith('/web-next') or '/connector'==m['cwd'][-10:] or 'ruff' in m['command'] or 'menus' in name:
  m['sharedRunnerConfiguredDatabase']=m.get('database');m['database']=None;m['databaseUsage']='not used by this command (Web/Connector/static check/fixture menu); shared configuration is not a PG integration claim'
 elif 'browser' in name or 'preview' in name or 'sliders' in name or 'http-internals' in name or 'draft-race' in name:
  if 'menus' not in name:
   m['database']='aa_final_browser_test';m['databaseUsage']='browser configuration/state uses real PG; substitutions separately disclosed'
 m['acceptanceScope']='historical/interim run, not final acceptance' if name.startswith('interim-') else 'current implemented scope only; R1 remains unimplemented pending storage approval'
 m['expectedExitCode']=1 if name=='interim-preview-negative' else 0
 if name.startswith('interim-'):m['metadataLimitations']='Provisional worktree/launcher versions; retained for debugging, not used to prove final scope'
 runs[name]=m
versions={'python':platform.python_version(),'pytest':importlib.metadata.version('pytest'),'ruff':importlib.metadata.version('ruff'),'playwright':importlib.metadata.version('playwright'),'node':subprocess.check_output(['/opt/node24/bin/node','--version'],text=True).strip(),'next':json.loads((repo/'web-next/node_modules/next/package.json').read_text())['version']}
env={**os.environ,'PATH':'/opt/node24/bin:'+os.environ['PATH']}
versions['yarn']=subprocess.check_output(['/opt/node24/bin/corepack','yarn','--version'],cwd=repo/'web-next',env=env,text=True).strip()
pg='/tmp/aa280-verify.xuusHF/pkg/usr/lib/postgresql/18/bin/postgres'
env['LD_LIBRARY_PATH']=str(base.parent/'.ui-pr0-tools/pg-libs')+':'+str(base.parent/'.ui-pr0-tools/venv/lib/python3.12/site-packages/psycopg_binary.libs')+':/tmp/aa280-verify.xuusHF/pkg/usr/lib/aarch64-linux-gnu'
versions['postgresql']=subprocess.check_output([pg,'--version'],env=env,text=True).strip()
result={'takeoverRemote':'75daca22afbd47c958e8fc73a27041fb821395a7','sliderBranchRemote':'72571b5631fa71dac719186a215a975e224d812a','sliderMerge':'852b6b04707dd2ee81ad345659141d65fca8bb39','latestProductCommit':'cfe8234b93e6d7d678c3949d6f3cbaf42440a35e','backendProductCommit':'3b5f9cb141a86887e0f4cc796c0a7696728b7e5c','pgConnectorHarness':'538fa89bda490299602e2fd237e31b24dbaec48f','R1':'definition accepted; storage/migration not approved; not implemented; no v2_73','scope':'stage delivery only; not a unified R1 acceptance or release signoff','versions':versions,'os':platform.platform(),'timezone':'Asia/Shanghai except explicitly UTC runs','cluster':{'directory':'/dev/shm/aa-pre-release-final-pg','port':56445,'databases':['aa_final_test','aa_final_browser_test','aa_final_migrations_test'],'cleanup':'codex-pre-release-final-cleanup.json'},'runs':runs,'substitutions':{'sliders':'real Server/PG preferences; synthetic credit inventory; one injected failed PATCH/delayed real response','preview':'real browser; local directory substitutes Connector fs/list/readText','menus':'isolated design fixture only','nativeCredits':'fake upstream transport/card/account; real PG integration gates; no real card consumed'},'legacyClient':'APK file found, no adb/emulator runtime; actual 2.8 desktop/mobile connection not verified','independentReview':'Claude for Codex backend/Connector/scripts; codex-auto-reset-settings.tsx jointly authored, needs another non-author AI','cleanup':json.loads((out/'codex-pre-release-final-cleanup.json').read_text()),'historyProtection':'417 baseline files byte-identical, 411 historical manifest entries verified; frozen SHA unchanged','generatedAtUTC':datetime.datetime.now(datetime.UTC).isoformat()}
(out/'codex-pre-release-final-environment.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print('Registered completed runs:',len(runs),'all log hashes verified')
