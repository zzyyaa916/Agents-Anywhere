"""Real CLI0.166.0 processes, local synthetic model and no real OAuth or cards."""
import asyncio
from contextlib import asynccontextmanager

import pytest

from experiments.a8_local_bridge.bridge import LocalBridge
from experiments.a8_local_bridge.native import BINARY, Native
from experiments.a8_local_bridge.support import Supplier, serve
from experiments.a8_local_bridge.test_bridge import identity, until


@asynccontextmanager
async def system():
    supplier = Supplier()
    async with serve(supplier.app) as (origin, _):
        bridge = LocalBridge(BINARY, test_targets=(origin, origin + '/usage'))
        async with serve(bridge.app) as (_, port):
            bridge.port = port
            yield supplier, bridge, origin


@pytest.mark.anyio
async def test_real_native_ordinary_stream_goal_and_concurrent_turns(tmp_path):
    async with system() as (supplier, bridge, origin):
        async with Native(tmp_path / 'native', origin, bridge) as native:
            thread = await native.thread()
            turn = await native.start(thread)
            assert await native.wait(turn) == 'completed'
            assert native.deltas >= 3
            await native.rpc('thread/goal/set', {'threadId': thread, 'objective': 'Continue this synthetic fixture goal.', 'status': 'active'})
            await until(lambda: len(supplier.turns) >= 3)
            await native.rpc('thread/goal/set', {'threadId': thread, 'status': 'paused'})
            await until(lambda: thread not in native.live)
            threads = [await native.thread() for _ in range(4)]
            turns = await asyncio.gather(*(native.start(item) for item in threads))
            assert await asyncio.gather(*(native.wait(item) for item in turns)) == ['completed'] * 4
            assert all(pair in native.starts for pair in supplier.turns)
            assert bridge.metrics['rejected_source'] == 0 and bridge.metrics['peak_inflight'] <= 8
        assert not bridge.candidates and not bridge.tasks


@pytest.mark.anyio
async def test_real_native_synthetic_oauth_snapshot_arrives_while_turn_is_running(tmp_path):
    async with system() as (supplier, bridge, origin):
        supplier.usage_gate.clear()
        supplier.model_gate.clear()
        async with Native(tmp_path / 'native', origin, bridge, synthetic_chatgpt=True) as native:
            thread = await native.thread()
            turn = await native.start(thread)
            try:
                async with asyncio.timeout(30):
                    while supplier.requests == 0 and turn not in native.completed:
                        await asyncio.sleep(0.01)
            except TimeoutError:
                pytest.fail(str((native.completed, native.failure_categories, supplier.paths, bridge.metrics)))
            assert supplier.requests > 0, (native.completed, native.failure_categories, supplier.paths, bridge.metrics)
            await asyncio.sleep(0.06)
            assert thread in native.live
            assert bridge.consumption_snapshot(thread, turn, identity()) is None
            supplier.usage_gate.set()
            await until(lambda: bridge.consumption_snapshot(thread, turn, identity()) is not None)
            assert thread in native.live
            assert await native.restore_direct_when_idle(thread) is False
            supplier.model_gate.set()
            assert await native.wait(turn) == 'completed'
            assert bridge.consumption_snapshot(thread, turn, identity()) is None


@pytest.mark.anyio
async def test_real_native_retry_tool_cancel_and_safe_direct_restore(tmp_path):
    async with (system() as (supplier, bridge, origin),
                Native(tmp_path / 'native', origin, bridge) as native):
        thread = await native.thread()
        supplier.failures = 1
        turn = await native.start(thread)
        assert await native.wait(turn) == 'completed'
        assert supplier.requests >= 2
        supplier.tool = True
        turn = await native.start(thread)
        assert await native.wait(turn) == 'completed'
        assert supplier.tool_sent and supplier.tool_output_observed and native.command_successes > 0
        supplier.tool = False
        supplier.model_gate.clear()
        turn = await native.start(thread)
        await until(lambda: bridge.inflight > 0)
        await native.rpc('turn/interrupt', {'threadId': thread, 'turnId': turn})
        assert await native.wait(turn) in {'interrupted', 'failed'}
        supplier.model_gate.set()
        await until(lambda: bridge.inflight == 0)
        assert await native.restore_direct_when_idle(thread)
        count = bridge.metrics['requests']
        turn = await native.start(thread)
        assert await native.wait(turn) == 'completed'
        assert bridge.metrics['requests'] == count, 'restored inference still traversed bridge'


@pytest.mark.anyio
async def test_real_native_restart_invalidates_previous_epoch(tmp_path):
    async with system() as (_supplier, bridge, origin):
        async with Native(tmp_path / 'first', origin, bridge) as native:
            thread = await native.thread()
            turn = await native.start(thread)
            assert await native.wait(turn) == 'completed'
            epoch = bridge.epoch
        assert bridge.epoch != epoch
        async with Native(tmp_path / 'second', origin, bridge) as native:
            assert not bridge.authorized
            thread = await native.thread()
            turn = await native.start(thread)
            assert await native.wait(turn) == 'completed'
            assert bridge.epoch != epoch and bridge.metrics['rejected_source'] == 0


@pytest.mark.anyio
async def test_real_native_direct_and_bridge_timings(tmp_path):
    import statistics
    import time

    import psutil

    results = {}
    async with system() as (_supplier, bridge, origin):
        for label, path in [('direct', None), ('bridge', bridge)]:
            async with Native(tmp_path / label, origin, path) as native:
                thread = await native.thread()
                times = []
                cpu_before = time.process_time()
                for _ in range(8):
                    before = time.perf_counter()
                    turn = await native.start(thread)
                    assert await native.wait(turn) == 'completed'
                    times.append((time.perf_counter() - before) * 1000)
                results[label] = {'median_turn_ms': round(statistics.median(times), 3),
                                  'max_turn_ms': round(max(times), 3),
                                  'harness_cpu_ms': round((time.process_time() - cpu_before) * 1000, 3),
                                  'native_rss_bytes': psutil.Process(native.process.pid).memory_info().rss}
                if path is None:
                    assert bridge.metrics['requests'] == 0
        results['harness_rss_bytes'] = psutil.Process().memory_info().rss
        print('SYNTHETIC_LOCAL_PERFORMANCE', results)
