"""Mirror an imported (inventory-synced) session: no working-directory grant is created."""
import asyncio, sys
from agent_server.infra.repositories.facade import Store

async def main(connector, project, cwd):
    store = Store()
    session = await store.create_session(connector_id=connector, project_id=project, runtime="codex",
                                         external_session_id="native-a12-e2e", title="A-12 e2e", cwd=cwd,
                                         takeover=True)
    await store.set_session_status(session.id, "idle")
    print(session.id)

asyncio.run(main(*sys.argv[1:4]))
