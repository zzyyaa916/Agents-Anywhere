"""Actual native Responses WebSocket and socket ownership, synthetic supplier only."""
import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import pytest
from fastapi import WebSocket, WebSocketDisconnect
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from experiments.a8_local_bridge.bridge import LocalBridge
from experiments.a8_local_bridge.native import BINARY, Native
from experiments.a8_local_bridge.support import Supplier, serve
from experiments.a8_local_bridge.test_bridge import headers, identity
from experiments.a8_local_bridge.websocket import install_websocket


async def until(predicate):
    async with asyncio.timeout(20):
        while not predicate():
            await asyncio.sleep(0.005)


def supplier_websocket(supplier):
    supplier.ws_connections = 0
    supplier.ws_warmups = 0
    supplier.ws_inference_turns = []

    async def endpoint(socket: WebSocket):
        await socket.accept(headers=[(b'x-codex-turn-state', b'fixture-affinity')])
        supplier.ws_connections += 1
        try:
            while True:
                payload = json.loads(await socket.receive_text())
                metadata = payload.get('client_metadata', {})
                if payload.get('generate') is False:
                    supplier.ws_warmups += 1
                else:
                    supplier.ws_inference_turns.append((metadata.get('thread_id'), metadata.get('turn_id')))

                class ModelRequest:
                    def __init__(self, payload, metadata):
                        self.headers = {**dict(socket.headers), 'x-codex-turn-metadata': json.dumps(metadata)}
                        self.raw = json.dumps(payload).encode()

                    async def body(self):
                        return self.raw

                response = await supplier.model(ModelRequest(payload, metadata))
                async for chunk in response.body_iterator:
                    for line in chunk.decode().splitlines():
                        if line.startswith('data: '):
                            await socket.send_text(line[6:])
        except (WebSocketDisconnect, RuntimeError):
            return

    supplier.app.add_api_websocket_route('/responses', endpoint)


@asynccontextmanager
async def system(binary):
    supplier = Supplier()
    supplier_websocket(supplier)
    async with serve(supplier.app) as (origin, _):
        bridge = LocalBridge(binary, test_targets=(origin, origin + '/usage'))
        install_websocket(bridge)
        async with serve(bridge.app) as (_, port):
            bridge.port = port
            yield supplier, bridge, origin


def frame(thread='thread', turn='turn', *, generate=True):
    return json.dumps({'type': 'response.create', 'model': 'synthetic', 'generate': generate,
                       'client_metadata': {'thread_id': thread, 'turn_id': turn}, 'input': []})


@pytest.mark.anyio
async def test_native_websocket_turn_goal_tool_cancel_and_reconnect(tmp_path):
    async with system(BINARY) as (supplier, bridge, origin), Native(tmp_path / 'native', origin, bridge,
                                                                  synthetic_chatgpt=True) as native:
        thread = await native.thread()
        supplier.model_gate.clear()
        turn = await native.start(thread)
        await until(lambda: bridge.consumption_snapshot(thread, turn, identity()) is not None)
        assert supplier.ws_connections > 0 and bridge.metrics['ws_requests'] > 0
        supplier.model_gate.set()
        assert await native.wait(turn) == 'completed'
        assert bridge.consumption_snapshot(thread, turn, identity()) is None
        supplier.tool = True
        assert await native.wait(await native.start(thread)) == 'completed'
        assert supplier.tool_output_observed and native.command_successes > 0
        supplier.tool = False
        await native.rpc('thread/goal/set', {'threadId': thread, 'objective': 'Continue synthetic goal.', 'status': 'active'})
        count = supplier.requests
        await until(lambda: supplier.requests > count + 1)
        await native.rpc('thread/goal/set', {'threadId': thread, 'status': 'paused'})
        await until(lambda: thread not in native.live)
        supplier.model_gate.clear()
        turn = await native.start(thread)
        await until(lambda: bridge.consumption_snapshot(thread, turn, identity()) is not None)
        await native.rpc('turn/interrupt', {'threadId': thread, 'turnId': turn})
        assert await native.wait(turn) in {'interrupted', 'failed'}
        assert bridge.consumption_snapshot(thread, turn, identity()) is None
        supplier.model_gate.set()
        assert await native.wait(await native.start(thread)) == 'completed'
        assert all(pair in native.starts for pair in supplier.ws_inference_turns)
        assert supplier.ws_warmups > 0
        assert bridge.metrics['ws_connections'] >= 2
        print('NATIVE_WS', {key: bridge.metrics[key] for key in ('ws_connections', 'ws_requests', 'peak_inflight', 'verified')})


