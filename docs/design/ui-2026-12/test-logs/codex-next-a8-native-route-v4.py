"""Unmodified Codex + synthetic local model: inspect native per-request execution IDs."""
import asyncio
import contextlib
import json
import os
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

requests = []


class Model(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', '0'))))
        metadata = self.headers.get('x-codex-turn-metadata')
        requests.append({'path': self.path, 'headerNames': list(self.headers),
                         'session_id': self.headers.get('session_id'),
                         'turnMetadata': json.loads(metadata) if metadata else None,
                         'bodyKeys': list(body),
                         'metadata': body.get('metadata'),
                         'bearerMatchesSyntheticNonce': self.headers.get('Authorization') == 'Bearer aa-route-fixture-only'})
        if len(requests) > 5:
            self.send_response(429)
            self.end_headers()
            return
        response = {'id': 'resp_fixture', 'object': 'response', 'created_at': int(time.time()),
                    'status': 'completed', 'model': 'aa-fixture', 'output': [{
                        'id': 'msg_fixture', 'type': 'message', 'status': 'completed', 'role': 'assistant',
                        'content': [{'type': 'output_text', 'text': 'synthetic model reply', 'annotations': []}]}],
                    'usage': {'input_tokens': 1, 'output_tokens': 1, 'total_tokens': 2}}
        data = ('event: response.completed\ndata: ' + json.dumps({'type': 'response.completed', 'response': response}) + '\n\n').encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


async def main():
    model = ThreadingHTTPServer(('127.0.0.1', 0), Model)
    model_thread = threading.Thread(target=model.serve_forever, daemon=True)
    model_thread.start()
    try:
        with tempfile.TemporaryDirectory(prefix='aa-native-route-') as directory:
            root = Path(directory)
            home = root / 'codex'
            home.mkdir()
            (home / 'config.toml').write_text(
                f'model="aa-fixture"\nmodel_provider="openai"\n[model_providers.aa-route]\n'
                f'name="AA isolated route"\nbase_url="http://127.0.0.1:{model.server_port}/v1"\n'
                'wire_api="responses"\nrequires_openai_auth=false\nexperimental_bearer_token="aa-route-fixture-only"\n')
            env = {'PATH': '/usr/bin:/bin', 'HOME': directory, 'CODEX_HOME': str(home), 'TZ': 'Asia/Shanghai'}
            process = await asyncio.create_subprocess_exec('/opt/ai-runtimes/codex', 'app-server',
                cwd=directory, env=env, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL)
            pending, events = {}, []
            sequence = 0

            async def read():
                while line := await process.stdout.readline():
                    row = json.loads(line)
                    if 'id' in row and row['id'] in pending:
                        pending.pop(row['id']).set_result(row)
                    elif 'method' in row:
                        events.append(row)

            reader = asyncio.create_task(read())

            async def rpc(method, params):
                nonlocal sequence
                sequence += 1
                future = asyncio.get_running_loop().create_future()
                pending[sequence] = future
                process.stdin.write((json.dumps({'id': sequence, 'method': method, 'params': params}) + '\n').encode())
                await process.stdin.drain()
                result = await asyncio.wait_for(future, 15)
                if 'error' in result:
                    raise RuntimeError(str(result['error']))
                return result['result']

            async def until(predicate):
                async with asyncio.timeout(15):
                    while not predicate():
                        await asyncio.sleep(0.01)

            try:
                await rpc('initialize', {'clientInfo': {'name': 'aa-route-proof', 'version': '1'},
                                         'capabilities': {'experimentalApi': True}})
                process.stdin.write(b'{"method":"initialized"}\n')
                await process.stdin.drain()
                reply = await rpc('thread/start', {'cwd': directory, 'approvalPolicy': 'never',
                                                   'sandbox': 'read-only', 'ephemeral': False, 'modelProvider': 'aa-route'})
                thread_id = reply['thread']['id']
                await rpc('turn/start', {'threadId': thread_id, 'input': [{'type': 'text', 'text': 'Return synthetic text.'}]})
                await until(lambda: any(row['method'] == 'turn/completed' for row in events))
                before = len([row for row in events if row['method'] == 'turn/started'])
                await rpc('thread/goal/set', {'threadId': thread_id, 'objective': 'Continue until goal is explicitly complete.',
                                              'status': 'active'})
                await until(lambda: len(requests) >= 3 and len([row for row in events if row['method'] == 'turn/started']) >= before + 2)
                await rpc('thread/goal/set', {'threadId': thread_id, 'status': 'paused'})
                starts = [row['params'] for row in events if row['method'] == 'turn/started']
                print(json.dumps({'realNative': True, 'supplier': 'local synthetic only', 'threadId': thread_id,
                    'starts': starts, 'requests': requests, 'ordinaryTurnObserved': before >= 1,
                    'autonomousGoalTurnsObserved': len(starts) - before,
                    'officialInstallationChanged': False, 'realAccountOrDebit': False,
                    'globalDefaultProvider': 'openai', 'selectedThreadProvider': reply.get('modelProvider')}, indent=2), flush=True)
                assert len(requests) >= 3
                assert all(row['bearerMatchesSyntheticNonce'] for row in requests)
                native_ids = {row['turn']['id'] for row in starts}
                assert all(row['turnMetadata']['turn_id'] in native_ids
                           and row['turnMetadata']['thread_id'] == thread_id for row in requests)
                assert sum(row['turnMetadata'].get('turn_trigger') == 'goal' for row in requests) >= 2
            finally:
                if process.returncode is None:
                    process.terminate()
                    await asyncio.wait_for(process.wait(), 10)
                reader.cancel()
                await asyncio.gather(reader, return_exceptions=True)
    finally:
        model.shutdown()
        model.server_close()
        model_thread.join(2)


asyncio.run(main())
