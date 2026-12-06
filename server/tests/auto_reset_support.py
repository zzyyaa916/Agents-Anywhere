"""Real PG running execution and account binding for reset integration tests."""

from sqlalchemy import insert
from test_account_usage import seed

from agent_server.infra.db import schema as db


async def running_codex(device, account_key="a" * 64):
    d = device
    await seed(d.store, d.connector)
    project = await d.store.create_project(
        user_id=d.user,
        connector_id=d.connector,
        name=f"Reset execution {d.connector}",
        workspace_path="/isolated/reset",
        manually_created=True,
    )
    session = await d.store.create_session(
        connector_id=d.connector,
        project_id=project.id,
        runtime="codex",
        external_session_id="reset-turn-native",
        title="Reset execution",
        cwd=None,
    )
    await d.store.set_session_status(session.id, "running")
    await d.store.start_active_run(
        session_id=session.id,
        runtime="codex",
        runtime_id="codex",
        external_session_id=session.externalSessionId,
    )
    async with d.store._engine.begin() as conn:
        await conn.execute(
            insert(db.account_usage_sources).values(
                connector_id=d.connector, runtime_id="codex", account_key=account_key
            )
        )
    return [{"sessionId": session.id, "turnId": "reset-turn"}]
