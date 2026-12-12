"""UNEXECUTED protocol probe for HEAD 175a87ea; not real recovery acceptance.

Run only through aa-task-run, with the repository's server package importable.
FakeSocket confirms transport send, not native/model execution. The real manager
then demonstrates that an already sent RPC is classified ConnectorOfflineError.
"""

import asyncio

from agent_server.infra.connector_rpc import ConnectorOfflineError, ConnectorRpcManager


class FakeSocket:
    def __init__(self):
        self.sent = []
        self.sent_event = asyncio.Event()

    async def send_json(self, message):
        self.sent.append(message)
        self.sent_event.set()


async def main():
    manager = ConnectorRpcManager()
    socket = FakeSocket()
    connection = await manager.register("probe-only", socket)
    pending = asyncio.create_task(manager.request(
        "probe-only", "session.send_message", {"sessionId": "probe-session"}, timeout=2,
    ))
    await asyncio.wait_for(socket.sent_event.wait(), timeout=1)
    assert len(socket.sent) == 1
    assert socket.sent[0]["method"] == "session.send_message"
    assert await manager.begin_drain(connection)
    try:
        await pending
    except ConnectorOfflineError as error:
        print("transport_sent=1 acknowledgement_received=0 exception=ConnectorOfflineError")
        print(str(error))
    else:
        raise AssertionError("expected current product to classify pending sent RPC as offline")
    await manager.unregister("probe-only", connection)


if __name__ == "__main__":
    asyncio.run(main())
