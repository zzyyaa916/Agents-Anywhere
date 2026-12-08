"""TA-07 admitted diagnostic harness. Runs the unchanged test N times, each in a fresh
pytest process, sampling: process state (T = stopped), schedstat run delay, ctx switches,
cgroup cpu.stat, pg_stat_activity waits, Redis PING latency. Read-only on PG/Redis."""
import asyncio, json, os, subprocess, sys, time
from pathlib import Path

TEST = 'tests/test_backend_mvp.py::test_session_metadata_update_does_not_clear_unread_turn_end'
OUT = Path(sys.argv[1]); RUNS = int(sys.argv[2]); PLUGIN_DIR = sys.argv[3]
OUT.mkdir(parents=True, exist_ok=True)


def cgroup_cpu():
    rel = Path('/proc/self/cgroup').read_text().strip().split('::')[-1]
    try:
        return dict(l.split() for l in Path('/sys/fs/cgroup' + rel, 'cpu.stat').read_text().splitlines()) | {'cgroup': rel}
    except OSError:
        return {'cgroup': rel, 'cpu.stat': 'unreadable'}


def proc_sample(pid):
    tasks = Path(f'/proc/{pid}/task')
    states, delay = [], 0
    for t in tasks.iterdir():
        try:
            stat = (t / 'stat').read_text(); states.append(stat[stat.rindex(')') + 2])
            delay += int((t / 'schedstat').read_text().split()[1])
        except (OSError, ValueError):
            pass
    status = Path(f'/proc/{pid}/status').read_text()
    ctx = {l.split(':')[0]: int(l.split()[1]) for l in status.splitlines() if 'ctxt_switches' in l}
    return states, delay, ctx


async def sample(proc, record):
    import asyncpg, redis.asyncio as aioredis
    pg = await asyncpg.connect(os.environ['AGENT_SERVER_TEST_DB_URL'].replace('+asyncpg', ''))
    await pg.execute('SET default_transaction_read_only = on')
    rd = aioredis.Redis.from_url(os.environ['TA07_REDIS_URL'])
    stopped, waits, pings, prev_delay = 0, [], [], None
    max_delay_step = 0
    while proc.poll() is None:
        try:
            states, delay, ctx = proc_sample(proc.pid)
            if 'T' in states or 't' in states:
                stopped += 1
            if prev_delay is not None:
                max_delay_step = max(max_delay_step, delay - prev_delay)
            prev_delay, record['ctx'] = delay, ctx
            record['runDelayNsTotal'] = delay
        except OSError:
            pass
        t0 = time.monotonic(); await rd.ping(); pings.append((time.monotonic() - t0) * 1000)
        rows = await pg.fetch("select wait_event_type, wait_event, state, now()-query_start as age from pg_stat_activity "
                              "where datname=current_database() and pid<>pg_backend_pid() and state='active' "
                              "and wait_event_type is not null and wait_event_type<>'Client'")
        waits += [{'t': time.time(), **{k: str(v) for k, v in r.items()}} for r in rows]
        await asyncio.sleep(0.05)
    await pg.close(); await rd.aclose()
    record.update(stoppedSamples=stopped, maxRunDelayStepMs=round(max_delay_step / 1e6, 1),
                  pgActiveWaits=len(waits), pgWaitSamples=waits[:50],
                  redisPingMaxMs=round(max(pings, default=0), 2), redisPingSamples=len(pings))


def main():
    summary = []
    for i in range(1, RUNS + 1):
        lag = OUT / f'run{i:02d}.lag.jsonl'; lag.touch()
        env = dict(os.environ, TA07_LAG_FILE=str(lag), PYTHONPATH=PLUGIN_DIR)
        argv = [sys.executable, '-m', 'pytest', '-q', '-s', '-p', 'no:cacheprovider', '-p', 'ta07_lagprobe', TEST]
        record = {'run': i, 'argv': argv, 'cpuBefore': cgroup_cpu(), 'startUTC': time.strftime('%FT%TZ', time.gmtime())}
        t0 = time.monotonic()
        with open(OUT / f'run{i:02d}.log', 'wb') as log:
            proc = subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT, env=env)
            asyncio.run(sample(proc, record))
            record['exitCode'] = proc.wait()
        record['wallS'] = round(time.monotonic() - t0, 2); record['cpuAfter'] = cgroup_cpu()
        text = (OUT / f'run{i:02d}.log').read_text(errors='replace')
        record['notificationElapsedMs'] = [float(x.split('elapsed_ms=')[1].split()[0]) for x in text.splitlines() if 'elapsed_ms=' in x]
        lags = [json.loads(l)['lagMs'] for l in lag.read_text().splitlines()]
        record['loopLagOver100ms'] = len(lags); record['loopLagMaxMs'] = max(lags, default=0)
        summary.append(record)
        print(json.dumps({k: record[k] for k in ('run', 'exitCode', 'wallS', 'stoppedSamples', 'loopLagMaxMs', 'maxRunDelayStepMs', 'pgActiveWaits', 'redisPingMaxMs')}), flush=True)
    (OUT / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    return 0 if all(r['exitCode'] == 0 for r in summary) else 1


raise SystemExit(main())
