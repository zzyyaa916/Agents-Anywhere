"""Archive existing evidence, preserve private originals, publish explicit derivatives."""
from pathlib import Path
import datetime, hashlib, json, re, shutil, subprocess

root = Path(__file__).resolve().parent.parent
tools = root / '.ui-pr1-msg002-tools'
repo = root / 'ui-pr1-msg002'
audit = root / 'ui-pr1-final-codex-takeover'
docs = audit / 'docs/design/ui-2026-12'
out = docs / 'test-logs/pr1-msg002'
oldout = docs / 'test-logs/pr1-final-regression-de0'
private = tools / 'private/original-evidence'
private.mkdir(mode=0o700, exist_ok=True)
private.chmod(0o700)
sha = lambda b: hashlib.sha256(b).hexdigest()
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo, text=True).strip()
assert head == 'd8520cd83d68f2de2b3bcb85659647daa03f9510'
full = json.loads((out / 'server-full-d8520cd8.json').read_text())
assert full['head'] == head and full['exitCode'] in [0, 1]
assert 'KeyboardInterrupt' not in (out / 'server-full-d8520cd8.log').read_text()
env_retest = json.loads((out / 'connector-enospc-retest-d8520cd8.json').read_text())
assert env_retest['exitCode'] == 0
web = json.loads((out / 'web-final-build-retry-d8520cd8.json').read_text())
assert web['head'] == head and web['exitCode'] == 0
web_environment = json.loads((out / 'web-candidate-environment.json').read_text())
assert web_environment['webBuildHEAD'] == head and all(x['status'] == 200 for x in web_environment['HTTP'])
for name in ['initial-final-d8520cd8', 'process-release-d8520cd8', 'dual-initial-release-d8520cd8']:
    meta = json.loads((out / (name + '.json')).read_text())
    assert meta['head'] == head and meta['exitCode'] == 0, name

secrets = []
def values(v, key=''):
    if isinstance(v, dict):
        for k, x in v.items():
            values(x, k)
    elif isinstance(v, list):
        for x in v:
            values(x, key)
    elif isinstance(v, str) and len(v) >= 8 and any(s in key.lower() for s in ['password', 'secret', 'token', 'api_key', 'apikey', 'private_key', 'credential']):
        secrets.append(v)

state = json.loads((root / '.ui-pr1-takeover-tools/windows-link-private/state.json').read_text())
for p in [Path(state['candidateEnvironment']), root / '.ui-pr1-takeover-tools/windows-dsh-handoff/test-server-account.json']:
    values(json.loads(p.read_text()))

def redact(raw):
    text = raw.decode(errors='replace')
    for value in sorted(set(secrets), key=len, reverse=True):
        text = text.replace(value, '[REDACTED-PRIVATE-CREDENTIAL]')
    text = re.sub(r'(?i)(setup-token\s*[:=]\s*)[^\s\x1b]+', r'\1[REDACTED-TEST-TOKEN]', text)
    text = re.sub(r'\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b', '[REDACTED-JWT]', text)
    text = re.sub(r'\bwst_[A-Za-z0-9_-]{20,}', '[REDACTED-WS-TICKET]', text)
    text = re.sub(r'(?i)("(?:access[_-]?token|refresh[_-]?token|connector[_-]?token|session[_-]?token|authorization|password|secret)"\s*:\s*")[^"\r\n]*(")',
                  r'\1[REDACTED-AUTH-VALUE]\2', text)
    return text.encode()

provenance = []
metadata_provenance = []
for folder, group in [(oldout, 'de0'), (out, 'msg002')]:
    for p in sorted(folder.glob('*.json')):
        saved = private / group / 'original-metadata' / p.name
        saved.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not saved.exists():
            saved.write_bytes(p.read_bytes())
            saved.chmod(0o600)
        metadata_provenance.append(dict(file=str(p.relative_to(audit)), privateOriginal=str(saved),
                                        originalSHA256=sha(saved.read_bytes())))
def publish_log(source, dest, group):
    raw = source.read_bytes()
    saved = private / group / dest.relative_to(out if dest.is_relative_to(out) else oldout)
    saved.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not saved.exists():
        saved.write_bytes(raw)
        saved.chmod(0o600)
    else:
        raw = saved.read_bytes()
    clean = redact(raw)
    changed = clean != raw
    if changed:
        clean = b'[REDACTED DERIVATIVE: credentials/encoding normalized; exact private original retained. See evidence-provenance.json.]\n' + clean
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(clean)
    entry = dict(source=str(source), privateOriginal=str(saved), originalSHA256=sha(raw),
                 published=str(dest.relative_to(audit)), publishedSHA256=sha(clean),
                 kind='explicit redacted derivative' if changed else 'byte-identical original copy')
    provenance.append(entry)
    meta = dest.with_suffix('.json')
    if meta.exists():
        v = json.loads(meta.read_text())
        if isinstance(v, dict) and 'SHA256' in v:
            v['rawOriginalSHA256'] = v.pop('SHA256')
            v['publishedLogSHA256'] = sha(clean)
            v['publishedLogKind'] = entry['kind']
            meta.write_text(json.dumps(v, indent=2) + '\n')

# Original completed/failed test outputs; never delete failures or overwrite private bytes.
for folder, name in [(oldout, 'de0'), (out, 'msg002')]:
    for p in sorted(folder.glob('*.log')):
        publish_log(p, p, name)

