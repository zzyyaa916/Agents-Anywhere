"""Rebuild exact candidate Web; preserve old export, update assets without restarting API."""
import atexit, datetime, hashlib, httpx, json, os, pathlib, re, shutil, subprocess, tarfile

base = pathlib.Path(__file__).resolve().parent
root = base.parent
repo = root / 'ui-pr1-msg002'
web = repo / 'web-next'
out = root / 'ui-pr1-final-codex-takeover/docs/design/ui-2026-12/test-logs/pr1-msg002'
private = base / 'private'
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo, text=True).strip()
assert head == 'd8520cd83d68f2de2b3bcb85659647daa03f9510'
cache = root / 'ui-pr1-final-codex/web-next/node_modules'
assert cache.stat().st_uid == os.getuid()
source = json.loads((cache.parent / 'package.json').read_text())
target = json.loads((web / 'package.json').read_text())
assert source['dependencies'] == target['dependencies'] and source['devDependencies'] == target['devDependencies']
modules = web / 'node_modules'
if modules.exists():
    assert modules.is_symlink() and modules.resolve() == cache.resolve()
    modules.unlink()
copy = subprocess.run(['cp', '-a', '--reflink=auto', str(cache), str(modules)], check=True)
print('Own identical-manifest dependency copy exit=' + str(copy.returncode), flush=True)
def restore_cache_reference():
    assert modules.is_dir() and not modules.is_symlink() and modules.stat().st_uid == os.getuid()
    shutil.rmtree(modules)
    modules.symlink_to(cache, target_is_directory=True)
atexit.register(restore_cache_reference)
env = dict(os.environ, PATH='/opt/node24/bin:/usr/local/bin:/usr/bin:/bin', TZ='Asia/Shanghai',
           NEXT_OUTPUT='export', NEXT_TELEMETRY_DISABLED='1', TMPDIR='/var/lib/ai-agents/codex/tmp/pr1-final28dd')
command = ['/opt/node24/bin/npm', 'run', 'build']
start = datetime.datetime.now(datetime.UTC).isoformat()
log = out / 'web-final-build-retry-d8520cd8.log'
with log.open('xb') as f:
    result = subprocess.run(command, cwd=web, env=env, stdout=f, stderr=subprocess.STDOUT)
meta = dict(head=head, command=command, cwd=str(web), startedUTC=start, finishedUTC=datetime.datetime.now(datetime.UTC).isoformat(),
            exitCode=result.returncode, node=subprocess.check_output(['/opt/node24/bin/node', '--version'], text=True).strip(),
            python=subprocess.check_output([root / '.ui-pr0-tools/venv/bin/python', '--version'], text=True).strip(),
            TZ='Asia/Shanghai', NEXT_OUTPUT='export', SHA256=hashlib.sha256(log.read_bytes()).hexdigest(),
            nextVersion=json.loads((cache / 'next/package.json').read_text())['version'])
(out / 'web-final-build-retry-d8520cd8.json').write_text(json.dumps(meta, indent=2) + '\n')
assert result.returncode == 0
new = web / 'out'
assert (new / 'index.html').is_file() and (new / 'login/index.html').is_file()
state = json.loads((root / '.ui-pr1-takeover-tools/windows-link-private/state.json').read_text())
old = pathlib.Path(state['staticDir'])
assert old.resolve() == root / 'ui-pr1-final-7865af22/web-next/out'
assert old.stat().st_uid == os.getuid() and not old.is_symlink()
snapshot = private / 'de0-static-export-before-candidate-overlay.tar.gz'
assert not snapshot.exists()
with tarfile.open(snapshot, 'w:gz') as archive:
    archive.add(old, arcname='de0-static-export')
snapshot.chmod(0o600)
files = sorted((p for p in new.rglob('*') if p.is_file()), key=lambda p: (p.suffix == '.html', str(p)))
manifest = []
for p in files:
    assert p.resolve().is_relative_to(new.resolve())
    relative = p.relative_to(new)
    dest = old / relative
    dest.parent.mkdir(parents=True, exist_ok=True)
    temporary = dest.with_name(dest.name + '.candidate-new')
    shutil.copyfile(p, temporary)
    os.replace(temporary, dest)
    digest = hashlib.sha256(p.read_bytes()).hexdigest()
    assert hashlib.sha256(dest.read_bytes()).hexdigest() == digest
    manifest.append(dict(path=str(relative), SHA256=digest))
checks = []
with httpx.Client(base_url='http://127.0.0.1:56641', timeout=15) as client:
    for path in ['/', '/login', '/app', '/dashboard', '/api/v2/auth/config']:
        response = client.get(path)
        checks.append(dict(path=path, status=response.status_code, SHA256=hashlib.sha256(response.content).hexdigest()))
    html = client.get('/').text
    assets = sorted(set(re.findall(r'(?:src|href)="(/_next/[^"?]+)', html)))
    for path in assets:
        response = client.get(path)
        checks.append(dict(path=path, status=response.status_code, SHA256=hashlib.sha256(response.content).hexdigest()))
assert assets and all(x['status'] == 200 for x in checks)
assert not subprocess.check_output(['git', 'status', '--porcelain', '--untracked-files=no'], cwd=repo)
(out / 'web-candidate-environment.json').write_text(json.dumps(dict(
    webBuildHEAD=head, apiHEAD=state['sourceHEAD'], schema='v2_76', URL='http://127.0.0.1:56641',
    method='existing static directory; assets copied before HTML; retained old chunks for cached pages; no API restart or new backend deployment',
    preservedOldBuildPrivate=str(snapshot), oldBuildArchiveSHA256=hashlib.sha256(snapshot.read_bytes()).hexdigest(),
    newBuildFiles=manifest, HTTP=checks, windowsBrowserAcceptance=False,
    sourceTreeUnchangedFromDe0=True, sameExistingTunnelTarget=True,
), indent=2) + '\n')
# Own ignored build intermediates are regenerable; preserve the complete export and all logs.
intermediate = web / '.next'
assert intermediate.stat().st_uid == os.getuid() and not intermediate.is_symlink()
shutil.rmtree(intermediate)
print('PASS exact candidate complete Web build and same56641 resource checks; API remains de0 awaiting independent review.', flush=True)
