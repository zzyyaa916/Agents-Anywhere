"""SIGKILL actual bridge processes during unmodified native execution; no real supplier or card."""

import asyncio

import pytest

from experiments.a8_local_bridge.crash import ProcessBridge
from experiments.a8_local_bridge.native import Native
from experiments.a8_local_bridge.support import Supplier, serve


async def until(predicate):
    async with asyncio.timeout(20):
        while not predicate():
            await asyncio.sleep(0.01)



@pytest.mark.anyio
@pytest.mark.parametrize('mode', ['idle', 'stream', 'goal', 'concurrent', 'startup_failure'])
async def test_native_recovers_direct_after_actual_bridge_sigkill(tmp_path, mode):
    supplier = Supplier()
    async with (serve(supplier.app) as (origin, _),
                await ProcessBridge.launch(origin) as bridge,
                Native(tmp_path / mode, origin, bridge) as native):
        thread = await native.thread()
        await bridge.barrier()
        if mode == 'idle':
            assert await native.wait(await native.start(thread)) == 'completed'
        threads, turns = [thread], []
        if mode not in {'idle', 'startup_failure'}:
            supplier.model_delay = 0.6  # The bridge must die after an actual text delta, not before streaming.
            turns = [await native.start(thread)]
            if mode == 'goal':
                await native.rpc('thread/goal/set', {'threadId': thread, 'objective': 'Continue fixture.', 'status': 'active'})
            if mode == 'concurrent':
                threads += [await native.thread() for _ in range(2)]
                await bridge.barrier()
                turns += [await native.start(item) for item in threads[1:]]
            await until(lambda: native.deltas > 0 and supplier.requests >= len(threads))
        requests_before = supplier.requests
        retries_before = native.retry_notifications
        bridge.process.kill()  # SIGKILL: no Python finally, uvicorn shutdown, or bridge cleanup.
        assert await bridge.process.wait() == -9
        if mode == 'goal':
            await native.rpc('thread/goal/set', {'threadId': thread, 'status': 'paused'})
        if mode == 'startup_failure':
            turns = [await native.start(thread)]
        statuses, required_interrupt = [], 0
        for item, turn in zip(threads, turns, strict=False):
            try:
                statuses.append(await native.wait(turn, timeout=12))
            except TimeoutError:
                required_interrupt += 1
                await native.rpc('turn/interrupt', {'threadId': item, 'turnId': turn})
                statuses.append(await native.wait(turn))
        assert all(status in {'failed', 'interrupted'} for status in statuses)
        assert supplier.requests == requests_before, 'controller replayed an interrupted request'
        assert not native.live
        supplier.model_delay = 0.01
        for item in threads:
            assert await native.restore_direct_when_idle(item)
            turn = await native.start(item)  # Explicit NEW test work, never replay of the interrupted turn.
            assert turn not in turns
            assert await native.wait(turn) == 'completed'
        assert supplier.requests == requests_before + len(threads)
        assert (native.directory / 'codex/config.toml').read_bytes() == native.original_config
        print('HARD_CRASH', {'scenario': mode, 'signal': 'SIGKILL', 'interrupted': len(turns),
                             'statuses': statuses, 'native_retry_notifications': native.retry_notifications - retries_before,
                             'operator_interrupts_after_12s': required_interrupt,
                             'supplier_requests_before': requests_before,
                             'supplier_requests_after_recovery': supplier.requests,
                             'recovery': 'explicit idle override; same native host; new turns only'})


@pytest.mark.anyio
async def test_real_bridge_bind_failure_chooses_direct_before_work(tmp_path):
    import socket

    supplier = Supplier()
    async with serve(supplier.app) as (origin, _):
        with socket.socket() as occupied:
            occupied.bind(('127.0.0.1', 0))
            occupied.listen()
            with pytest.raises(RuntimeError, match='startup failed'):
                await ProcessBridge.launch(origin, port=occupied.getsockname()[1])
        async with Native(tmp_path / 'direct-fallback', origin) as native:
            thread = await native.thread()
            assert await native.wait(await native.start(thread)) == 'completed'
            assert supplier.requests == 1
            assert (native.directory / 'codex/config.toml').read_bytes() == native.original_config
        print('HARD_CRASH', {'scenario': 'actual_bind_failure', 'fallback': 'direct before any work'})


