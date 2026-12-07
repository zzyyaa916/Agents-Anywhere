"""Actual loopback TCP and kernel peer ownership; synthetic supplier only."""
import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import pytest
from connector.runtimes.codex.usage_protocol import consumption_identity

from experiments.a8_local_bridge.bridge import LocalBridge
from experiments.a8_local_bridge.support import Supplier, fake_tokens, serve


@asynccontextmanager
async def scenario():
    supplier = Supplier()
    async with serve(supplier.app) as (upstream, _):
        bridge = LocalBridge(Path(sys.executable), test_targets=(upstream, upstream + '/usage'))
        async with serve(bridge.app) as (origin, port):
            bridge.port = port
            bridge.register_host(os.getpid())
            bridge.authorize_thread(bridge.epoch, 'thread')
            bridge.started(bridge.epoch, 'thread', 'turn', attempt='attempt-1')
            async with httpx.AsyncClient(trust_env=False) as client:
                yield bridge, supplier, client, origin + '/aa/' + bridge.nonce


def headers(label='A', thread='thread', turn='turn'):
    tokens = fake_tokens(label)
    return {'Authorization': 'Bearer ' + tokens['access_token'], 'ChatGPT-Account-Id': tokens['account_id'],
            'x-codex-turn-metadata': json.dumps({'thread_id': thread, 'turn_id': turn, 'request_kind': 'turn'}),
            'x-client-request-id': 'same-native-request'}


def identity(label='A'):
    return consumption_identity(fake_tokens(label), {'account_id': 'workspace-' + label, 'user_id': 'user-' + label})


async def until(predicate):
    async with asyncio.timeout(3):
        while not predicate():
            await asyncio.sleep(0.005)


@pytest.mark.anyio
async def test_actual_source_and_async_late_proof_do_not_block_stream():
    async with scenario() as (bridge, supplier, client, base):
        supplier.usage_gate.clear()
        response = await client.post(base + '/responses', headers=headers(), json={'input': []})
        assert response.status_code == 200 and b'response.completed' in response.content
        assert bridge.consumption_snapshot('thread', 'turn', identity()) is None
        supplier.usage_gate.set()
        await until(lambda: bridge.consumption_snapshot('thread', 'turn', identity()) is not None)
        tokens = bridge.consumption_snapshot('thread', 'turn', identity())
        assert tokens['access_token'] == fake_tokens()['access_token']
        with pytest.raises(TypeError):
            tokens['access_token'] = 'changed'
        bridge.finished(bridge.epoch, 'thread', 'turn')
        assert bridge.consumption_snapshot('thread', 'turn', identity()) is None


