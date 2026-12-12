"""Real PostgreSQL receipt-boundary checks; NOT model execution acceptance.
Run under aa-task-run with a disposable AGENT_SERVER_TEST_DB_URL only.
"""
import asyncio
from conftest import _isolate_shared_database  # noqa: F401; existing destructive test-DB guard
from test_connector_deletion import api, create_device, create_project, add_session  # noqa: F401
from agent_server.services.session_run import SessionRunService
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from agent_server.infra.db.schema import session_runtime_event_receipts as receipts


def setup(api):
    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, 'receipt-boundaries')
    a = add_session(client, device, project, 'receipt-a')
    b = add_session(client, device, project, 'receipt-b')
    store = client.app.state.store
    return SessionRunService(store, None, None), store, a, b


def test_two_service_instances_concurrent_claim_has_one_winner(api):
    service, store, a, _ = setup(api)
    other = SessionRunService(store, None, None)
    async def exercise():
        outcomes = await asyncio.gather(*[(service if i % 2 else other)._claim_client_message(a, 'concurrent-id', 'digest') for i in range(16)])
        assert outcomes.count('claimed') == 1, outcomes
        assert outcomes.count('duplicate') == 15, outcomes
        async with store._engine.connect() as conn:
            assert len((await conn.execute(select(receipts).where(receipts.c.session_id == a))).all()) == 1
    asyncio.run(exercise())


def test_same_id_separate_sessions_are_independent(api):
    service, _, a, b = setup(api)
    async def exercise():
        assert await service._claim_client_message(a, 'same-id', 'digest-a') == 'claimed'
        assert await service._claim_client_message(b, 'same-id', 'digest-b') == 'claimed'
    asyncio.run(exercise())


def test_content_conflict_survives_new_service_instance(api):
    service, store, a, _ = setup(api)
    async def exercise():
        assert await service._claim_client_message(a, 'same-id', 'digest-a') == 'claimed'
        assert await SessionRunService(store, None, None)._claim_client_message(a, 'same-id', 'digest-b') == 'conflict'
    asyncio.run(exercise())


def test_transaction_error_before_claim_does_not_poison_other_session(api):
    service, _, a, _ = setup(api)
    async def exercise():
        try:
            await service._claim_client_message('nonexistent-session', 'same-id', 'digest')
        except IntegrityError:
            pass
        else:
            raise AssertionError('foreign key must reject nonexistent session')
        assert await service._claim_client_message(a, 'same-id', 'digest') == 'claimed'
    asyncio.run(exercise())