@pytest.mark.anyio
async def test_sigkill_connector_role_controller_leaves_no_bridge_override(tmp_path):
    import json
    import sys

    import psutil

    supplier = Supplier()
    supplier.model_gate.clear()
    directory = tmp_path / 'controller'
    children = []
    async with serve(supplier.app) as (origin, _):
        controller = await asyncio.create_subprocess_exec(
            sys.executable, '-m', 'experiments.a8_local_bridge.crash_controller', str(directory), origin,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        try:
            async with asyncio.timeout(15):
                row = json.loads(await controller.stdout.readline())
            children = [psutil.Process(row[key]) for key in ('native_pid', 'bridge_pid')]
            await until(lambda: supplier.requests > 0)
            controller.kill()
            assert await controller.wait() == -9
            async with asyncio.timeout(15):
                while any(child.is_running() and child.status() != psutil.STATUS_ZOMBIE for child in children):
                    await asyncio.sleep(0.05)
            assert (directory / 'codex/config.toml').read_bytes() == b'model="aa-fixture"\n'
            supplier.model_gate.set()
            async with Native(tmp_path / 'after-controller-crash', origin) as native:
                thread = await native.thread()
                assert await native.wait(await native.start(thread)) == 'completed'
            print('HARD_CRASH', {'scenario': 'SIGKILL isolated Connector-role controller',
                                 'native_and_bridge_exited': True, 'persistent_override': False,
                                 'production_connector_tested': False})
        finally:
            if controller.returncode is None:
                controller.kill()
                await controller.wait()
            for child in children:
                if child.is_running() and child.status() != psutil.STATUS_ZOMBIE:
                    child.kill()


@pytest.mark.anyio
async def test_native_and_bridge_sigkill_then_fresh_host_reconnect(tmp_path):
    supplier = Supplier()
    async with serve(supplier.app) as (origin, _):
        async with await ProcessBridge.launch(origin) as first, Native(tmp_path / 'first-host', origin, first) as native:
            thread = await native.thread()
            await first.barrier()
            assert await native.wait(await native.start(thread)) == 'completed'
            old_epoch, old_nonce = first.epoch, first.nonce
            native.process.kill()
            assert await native.process.wait() == -9
            first.process.kill()
            assert await first.process.wait() == -9
        async with await ProcessBridge.launch(origin) as second, Native(tmp_path / 'new-host', origin, second) as native:
            assert second.epoch != old_epoch and second.nonce != old_nonce
            thread = await native.thread()
            await second.barrier()
            assert await native.wait(await native.start(thread)) == 'completed'
            assert supplier.requests == 2
        print('HARD_CRASH', {'scenario': 'native and bridge SIGKILL then fresh reconnect',
                             'fresh_epoch_and_nonce': True, 'replayed_work': False})


@pytest.mark.anyio
async def test_private_worker_reset_reports_authoritative_epoch():
    supplier = Supplier()
    async with serve(supplier.app) as (origin, _), await ProcessBridge.launch(origin) as bridge:
        before = bridge.epoch
        await bridge.reset_host()
        state = await bridge.barrier()
        assert state is not None, 'private worker must return its authoritative reset state'
        assert state['epoch'] == bridge.epoch and state['nonce'] == bridge.nonce
        assert bridge.epoch != before


@pytest.mark.anyio
async def test_two_native_hosts_reuse_the_reset_private_worker(tmp_path):
    supplier = Supplier()
    epochs = []
    async with serve(supplier.app) as (origin, _), await ProcessBridge.launch(origin) as bridge:
        for index in range(2):
            async with Native(tmp_path / f'host-{index}', origin, bridge) as native:
                epochs.append(native.epoch)
                thread = await native.thread()
                await bridge.barrier()
                assert native.epoch == bridge.epoch
                assert await native.wait(await native.start(thread)) == 'completed'
        assert epochs[0] != epochs[1]
        assert supplier.requests == 2
