import json

import httpx
import pytest

from experiments.a8_joint_acceptance.connector_network import collect

SERVICE = {'database': 'aa_joint_test_acceptance', 'redisScope': 'dedicated-test-instance', 'listenHost': '127.0.0.1'}


@pytest.mark.anyio
@pytest.mark.parametrize('stage', ['legacy', 'current', 'rollback'])
async def test_existing_live_rpc_receipt_does_not_claim_full_client_compatibility(tmp_path, stage):
    calls = []
    def handler(request):
        calls.append((request.method, request.url.path))
        if request.method == 'GET':
            return httpx.Response(200, json={'connector': {'id': 'test-device', 'userId': 'test-user', 'status': 'online'}})
        return httpx.Response(200, json={'connectorId': 'test-device', 'runtimeTypes': []})
    async with httpx.AsyncClient(base_url='http://127.0.0.1:18876/api/v2', transport=httpx.MockTransport(handler)) as client:
        result = await collect(client, SERVICE, 'test-device', {'test-device'}, 'test-user', stage, tmp_path / 'receipt.json')
    assert result['networkRoundTrip'] == 'PASS' and result['compatibility'] == 'BLOCKED'
    assert len(calls) == 2 and calls[-1][0] == 'POST'
    assert all(record['stageExitCode'] == 0 for record in result['commands'])
    assert json.loads((tmp_path / 'receipt.json').read_text()) == result


@pytest.mark.anyio
async def test_unregistered_device_cannot_trigger_http(tmp_path):
    def forbidden(_request): pytest.fail('unregistered device contacted')
    async with httpx.AsyncClient(base_url='http://127.0.0.1:18876/api/v2', transport=httpx.MockTransport(forbidden)) as client:
        with pytest.raises(ValueError):
            await collect(client, SERVICE, 'daily-device', {'test-device'}, 'test-user', 'legacy', tmp_path / 'receipt.json')
    assert not (tmp_path / 'receipt.json').exists()


@pytest.mark.anyio
async def test_cached_offline_or_wrong_user_cannot_pass_or_reach_discovery(tmp_path):
    def offline(request):
        assert request.method == 'GET'
        return httpx.Response(200, json={'connector': {'id': 'test-device', 'userId': 'other', 'status': 'offline'}})
    async with httpx.AsyncClient(base_url='http://127.0.0.1:18876/api/v2', transport=httpx.MockTransport(offline)) as client:
        result = await collect(client, SERVICE, 'test-device', {'test-device'}, 'test-user', 'current', tmp_path / 'receipt.json')
    assert result['networkRoundTrip'] == 'FAIL'
    assert result['commands'][0]['stageExitCode'] == 1
