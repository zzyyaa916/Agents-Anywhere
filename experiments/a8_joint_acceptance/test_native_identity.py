"""Unmodified direct native execution; synthetic supplier/auth only, no bridge or real OAuth."""
import asyncio

import pytest

from experiments.a8_local_bridge.native import BINARY, Native
from experiments.a8_local_bridge.support import Supplier, fake_tokens, serve
from experiments.a8_local_bridge.test_websocket import supplier_websocket


class DirectSupplier(Supplier):
    async def model(self, request):
        self.used_fixture_account = (
            request.headers.get('authorization') == 'Bearer ' + fake_tokens()['access_token']
            and request.headers.get('chatgpt-account-id') == 'workspace-A'
        )
        return await super().model(request)


@pytest.mark.anyio
async def test_current_login_is_not_identity_of_an_already_running_request(tmp_path):
    supplier = DirectSupplier()
    supplier_websocket(supplier)
    supplier.model_gate.clear()
    async with serve(supplier.app) as (origin, _), Native(tmp_path / 'direct', origin, synthetic_chatgpt=True) as native:
        thread = await native.thread()
        turn = await native.start(thread)
        try:
            async with asyncio.timeout(20):
                while native.live.get(thread) != turn or (thread, turn) not in supplier.ws_inference_turns:
                    await asyncio.sleep(0.01)
            assert supplier.used_fixture_account is True
            assert thread in native.live
            await native.rpc('account/logout', {})
            current = await native.rpc('account/read', {'refreshToken': False})
            assert current.get('account') is None
            assert native.live.get(thread) == turn
            snapshot = await native.rpc('thread/read', {'threadId': thread, 'includeTurns': True})
            active = next(item for item in snapshot['thread']['turns'] if item['id'] == turn)
            assert not {'accountId', 'userId', 'authRevision', 'authOwnerGeneration'} & active.keys()
            print('DIRECT_NATIVE_ACCOUNT_PROOF', {
                'binary': str(BINARY), 'bridgeUsed': False, 'supplier': 'loopback synthetic only',
                'requestUsedFixtureAccount': supplier.used_fixture_account,
                'currentAccountAfterLogout': None, 'originalTurnStillRunning': True,
                'publicTurnContainsExecutionAccount': False, 'realOAuth': False, 'creditCalls': 0})
        finally:
            supplier.model_gate.set()
        await native.wait(turn)
