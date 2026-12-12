"""Additional phase/deadline checks; synthetic sockets, real PG when api is used."""
import asyncio
import pytest
from conftest import _isolate_shared_database
from test_client_message_dispatch import (
    api, setup, Socket, row, ConnectorRpcManager, ConnectorDispatchNotStartedError,
    ConnectorDispatchUnknownError, MessageCreateRequest,
)


def test_queue_deadline_is_definitely_not_started():
    async def run():
        manager = ConnectorRpcManager()
        socket = Socket(manager, 'd')
        conn = await manager.register('d', socket)
        await conn.send_lock.acquire()
        try:
            with pytest.raises(ConnectorDispatchNotStartedError):
                await manager.request('d', 'session.send_message', {}, timeout=0.02)
            assert socket.sent == []
        finally:
            conn.send_lock.release()
            await manager.close()
    asyncio.run(run())


def test_partial_write_deadline_is_unknown_and_late_ack_survives():
    async def run():
        manager = ConnectorRpcManager()
        delivered = asyncio.Event()
        gate = asyncio.Event()
        seen = []
        class Partial(Socket):
            async def send_json(self, payload):
                self.sent.append(payload)
                await gate.wait()
        socket = Partial(manager, 'd')
        await manager.register('d', socket)
        async def late(response):
            seen.append(response)
            delivered.set()
        try:
            with pytest.raises(ConnectorDispatchUnknownError):
                await manager.request('d', 'session.send_message', {}, timeout=0.02, late_callback=late)
            assert len(socket.sent) == 1
            manager.resolve_response('d', {'id': socket.sent[0]['id'], 'ok': True, 'result': {'accepted': True}})
            await asyncio.wait_for(delivered.wait(), 1)
            assert seen[0]['result'] == {'accepted': True}
        finally:
            gate.set()
            await manager.close()
    asyncio.run(run())


def test_cancelled_request_persists_unknown_and_accepts_late_ack(api):
    service, store, manager, dev, user, sid, _ = setup(api)
    async def run():
        sent = asyncio.Event()
        class Accepted(Socket):
            async def send_json(self, payload):
                self.sent.append(payload)
                sent.set()
        socket = Accepted(manager, dev, ack=False)
        await manager.register(dev, socket)
        task = asyncio.create_task(service._send_message_admitted(
            await store.get_session(sid), MessageCreateRequest(content='cancelled transport', clientMessageId='cancelled'), user_id=user))
        try:
            await asyncio.wait_for(sent.wait(), 1)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert (await row(store, sid, 'cancelled'))['state'] == 'unknown'
            manager.resolve_response(dev, {'id': socket.sent[0]['id'], 'ok': True, 'result': {'accepted': True}})
            for _ in range(100):
                if (await row(store, sid, 'cancelled'))['state'] == 'dispatched':
                    break
                await asyncio.sleep(0.01)
            assert (await row(store, sid, 'cancelled'))['state'] == 'dispatched'
        finally:
            await manager.close()
    asyncio.run(run())


def test_late_failure_cleanup_cannot_delete_a_newer_run(api):
    service, store, _, _, _, sid, _ = setup(api)
    async def run():
        old = await service._accept_execution_work(sid, source='user')
        new = await service._accept_execution_work(sid, source='user')
        await store.start_active_run(session_id=sid, runtime='codex', params={'executionBinding': new})
        await service._control_execution_work(sid, old, 'failed')
        await store.clear_active_run(sid, expected_binding=old)
        assert (await store.get_active_run(sid))['params']['executionBinding'] == new
        reg, _ = await store.read_execution_lifecycle(sid)
        assert reg['work']['workId'] == new['workId'] and reg['control'] is None
    asyncio.run(run())


@pytest.mark.parametrize('payload, expected', [
    ({'ok': False, 'messageAccepted': None}, 'unknown'),
    ({'ok': False, 'messageAccepted': None, 'phase': 'failed'}, 'unknown'),
    ({'ok': False, 'messageAccepted': False, 'phase': 'rejected'}, 'failed'),
    ({'ok': False, 'messageAccepted': True, 'code': 'operation_outcome_unknown'}, 'dispatched'),
    ({'accepted': True}, 'dispatched'),
])
def test_runtime_acceptance_classification(payload, expected):
    from agent_server.services.session_run import SessionRunService
    assert SessionRunService._dispatch_result_state(payload) == expected
