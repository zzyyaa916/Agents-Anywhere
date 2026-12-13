"""Extend existing TA03: two real Servers/PG/Redis; synthetic runtime over real WS."""
import asyncio, importlib.util, json, os, pathlib, sys
import httpx, websockets

root = pathlib.Path(__file__).resolve().parent.parent
repo = root / 'ui-pr1-msg002'
spec = importlib.util.spec_from_file_location('ta03', repo / 'experiments/pr1_integrated/ta03_dual_server.py')
ta = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ta)
original = ta.run_checks


async def run_checks(redis, env):
    await original(redis, env)
    from agent_server.infra.repositories.facade import Store
    from sqlalchemy import select
    from agent_server.infra.db.schema import client_message_receipts as receipts
    store = Store()
    async with httpx.AsyncClient(timeout=20) as client:
        login = await client.post(ta.A + '/api/v2/auth/login', json={'email': 'ta03@example.com', 'password': 'ta03-password'})
        login.raise_for_status()
        user = {'Authorization': 'Bearer ' + login.json()['accessToken']}
        cr = (await client.post(ta.A + '/api/v2/connectors', headers=user, json={'name': 'initial-protocol'})).json()
        device = cr['connector']['id']
        token = await client.post(ta.B + '/api/v2/connector/auth', headers={'Authorization': f"Connector {device}:{cr['connectorToken']}"})
        token.raise_for_status()
        ws = await websockets.connect(ta.A.replace('http', 'ws') + '/api/v2/connector/ws',
            additional_headers={'Authorization': 'Bearer ' + token.json()['accessToken'], 'x-connector-instance-id': 'initial-host'})
        frames = []
        replies = []
        control_methods = []
        arrived, ack = asyncio.Event(), asyncio.Event()

        async def respond_create(frame):
            await ack.wait()
            p = frame['params']
            result = {'sessionId': p['sessionId'], 'runtime': p['runtime'], 'runtimeId': p['runtimeId'],
                      'externalSessionId': 'synthetic-' + p['sessionId'], 'created': True, 'messageAccepted': True}
            await ws.send(json.dumps({'type': 'response', 'id': frame['id'], 'ok': True, 'result': result}))

        async def runtime():
            async for raw in ws:
                frame = json.loads(raw)
                if frame.get('type') != 'request':
                    continue
                if frame['method'] == 'runtime.discover':
                    await ws.send(json.dumps({'type': 'response', 'id': frame['id'], 'ok': True,
                                              'result': {'runtimeTypes': []}}))
                    continue
                p = frame['params']
                if frame['method'] == 'session.create':
                    frames.append(frame)
                    arrived.set()
                    # Real Connector's RPC reader schedules requests concurrently.
                    # A delayed creation ACK must not stop state/capability reads.
                    replies.append(asyncio.create_task(respond_create(frame)))
                    continue
                elif frame['method'] == 'session.state':
                    control_methods.append(frame['method'])
                    result = {'state': {**p, 'status': 'running', 'selections': {}, 'metadata': {}}}
                elif frame['method'] == 'session.capabilities':
                    control_methods.append(frame['method'])
                    result = {'capabilitySet': {'revision': 1, 'capabilities': []}}
                else:
                    raise AssertionError('unexpected RPC during durable replay: ' + frame['method'])
                await ws.send(json.dumps({'type': 'response', 'id': frame['id'], 'ok': True, 'result': result}))

        task = asyncio.create_task(runtime())
        try:
            await asyncio.sleep(1)
            owner = (await store.get_connector(device)).userId
            project = await store.create_project(user_id=owner, connector_id=device, name='initial-protocol',
                workspace_path='/work/initial-protocol', manually_created=True)
            payload = dict(connectorId=device, projectId=project.id, runtime='codex', content='initial over real routed WS', clientMessageId='initial-same')
            pending = asyncio.create_task(client.post(ta.B + '/api/v2/sessions/create-and-start', headers=user, json=payload))
            await asyncio.wait_for(arrived.wait(), 10)
            sid = frames[0]['params']['sessionId']
            async with store.engine.connect() as conn:
                receipt = (await conn.execute(select(receipts).where(receipts.c.session_id == sid))).mappings().one()
            ta.check('initial receipt exists before routed Connector ACK', receipt['state'] == 'claimed' and receipt['phase'] == 'sending'
                     and bool(receipt['work_id']) and bool(receipt['lifecycle_attempt_id']))
            message = dict(content=payload['content'], clientMessageId=payload['clientMessageId'])
            racing = await client.post(ta.A + f'/api/v2/sessions/{sid}/runtime/messages', headers=user, json=message)
            ta.check('second actual Server refuses pending initial dispatch', racing.status_code == 409 and len(frames) == 1,
                     status=racing.status_code)
            ack.set()
            first = await pending
            ta.check('initial create routed B to Connector owned by A', first.status_code == 200, status=first.status_code)
            first.raise_for_status()
            replays = await asyncio.gather(*[client.post(base + f'/api/v2/sessions/{sid}/runtime/messages', headers=user, json=message)
                for base in [ta.A, ta.B] for _ in range(4)])
            ta.check('8 concurrent cross-Server initial replays return original ACK without another RPC',
                all(r.status_code == 200 and r.json()['result'] == first.json()['connectorResult'] for r in replays) and len(frames) == 1,
                statuses=[r.status_code for r in replays], rpcFrames=len(frames))
            conflict = await client.post(ta.A + f'/api/v2/sessions/{sid}/runtime/messages', headers=user,
                json={**message, 'content': 'different'})
            ta.check('cross-Server initial content conflict', conflict.status_code == 409 and conflict.json()['detail']['code'] == 'client_message_conflict')
            second = await client.post(ta.A + '/api/v2/sessions/create-and-start', headers=user, json=payload)
            ta.check('same client ID on a different created session is independent', second.status_code == 200
                     and second.json()['session']['id'] != sid and len(frames) == 2, status=second.status_code, rpcFrames=len(frames))
            ta.check('real HTTP response publications also exercised state/capability RPC',
                     'session.state' in control_methods and 'session.capabilities' in control_methods,
                     publicationRPCs=len(control_methods))
        finally:
            ack.set()
            if 'pending' in locals():
                pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)
            await asyncio.gather(*replies, return_exceptions=True)
            await ws.close()
            outcomes = await asyncio.gather(task, return_exceptions=True)
            errors = [str(x) for x in outcomes if isinstance(x, Exception) and not isinstance(x, websockets.ConnectionClosed)]
            ta.check('synthetic runtime reader completed without hidden errors', not errors, errors=errors)
            await store.close()


ta.run_checks = run_checks
logdir = sys.argv[1]
os.makedirs(logdir, exist_ok=True)
try:
    asyncio.run(ta.main(ta.server_env(), logdir))
except Exception as exc:
    ta.check('extended harness completed', False, error=f'{type(exc).__name__}: {exc}')
ok = bool(ta.checks) and all(x['ok'] for x in ta.checks)
pathlib.Path(logdir, 'receipt.json').write_text(json.dumps({'ok': ok, 'checks': ta.checks,
    'kind': 'real Server processes/HTTP/WS/Redis/PostgreSQL; synthetic runtime ACKs, not model execution'}, indent=2) + '\n')
raise SystemExit(0 if ok else 1)