@pytest.mark.anyio
async def test_forged_headers_from_unregistered_local_process_are_rejected():
    async with scenario() as (bridge, supplier, _client, base):
        # The child knows the full legitimate path, headers, identity and turn; PID ownership still differs.
        child_code = 'import json,sys,urllib.request,urllib.error; p=json.loads(sys.stdin.read()); '\
                     'r=urllib.request.Request(p["url"],data=b"{}",headers=p["headers"]); '\
                     '\ntry:\n urllib.request.urlopen(r); print(200)\nexcept urllib.error.HTTPError as e:\n print(e.code)'
        process = await asyncio.create_subprocess_exec(sys.executable, '-I', '-c', child_code,
                                                       stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
        stdout, _ = await process.communicate(json.dumps({'url': base + '/responses', 'headers': headers()}).encode())
        assert stdout.strip() == b'403' and supplier.requests == 0
        assert bridge.metrics['rejected_source'] == 1


@pytest.mark.anyio
async def test_late_identity_after_finish_and_epoch_reset_is_not_reused():
    async with scenario() as (bridge, supplier, client, base):
        supplier.usage_gate.clear()
        assert (await client.post(base + '/responses', headers=headers(), json={})).status_code == 200
        old_epoch = bridge.epoch
        bridge.finished(old_epoch, 'thread', 'turn')
        supplier.usage_gate.set()
        await asyncio.sleep(0.02)
        assert not bridge.candidates
        await bridge.reset_host()
        bridge.started(old_epoch, 'thread', 'turn', attempt='old')
        assert not bridge.running
        assert (await client.post(base + '/responses', headers=headers(), json={})).status_code == 403


@pytest.mark.anyio
async def test_changed_credential_invalidates_previous_segment_and_waiting_has_no_proof():
    async with scenario() as (bridge, supplier, client, base):
        await client.post(base + '/responses', headers=headers(), json={})
        await until(lambda: bridge.consumption_snapshot('thread', 'turn', identity()) is not None)
        supplier.usage_gate.clear()
        await client.post(base + '/responses', headers=headers('B'), json={})
        assert bridge.consumption_snapshot('thread', 'turn', identity()) is None
        supplier.usage_gate.set()
        await until(lambda: bridge.consumption_snapshot('thread', 'turn', identity('B')) is not None)
        bridge.waiting(bridge.epoch, 'thread', 'turn')
        assert bridge.consumption_snapshot('thread', 'turn', identity('B')) is None
        bridge.resumed(bridge.epoch, 'thread', 'turn')
        assert bridge.consumption_snapshot('thread', 'turn', identity('B')) is None


@pytest.mark.anyio
async def test_retries_do_not_reissue_proof_and_upstream_errors_do_not_authorize():
    async with scenario() as (bridge, supplier, client, base):
        supplier.failures = 1
        assert (await client.post(base + '/responses', headers=headers(), json={})).status_code == 503
        assert bridge.consumption_snapshot('thread', 'turn', identity()) is None
        await client.post(base + '/responses', headers=headers(), json={})
        await until(lambda: bridge.consumption_snapshot('thread', 'turn', identity()) is not None)
        candidate = bridge.candidates['thread']
        for _ in range(2):
            await client.post(base + '/responses', headers=headers(), json={})
        assert bridge.candidates['thread'] is candidate and supplier.usage_requests == 1


@pytest.mark.anyio
async def test_runtime_rejects_unknown_threads_and_unapproved_upstream_targets():
    with pytest.raises(ValueError):
        LocalBridge(Path(sys.executable), test_targets=('http://example.com', 'http://127.0.0.1/usage'))
    async with scenario() as (bridge, supplier, client, base):
        assert (await client.post(base + '/responses', headers=headers(thread='unknown'), json={})).status_code == 403
        assert supplier.requests == 0
        assert (await client.post(base + '/other-path', headers=headers(), json={})).status_code == 404
        for index in range(31):
            bridge.authorize_thread(bridge.epoch, 'managed-' + str(index))
        with pytest.raises(ValueError):
            bridge.authorize_thread(bridge.epoch, 'over-capacity')


@pytest.mark.anyio
async def test_a8a_consumption_uses_same_observed_snapshot_with_mock_supplier_only(tmp_path, monkeypatch):
    from unittest.mock import AsyncMock

    from connector.core.json_kv import JsonKeyValueStore
    from connector.runtimes.codex.usage import CodexUsage

    monkeypatch.setenv('AA_CONNECTOR_PROFILE', '')
    async with scenario() as (bridge, _supplier, client, base):
        await client.post(base + '/responses', headers=headers(), json={})
        await until(lambda: bridge.consumption_snapshot('thread', 'turn', identity()) is not None)
        snapshot = bridge.consumption_snapshot('thread', 'turn', identity())
        posts = []
        def fake(request):
            assert request.headers['authorization'] == 'Bearer ' + snapshot['access_token']
            if request.method == 'GET':
                return httpx.Response(200, json={'account_id': 'workspace-A', 'user_id': 'user-A'})
            posts.append(1)
            return httpx.Response(200, json={'code': 'reset'})
        debit = CodexUsage(JsonKeyValueStore(tmp_path / 'test.json'), transport=httpx.MockTransport(fake))
        debit.auth = AsyncMock(return_value=snapshot)
        for _ in range(2):
            assert await debit.consume(identity()['accountKey'], 'fake-card', 'fixed-request', automatic=True,
                                       expected_identity=identity()) == {'outcome': 'reset'}
        assert len(posts) == 1


@pytest.mark.anyio
async def test_multisession_admission_is_bounded_and_cancel_closes_upstream():
    async with scenario() as (bridge, supplier, client, base):
        supplier.model_gate.clear()
        tasks = []
        for index in range(12):
            thread = 'concurrent-' + str(index)
            bridge.authorize_thread(bridge.epoch, thread)
            bridge.started(bridge.epoch, thread, 'turn', attempt=thread)
            tasks.append(asyncio.create_task(client.post(base + '/responses', headers=headers(thread=thread), json={})))
        await until(lambda: supplier.requests >= 8)
        assert bridge.inflight == 8 and bridge.metrics['peak_inflight'] <= 8
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        supplier.model_gate.set()
        await until(lambda: bridge.inflight == 0)
        assert len(bridge.tasks) <= 32 and bridge.metrics['peak_auth_tasks'] <= 32
        for index in range(12):
            bridge.revoke_thread('concurrent-' + str(index))
        await until(lambda: not bridge.tasks)


@pytest.mark.anyio
async def test_no_prompt_or_credential_in_retained_diagnostics():
    async with scenario() as (bridge, _supplier, client, base):
        marker = 'private-synthetic-prompt-not-for-diagnostics'
        await client.post(base + '/responses', headers=headers(), json={'input': [{'type': 'text', 'text': marker}]})
        await until(lambda: bridge.consumption_snapshot('thread', 'turn', identity()) is not None)
        retained = repr(bridge.metrics) + repr(bridge.candidates)
        assert marker not in retained and fake_tokens()['access_token'] not in retained
        assert bridge.nonce not in retained
        assert bridge.consumption_snapshot('thread', None, identity()) is None


@pytest.mark.anyio
async def test_upstream_redirect_does_not_forward_to_another_address():
    async with scenario() as (bridge, supplier, client, base):
        supplier.redirect = True
        paths = []
        async def inspect(request):
            paths.append(request.url.path)
            assert request.url.port != 1
        bridge.client.event_hooks['request'] = [inspect]
        response = await client.post(base + '/responses', headers=headers(), json={})
        assert response.status_code == 502 and paths == ['/responses']
        assert bridge.consumption_snapshot('thread', 'turn', identity()) is None


def test_compressed_native_request_is_bounded_and_not_trusted_without_decode():
    import zstandard

    from experiments.a8_local_bridge.bridge import MAX_BODY, decode_payload

    compressor = zstandard.ZstdCompressor()
    assert decode_payload(compressor.compress(b'{"generate":false}'), 'zstd') == {'generate': False}
    with pytest.raises(ValueError):
        decode_payload(compressor.compress(b' ' * (MAX_BODY + 1)), 'zstd')
    with pytest.raises(zstandard.ZstdError):
        decode_payload(b'invalid compressed data', 'zstd')
    with pytest.raises(ValueError):
        decode_payload(b'{}', 'unsupported')
