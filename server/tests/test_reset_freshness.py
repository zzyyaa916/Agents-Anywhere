"""Clock skew and retransmission regression; service tests use the real PG fixture."""
import asyncio
from types import SimpleNamespace

import pytest
from test_ui_backend import api, device

from agent_server.core.ui_settings import auto_reset_due
from agent_server.services.codex_credits import CodexCreditsService


@pytest.fixture(autouse=True)
def _assume_trusted_execution_proof(monkeypatch):
    """These tests cover the gates behind the execution-proof gate, as if a trusted
    per-execution proof existed. The real default (no proof -> never automatic)
    is covered by test_auto_consume_restriction.py (A-7/A-8 plan 1)."""
    from agent_server.services import codex_credits

    monkeypatch.setattr(codex_credits, "trusted_execution_proof", lambda reading: True)


__all__ = ["api", "device"]


@pytest.mark.parametrize('device_offset', [-1000000, -5, 0, 5, 1000000])
@pytest.mark.parametrize('age,expected', [(0, True), (119, True), (121, False), (-1, False), (float('nan'), False), (float('inf'), False), (None, False)])
def test_clock_independent_sample_age(device_offset, age, expected):
    now = 1796464984.1246083
    reading = {'fetchedAt': (now + device_offset) * 1000,
               'freshness': {'receivedAt': now, 'sampleAgeSeconds': age},
               'windows': [{'kind': 'weekly', 'resetTimeSource': 'provider', 'remainingPercent': 0,
                            'resetsAt': (now + 4 * 86400) * 1000}]}
    assert auto_reset_due(reading, now) is expected
    if expected:
        assert not auto_reset_due(reading, now + 121)
        assert not auto_reset_due(reading, now - 1)
    del reading['freshness']
    assert not auto_reset_due(reading, now), 'legacy clocks cannot establish cache freshness'


@pytest.mark.parametrize('offset', [-1000000, -5, 0, 5, 1000000])
@pytest.mark.parametrize('age,expected', [(0, 1), (121, 0), (None, 0), (-1, 0)])
def test_real_pg_skew_cache_and_concurrent_auto_consume(device, age, expected, offset):
    async def run():
        d = device
        now = 1796464984.1246083
        from auto_reset_support import running_codex
        executions = await running_codex(d)
        calls = []
        async def sources(user):
            return {'a' * 64: {'connector_id': d.connector, 'runtime_id': 'codex'}}
        async def request(connector, method, params, **kwargs):
            calls.append(method)
            if method == 'codexUsage.consume':
                await asyncio.sleep(0)
                return {'outcome': 'reset'}
            return {'status': 'available', 'runningExecutions': executions, 'fetchedAt': (now + offset) * 1000,
                    # A-8a (67e476dc): automatic consumption needs the verified credential identity.
                    'consumptionIdentity': {'accountKey': 'a' * 64, 'accountId': 'workspace-a', 'userId': 'user-a'},
                    **({'ageSeconds': age} if age is not None else {}),
                    'windows': [{'kind': 'weekly', 'resetTimeSource': 'provider', 'remainingPercent': 0,
                                 'resetsAt': (now + 4 * 86400) * 1000}],
                    'resetCredits': {'available': 1, 'credits': [{'id': 'clock-card', 'status': 'available'}]}}
        service = CodexCreditsService(d.store, SimpleNamespace(request=request), clock=lambda: now)
        service.sources = sources
        await d.store.set_ai_preferences(d.user, {'autoConsumeResetCredit': True})
        await asyncio.gather(service.automatic(d.user), service.automatic(d.user))
        await service.automatic(d.user)
        assert calls.count('codexUsage.consume') == expected
        assert len(await d.store.notifications(d.user)) == expected
    asyncio.run(run())
