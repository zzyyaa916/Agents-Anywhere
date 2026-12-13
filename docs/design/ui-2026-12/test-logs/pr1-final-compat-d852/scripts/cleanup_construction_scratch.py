"""Light maintenance only: release this run's successful disposable DB clones."""
import asyncio, datetime, hashlib, json, pathlib, re
import asyncpg

root = pathlib.Path(__file__).resolve().parent.parent
out = root / 'ui-pr1-final-codex-takeover/docs/design/ui-2026-12/test-logs/pr1-final-compat-d852'
receipt = json.loads((root / 'ui-pr1-final-codex-takeover/docs/design/ui-2026-12/test-logs/pr1-final-construction/migration-probe-result.json').read_text())
assert receipt['allPass'] and len(receipt['checks']) == 33
base = receipt['database']
assert re.fullmatch(r'aa_pr1_v76_[0-9a-f]{8}_test', base)
names = [base, *receipt['clones']]
assert all(n == base or n.startswith(base.removesuffix('_test') + '_') and n.endswith('_test') for n in names)
assert all(re.fullmatch(r'[a-z0-9_]+', n) for n in names)

async def main():
    args = dict(user='codex_takeover_test', host='/var/lib/ai-agents/codex/pr1-winlink-sockets', port=56621)
    # Preserve the tiny synthetic v76 fixture, in addition to the existing v75 dump.
    c = await asyncpg.connect(**args, database=base)
    try:
        fixture = {'database': base, 'schemaRevision': await c.fetchval('SELECT version_num FROM alembic_version'),
                   'receipts': [dict(r) for r in await c.fetch('SELECT * FROM client_message_receipts ORDER BY session_id,client_message_id')]}
    finally:
        await c.close()
    file = out / 'construction-completed-migration-fixture.json'
    file.write_text(json.dumps(fixture, indent=2) + '\n')
    c = await asyncpg.connect(**args, database='postgres')
    dropped = []
    try:
        for name in names:
            await c.execute('DROP DATABASE "' + name + '"')  # no FORCE; never stop another connection
            dropped.append(name)
    finally:
        await c.close()
    (out / 'construction-disposable-migration-cleanup.json').write_text(json.dumps({
        'kind': 'light owned disposable database maintenance, not a test or migration rerun',
        'droppedDatabases': dropped, 'fixtureSHA256': hashlib.sha256(file.read_bytes()).hexdigest(),
        'preserved': 'all logs; v75 backup; failed probe scene; live56641; historical incident databases',
        'UTC': datetime.datetime.now(datetime.UTC).isoformat(), 'forcedDisconnects': False,
    }, indent=2) + '\n')
    print('Released successful disposable clones only:', len(dropped), flush=True)

asyncio.run(main())
