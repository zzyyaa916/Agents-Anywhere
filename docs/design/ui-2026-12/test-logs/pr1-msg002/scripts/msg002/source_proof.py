"""Read-only scope/lineage/unchanged-assertion proof for the fixed candidate."""
import ast, hashlib, json, pathlib, subprocess

root = pathlib.Path(__file__).resolve().parent.parent
repo = root / 'ui-pr1-msg002'
out = root / 'ui-pr1-final-codex-takeover/docs/design/ui-2026-12/test-logs/pr1-msg002'
git = lambda *args: subprocess.check_output(['git', *args], cwd=repo)
head = git('rev-parse', 'HEAD').decode().strip()
assert head == 'd8520cd83d68f2de2b3bcb85659647daa03f9510'
sha = lambda b: hashlib.sha256(b).hexdigest()
paths = git('diff', '--name-only', 'de0ef025..HEAD').decode().splitlines()
proof = {'HEAD': head, 'base': 'de0ef02561665293c13890ffd17f64f80a16aeb4',
         'changedFiles': {p: sha((repo / p).read_bytes()) for p in paths}, 'assertions': [], 'componentTrees': {}}
for path in ['server/tests/test_client_message_dispatch.py', 'server/tests/test_client_message_dispatch_recovery.py',
             'server/tests/test_backend_mvp.py', 'server/tests/test_dispatch_account_binding.py']:
    before = git('show', 'de0ef025:' + path).decode()
    after = (repo / path).read_text()
    asserts = lambda s: [ast.dump(n, include_attributes=False) for n in ast.walk(ast.parse(s)) if isinstance(n, ast.Assert)]
    proof['assertions'].append(dict(path=path, assertionsUnchanged=asserts(before) == asserts(after),
                                   fileUnchanged=before == after, count=len(asserts(before))))
assert all(x['assertionsUnchanged'] for x in proof['assertions'])
assert all(x['fileUnchanged'] for x in proof['assertions'][:2])
for ref in ['de0ef025', '72f38aff', '115efbe3', head]:
    proof['componentTrees'][ref] = {p: git('rev-parse', ref + ':' + p).decode().strip() for p in [
        'web-next', 'desktop-workbench', 'connector', 'server/migrations/versions',
        'server/agent_server/infra/db/schema.py', 'server/agent_server/core/models.py']}
assert all(x == proof['componentTrees']['de0ef025'] for x in proof['componentTrees'].values())
assert not git('diff', '--name-only', 'de0ef025..HEAD', '--', 'server/migrations/versions').strip()
proof['frozenDesignSHA256'] = sha((repo / 'docs/design/ui-2026-12/aa-fork-ui-design.html').read_bytes())
assert proof['frozenDesignSHA256'] == '01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7'
module = ast.parse((repo / 'server/agent_server/services/session_run.py').read_text())
proof['serviceLocations'] = {n.name: n.lineno for n in ast.walk(module) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    and n.name in {'create_and_start_session', '_dispatch_initial_message', '_claim_message_receipt', '_receipt_late_callback',
                   '_claim_client_message', '_send_message_admitted', 'steer_session', '_steer_session'}}
proof['delegatingCallers'] = []
for p in sorted((repo / 'server/agent_server/services').rglob('*.py')):
    for node in ast.walk(ast.parse(p.read_text())):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in {
            'send_message', 'create_and_start_session', 'steer_session'}:
            proof['delegatingCallers'].append({'path': str(p.relative_to(repo)), 'line': node.lineno,
                                              'method': node.func.attr})
(out / 'source-proof-final.json').write_text(json.dumps(proof, indent=2) + '\n')
(out / 'reviewed-product.diff').write_bytes(git('diff', 'de0ef025..HEAD'))
(out / 'product-commits.txt').write_bytes(git('log', '--reverse', '--format=%H %s', 'de0ef025..HEAD'))
print('Scope, original assertions, unchanged component trees and frozen design verified; source proof saved.')
