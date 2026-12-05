"""Verify scope, retained migration compatibility, hashes and baseline failures."""
import ast
import collections
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[4]
FOLDER = Path(__file__).resolve().parent
G = ['git', '-c', 'safe.directory=*']
BASE = '0e3789da25a3628191c9b8266d53ae7f1288b062'


def git(*args):
    return subprocess.check_output([*G, *args], cwd=ROOT)


def audit():
    expected_design = '01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7'
    design = ROOT/'docs/design/ui-2026-12/aa-fork-ui-design.html'
    assert hashlib.sha256(design.read_bytes()).hexdigest() == expected_design
    for name in ['docs/design/ui-2026-12/aa-fork-ui-design.html', 'server/migrations/versions/v2_72.py', 'server/agent_server/infra/db/migrations.py', 'server/agent_server/infra/db/schema.py']:
        assert (ROOT/name).read_bytes() == git('show', BASE+':'+name), name
    assert not git('diff', '--name-only', BASE, 'HEAD', '--', 'docs/design/ui-2026-12/evidence')
    print('Frozen design, block 5 evidence, v2_72 migration/schema/classification: unchanged')
    for name in ['web-next/src/features/team/menu-scale.ts', 'web-next/test/menu-scale.test.mjs']:
        assert not (ROOT/name).exists()
    for name in ['web-next/src/components/team/composer-plus-menu.tsx', 'web-next/src/components/team/team-discussion.tsx']:
        text = (ROOT/name).read_text()
        assert 'useMenuScale' not in text and 'data-menu-scale' not in text and 'menuTransformOrigin' not in text
    text = (ROOT/'web-next/src/components/board/board-page.tsx').read_text()
    for retired in ['onDragStart', 'onDrop', 'board-detail-phase', 'changePhase', '/phase', 'manualPhase', 'draggable']:
        assert retired not in text, retired
    print('Menu runtime scaling and board manual controls: absent')
    for path in ['server/agent_server/api/sessions.py', 'server/agent_server/api/task_groups.py']:
        assert '/phase"' not in (ROOT/path).read_text()
    print('Both manual phase PATCH routes: absent')
    for manifest in [FOLDER/'SHA256SUMS', FOLDER/'claude-8e614762-SHA256SUMS']:
        mismatches=[]; count=0
        for line in manifest.read_text().splitlines():
            if not line.strip(): continue
            digest, name = line.split(maxsplit=1)
            path=FOLDER/name.lstrip('*');raw=path.read_bytes()
            canonical=raw if path.suffix=='.png' else raw.replace(b'\r\n',b'\n')
            actual=hashlib.sha256(canonical).hexdigest();count+=1
            if actual != digest:
                mismatches.append(dict(path=name, recorded=digest, repositoryLF=actual,
                                       originalBytes=hashlib.sha256(raw).hexdigest()))
        print(json.dumps({'manifest':manifest.name,'entries':count,'LF_mismatches':mismatches}))
        if manifest.name=='SHA256SUMS': assert not mismatches
        else:
            assert len(mismatches)==1 and mismatches[0]['path']=='claude-8e614762-web-build-20261205.log'
            assert mismatches[0]['recorded']==mismatches[0]['originalBytes']
    def failures(name):
        return sorted(set(re.findall(r'^✖ (.*?) \([\d.]+ms\)$', (FOLDER/name).read_text(), re.M)))
    baseline=failures('codex-block34-web-baseline-20261205.log')
    current=failures('codex-block34-web-test-final-20261205.log')
    assert len(baseline)==6 and current==baseline, (baseline,current)
    print('Web full regression: same six failing names as freshly rerun remote baseline')
    # Full pytest started before a lint-only dict-literal/import formatting change.
    class Canonical(ast.NodeTransformer):
        def visit_Call(self, node):
            node=self.generic_visit(node)
            if isinstance(node.func,ast.Name) and node.func.id=='dict' and not node.args and all(k.arg for k in node.keywords):
                return ast.Dict(keys=[ast.Constant(k.arg) for k in node.keywords], values=[k.value for k in node.keywords])
            return node
    for name in ['server/agent_server/services/task_board.py', 'server/agent_server/infra/repositories/review_loop.py']:
        before=Canonical().visit(ast.parse(git('show','ea1b32d6:'+name).decode()))
        after=Canonical().visit(ast.parse((ROOT/name).read_text()))
        assert ast.dump(before)==ast.dump(after), name
    print('Server business logic equals full-run source ea1b32d6 after canonicalizing dict() literals; no behavior changes during run')
    import os
    ruff = os.environ['BLOCK34_RUFF']
    new=[]
    names=git('diff','--name-only',BASE,'HEAD').decode().splitlines()
    for name in names:
        if not name.startswith('server/') or not name.endswith('.py'): continue
        previous=subprocess.run([*G,'show',BASE+':'+name],cwd=ROOT,capture_output=True,text=True)
        def diagnostics(text):
            result=subprocess.run([ruff,'check','--stdin-filename',name,'--output-format','json','-'],input=text,cwd=ROOT,text=True,capture_output=True)
            return json.loads(result.stdout)
        old=diagnostics(previous.stdout) if previous.returncode==0 else []
        left=collections.Counter((d['code'],d['message']) for d in old)
        for d in diagnostics((ROOT/name).read_text()):
            key=d['code'],d['message']
            if left[key]: left[key]-=1
            else: new.append((name,*key))
    assert not new, new
    print('Changed Server files: no new ruff diagnostics versus remote baseline')


if __name__ == '__main__':
    audit()
