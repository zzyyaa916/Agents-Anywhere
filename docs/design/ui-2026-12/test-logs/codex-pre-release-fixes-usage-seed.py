"""Real usage writers on the isolated browser PG database; no API interception."""
import asyncio
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4
from sqlalchemy.dialects.postgresql import insert
from agent_server.infra.repositories.facade import Store
from agent_server.infra.db import schema as db
from agent_server.core.account_usage import ClaudeUsageEvent, ClaudeProbeResult, UsageWindow

A = json.loads(Path('/var/tmp/aa-release-browser-credentials.json').read_text())
async def main():
    store = Store()
    now = time.time()
    stamp = datetime.now(UTC).isoformat()
    try:
        async with store._engine.begin() as conn:
            await conn.execute(insert(db.connector_runtime_types).values(
                connector_id=A['connectorId'], runtime_type='claude', implementation_type='claude',
                display_name='Claude', discovery_json='{}', defaults_json='{}', capabilities_json='{}',
                metadata_json='{}', instance_policy='single', last_discovered_at=stamp, created_at=stamp,
                updated_at=stamp).on_conflict_do_nothing())
            await conn.execute(insert(db.device_runtimes).values(connector_id=A['connectorId'],
                runtime_id='claude', runtime_type='claude', name='Claude', name_key='claude',
                config_json='{}', created_at=stamp, updated_at=stamp).on_conflict_do_nothing())
        five = UsageWindow(kind='five_hour', used_percent=71, remaining_percent=29,
                           resets_at=datetime.fromtimestamp(now+14400, UTC), window_duration_mins=300)
        seven = UsageWindow(kind='seven_day', used_percent=28, remaining_percent=72,
                            resets_at=datetime.fromtimestamp(now+5*86400, UTC), window_duration_mins=10080)
        await store.record_claude_usage_event(A['connectorId'], ClaudeUsageEvent(
            runtime_id='claude', account_key='b'*64, event_id=uuid4().hex, windows=[five]),
            received_at=now-3600)
        token, state = await store.claim_claude_probe(now-5400)
        assert token, state
        await store.finish_claude_probe(token, user_id=A['userId'], connector_id=A['connectorId'],
            runtime_id='claude', result=ClaudeProbeResult(runtime='claude_code', account_key='b'*64,
            windows=[seven]), error_code=None, now=now-5400)
        print('record_claude_usage_event + claim/finish_claude_probe committed, actual PG; no credentials logged')
    finally:
        await store._engine.dispose()
asyncio.run(main())