# Received Windows evidence keeps provider-original hashes even if publication needs redaction.
inbox = root / '.ui-pr1-takeover-tools/windows-evidence-inbox/20261213T082900'
for p in sorted(inbox.iterdir()):
    if p.is_file():
        publish_log(p, out / 'windows-delivered' / p.name, 'windows-delivered')
prior_audit = root / '.ui-pr1-takeover-tools/windows-evidence-inbox/20261212T161500/PR1-DSH-independent-audit-de0.md'
assert sha(prior_audit.read_bytes()) == 'b5b0662a9bd28ded50eba8a6a6875afbc81b7841db57ab82498093ba3b97c492'
publish_log(prior_audit, out / 'prior-independent-audit' / prior_audit.name, 'prior-audit')

for base, prefix in [(tools / 'private', 'msg002'), (root / '.ui-pr1-final-regression-tools/private', 'de0')]:
    for p in sorted(base.rglob('*.log')):
        if 'original-evidence' in p.parts:
            continue
        publish_log(p, out / 'application-logs' / prefix / p.relative_to(base), 'applications')
    for p in sorted(base.rglob('receipt.json')):
        dest = out / 'probe-receipts' / prefix / p.relative_to(base)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(p.read_bytes())

# Only known own Guard receipts, not other executors' logs.
guard_ids = ['20261213T005849-3639129-11351', '20261213T005939-3642578-4088',
 '20261213T010013-3645790-27370', '20261213T010203-3648595-21097',
 '20261213T011103-3675585-29193', '20261213T011239-3681185-27695',
 '20261213T011422-3684091-1776', '20261213T012124-3707139-15216',
 '20261213T012253-3713531-29194', '20261213T012559-3721526-9283',
 '20261213T012813-3727013-27733', '20261213T012905-3728616-21283',
 '20261213T012949-3729831-13817', '20261213T013540-3758527-23433',
 '20261213T013801-3762758-8765', '20261213T014846-3826506-21622',
 '20261213T020459-3933804-15927', '20261213T020953-3947226-26855']
guard_access = []
for job in guard_ids:
    p = Path('/var/log/aa-task') / (job + '.log')
    try:
        publish_log(p, out / 'guard' / p.name, 'guard')
        guard_access.append(dict(jobId=job, originalReadable=True))
    except PermissionError:
        guard_access.append(dict(jobId=job, originalReadable=False, path=str(p),
                                 originalSHA256=None, error='PermissionError; no permission or system changes attempted'))
(out / 'guard-original-access.json').write_text(json.dumps({
    'records': guard_access,
    'gap': 'System-owned Guard originals are not readable by this account. Actual child test logs are preserved separately.',
    'minimumCoordination': 'Export only these known own job logs read-only through existing authorized operations; no chmod, SSH policy, or resource-governance changes.',
}, indent=2) + '\n')

for base, name in [(tools, 'msg002'), (root / '.ui-pr1-final-regression-tools', 'de0')]:
    for p in sorted(base.glob('*.py')):
        dest = out / 'scripts' / name / p.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, dest)
for name in ['test_initial_message_receipts.py', 'test_client_message_dispatch.py', 'test_client_message_dispatch_recovery.py']:
    shutil.copyfile(repo / 'server/tests' / name, out / (name.removesuffix('.py') + '.d8520cd8.py'))

(out / 'evidence-provenance.json').write_text(json.dumps({
    'snapshotUTC': datetime.datetime.now(datetime.UTC).isoformat(), 'files': provenance,
    'metadataOriginals': metadata_provenance,
    'scope': 'Original test logs retained privately; application logs are point-in-time snapshots. Received excerpts are not complete source logs.',
    'historicalScriptLimit': 'Some historical scratch runner/helper paths were reused before per-run source snapshots; current final scripts are not represented as original earlier script bytes. Use recorded HEAD and command. Uncommitted draft runs are not fixed-candidate results.',
}, indent=2) + '\n')
bad = []
for p in [*out.rglob('*'), *oldout.rglob('*')]:
    if p.is_file() and any(s.encode() in p.read_bytes() for s in secrets):
        bad.append(str(p.relative_to(audit)))
assert not bad, 'Credential scan failed filenames: ' + ','.join(bad)
assert not subprocess.check_output(['git', 'status', '--porcelain', '--untracked-files=no'], cwd=repo)
remote = subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/feat/pr1-final-integrated'], cwd=repo, text=True).split()[0]
assert remote == head, 'Push and independently verify fixed product HEAD before sealing handoff'
proof = json.loads((out / 'source-proof-final.json').read_text())
(out / 'seal-check.json').write_text(json.dumps({
    'productHEAD': head, 'verifiedRemoteHEAD': remote, 'productTrackedWorktreeClean': True,
    'designSHA256': proof['frozenDesignSHA256'], 'publishedCredentialScan': 'PASS',
    'schema': 'v2_76; no new or changed migrations', 'live56641HEAD': state['sourceHEAD'],
    'live56641StaticWeb': True, 'webBuildHEAD': head, 'newCandidateBackendDeployed': False,
    'reviewStatus': 'PENDING DSH TARGETED INDEPENDENT REVIEW', 'recommendation': 'NO-GO pending required gates',
}, indent=2) + '\n')
for folder in [oldout, out]:
    files = sorted(p for p in folder.rglob('*') if p.is_file() and p != folder / 'SHA256SUMS')
    (folder / 'SHA256SUMS').write_text(''.join(sha(p.read_bytes()) + '  ' + str(p.relative_to(folder)) + '\n' for p in files))
print('Evidence sealed with private originals, published derivatives, source/remote/design checks and SHA256 manifests.')