@pytest.mark.anyio
async def test_websocket_bounds_warmup_invalid_frames_and_epoch():
    async with system(Path(sys.executable)) as (_supplier, bridge, _origin):
        bridge.register_host(os.getpid())
        bridge.authorize_thread(bridge.epoch, 'thread')
        bridge.started(bridge.epoch, 'thread', 'turn', attempt='attempt')
        url = f'ws://127.0.0.1:{bridge.port}/aa/{bridge.nonce}/responses'
        async with connect(url, additional_headers=headers(), proxy=None) as socket:
            assert socket.response.headers['x-codex-turn-state'] == 'fixture-affinity'
            await socket.send(frame(generate=False))
            while json.loads(await socket.recv()).get('type') != 'response.completed':
                pass
            assert not bridge.candidates
            await socket.send(frame())
            await until(lambda: bridge.consumption_snapshot('thread', 'turn', identity()) is not None)
            await bridge.reset_host()
            await socket.send(frame())
            with pytest.raises(ConnectionClosed):
                while True:
                    await socket.recv()
        assert not bridge.candidates
        async with httpx.AsyncClient(trust_env=False) as client:
            response = await client.get(url.replace('ws:', 'http:'))
            assert response.status_code != 200


@pytest.mark.anyio
async def test_unauthorized_process_cannot_handshake_even_with_headers():
    async with system(Path(sys.executable)) as (_supplier, bridge, _origin):
        bridge.register_host(os.getpid())
        bridge.authorize_thread(bridge.epoch, 'thread')
        bridge.started(bridge.epoch, 'thread', 'turn', attempt='attempt')
        program = '''import asyncio,json,sys
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus
async def main():
 try:
  async with connect(sys.argv[1],additional_headers=json.loads(sys.argv[2]),proxy=None):
   raise AssertionError('unauthorized native source accepted')
 except InvalidStatus as error:
  assert error.response.status_code==403
asyncio.run(main())
'''
        child = await asyncio.create_subprocess_exec(sys.executable, '-c', program,
            f'ws://127.0.0.1:{bridge.port}/aa/{bridge.nonce}/responses', json.dumps(headers()),
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        assert await child.wait() == 0
        assert bridge.metrics['rejected_source'] == 1
        bridge.inflight = 8
        with pytest.raises(InvalidStatus):
            async with connect(f'ws://127.0.0.1:{bridge.port}/aa/{bridge.nonce}/responses', proxy=None):
                pytest.fail('connection cap bypassed')
        bridge.inflight = 0


@pytest.mark.anyio
async def test_actual_websocket_connection_cap_and_frame_size():
    from contextlib import AsyncExitStack

    from experiments.a8_local_bridge.bridge import MAX_BODY

    async with system(Path(sys.executable)) as (_supplier, bridge, _origin):
        bridge.register_host(os.getpid())
        bridge.authorize_thread(bridge.epoch, 'thread')
        bridge.started(bridge.epoch, 'thread', 'turn', attempt='attempt')
        url = f'ws://127.0.0.1:{bridge.port}/aa/{bridge.nonce}/responses'
        async with AsyncExitStack() as stack:
            sockets = [await stack.enter_async_context(connect(url, additional_headers=headers(), proxy=None)) for _ in range(8)]
            assert bridge.inflight == 8
            with pytest.raises(InvalidStatus):
                async with connect(url, additional_headers=headers(), proxy=None):
                    pytest.fail('ninth real connection accepted')
            await sockets[0].send(' ' * (MAX_BODY + 1))
            with pytest.raises(ConnectionClosed) as failure:
                await sockets[0].recv()
            assert failure.value.rcvd.code == 1009
        await until(lambda: bridge.inflight == 0)
        assert not bridge.tasks and not bridge.candidates


@pytest.mark.anyio
async def test_websocket_credentials_reconnect_and_unmanaged_frame_rejection():
    async with system(Path(sys.executable)) as (supplier, bridge, _origin):
        bridge.register_host(os.getpid())
        bridge.authorize_thread(bridge.epoch, 'thread')
        bridge.started(bridge.epoch, 'thread', 'turn', attempt='attempt')
        url = f'ws://127.0.0.1:{bridge.port}/aa/{bridge.nonce}/responses'
        async with connect(url, additional_headers=headers('A'), proxy=None) as socket:
            await socket.send(frame())
            await until(lambda: bridge.consumption_snapshot('thread', 'turn', identity('A')) is not None)
        await until(lambda: bridge.inflight == 0)
        assert bridge.consumption_snapshot('thread', 'turn', identity('A')) is None
        async with connect(url, additional_headers=headers('B'), proxy=None) as socket:
            await socket.send(frame())
            await until(lambda: bridge.consumption_snapshot('thread', 'turn', identity('B')) is not None)
            assert bridge.consumption_snapshot('thread', 'turn', identity('A')) is None
        await until(lambda: bridge.inflight == 0)
        count = supplier.requests
        async with connect(url, additional_headers=headers(), proxy=None) as socket:
            await socket.send(frame(thread='unauthorized'))
            with pytest.raises(ConnectionClosed):
                await socket.recv()
        assert supplier.requests == count and not bridge.candidates


@pytest.mark.anyio
async def test_supplier_websocket_redirect_never_reaches_another_listener():
    from fastapi import FastAPI
    from fastapi.responses import Response

    received = []
    trap = FastAPI()

    @trap.websocket('/responses')
    async def forbidden(socket: WebSocket):
        received.append(True)
        await socket.accept()
        await socket.close()

    async with serve(trap) as (trap_origin, _):
        supplier = FastAPI()

        @supplier.websocket('/responses')
        async def redirected(socket: WebSocket):
            await socket.send_denial_response(Response(status_code=307,
                headers={'Location': trap_origin.replace('http:', 'ws:') + '/responses'}))

        async with serve(supplier) as (origin, _):
            bridge = LocalBridge(Path(sys.executable), test_targets=(origin, origin + '/usage'))
            install_websocket(bridge)
            async with serve(bridge.app) as (_, port):
                bridge.port = port
                bridge.register_host(os.getpid())
                with pytest.raises(InvalidStatus):
                    async with connect(f'ws://127.0.0.1:{port}/aa/{bridge.nonce}/responses',
                                       additional_headers=headers(), proxy=None):
                        pytest.fail('supplier redirect followed')
                assert not received


@pytest.mark.anyio
async def test_normal_supplier_websocket_close_is_not_internal_error():
    from fastapi import FastAPI

    supplier = FastAPI()

    @supplier.websocket('/responses')
    async def completed(socket: WebSocket):
        await socket.accept()
        await socket.close(code=1000)

    async with serve(supplier) as (origin, _):
        bridge = LocalBridge(Path(sys.executable), test_targets=(origin, origin + '/usage'))
        install_websocket(bridge)
        async with serve(bridge.app) as (_, port):
            bridge.port = port
            bridge.register_host(os.getpid())
            async with connect(f'ws://127.0.0.1:{port}/aa/{bridge.nonce}/responses', proxy=None) as socket:
                with pytest.raises(ConnectionClosed) as failure:
                    await socket.recv()
                assert failure.value.rcvd.code == 1000
