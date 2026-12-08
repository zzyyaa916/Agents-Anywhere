"""Unmodified native process fixture; only synthetic auth and isolated HOME, never user sessions."""
from __future__ import annotations

import asyncio
import json
import os
import signal
from datetime import UTC, datetime
from pathlib import Path

from experiments.a8_local_bridge.support import fake_tokens

BINARY = Path(os.environ.get('AA_BRIDGE_NATIVE_BINARY') or '/opt/ai-runtimes/codex')


class Native:
    def __init__(self, directory: Path, direct_origin: str, bridge=None, *, synthetic_chatgpt=False):
        self.directory, self.direct_origin, self.bridge = directory, direct_origin, bridge
        self.synthetic_chatgpt = synthetic_chatgpt
        self.process = None
        self.reader = None
        self.pending = {}
        self.counter = 0
        self.live = {}
        self.completed = {}
        self.starts = []
        self.deltas = 0
        self.command_successes = 0
        self.failure_categories = []
        self.retry_notifications = 0
        self.epoch = bridge.epoch if bridge else None

    async def __aenter__(self):
        self.directory.mkdir(parents=True)
        home = self.directory / 'codex'
        home.mkdir()
        self.original_config = b'model="aa-fixture"\n'
        base = (f'http://127.0.0.1:{self.bridge.port}/aa/{self.bridge.nonce}'
                if self.bridge else self.direct_origin)
        # Process-scoped overrides leave no dead bridge URL after controller SIGKILL.
        (home / 'config.toml').write_bytes(self.original_config)
        overrides = ['-c', 'openai_base_url=' + json.dumps(base),
                     '-c', 'chatgpt_base_url=' + json.dumps(self.direct_origin),
                     '-c', 'cli_auth_credentials_store="file"']
        tokens = fake_tokens()
        if self.synthetic_chatgpt:
            auth = {'auth_mode': 'chatgpt', 'tokens': {**tokens, 'id_token': tokens['access_token'],
                    'refresh_token': 'synthetic-never-refresh'}, 'last_refresh': datetime.now(UTC).isoformat()}
        else:
            auth = {'OPENAI_API_KEY': 'synthetic-api-key-only'}
        (home / 'auth.json').write_text(json.dumps(auth))
        env = {'PATH': '/usr/bin:/bin', 'HOME': str(self.directory), 'CODEX_HOME': str(home),
               'TZ': 'Asia/Shanghai', 'CODEX_EXEC_SERVER_PATH': '/opt/ai-runtimes/codex-exec-server',
               'CODEX_CODE_MODE_HOST_PATH': '/opt/ai-runtimes/codex-code-mode-host'}
        self.process = await asyncio.create_subprocess_exec(str(BINARY), *overrides, 'app-server', cwd=self.directory,
            env=env, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, start_new_session=True)
        if self.bridge:
            self.bridge.register_host(self.process.pid)
        self.reader = asyncio.create_task(self._read())
        try:
            await self.rpc('initialize', {'clientInfo': {'name': 'aa-isolated-bridge', 'version': '1'},
                                          'capabilities': {'experimentalApi': True}})
            self.process.stdin.write(b'{"method":"initialized"}\n')
            await self.process.stdin.drain()
        except BaseException:
            await self.close()
            raise
        return self

    async def __aexit__(self, *args):
        await self.close()

    async def close(self):
        if self.process and self.process.returncode is None:
            try:
                os.killpg(self.process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            await asyncio.wait_for(self.process.wait(), 10)
        if self.reader:
            self.reader.cancel()
            await asyncio.gather(self.reader, return_exceptions=True)
        if self.bridge and self.bridge.epoch == self.epoch:
            await self.bridge.reset_host()
        self.live.clear()
        # No user configuration was touched; restore only this fixture's own file.
        (self.directory / 'codex/config.toml').write_bytes(self.original_config)

    async def _read(self):
        while line := await self.process.stdout.readline():
            row = json.loads(line)
            if 'id' in row and row['id'] in self.pending:
                future = self.pending.pop(row['id'])
                if not future.done():
                    future.set_result(row)
                continue
            method = row.get('method', '')
            params = row.get('params') or {}
            thread = params.get('threadId')
            turn = (params.get('turn') or {}).get('id')
            if method == 'error' and params.get('willRetry') is True:
                self.retry_notifications += 1
            if method == 'turn/started':
                self.live[thread] = turn
                self.starts.append((thread, turn))
                if self.bridge:
                    self.bridge.started(self.epoch, thread, turn, attempt=turn)
            elif method == 'turn/completed':
                self.completed[turn] = (params.get('turn') or {}).get('status')
                error = (params.get('turn') or {}).get('error') or {}
                message = str(error.get('message', '')).lower()
                self.failure_categories.append([word for word in ('auth', 'account', 'workspace', 'model', 'token', '401', '403', 'refresh', 'provider', 'routing', 'stream', 'disconnect', 'websocket', 'handshake', 'http', 'connection', 'invalid', 'decode', 'certificate', 'request', 'timeout', 'denied') if word in message])
                self.live.pop(thread, None)
                if self.bridge:
                    self.bridge.finished(self.epoch, thread, turn)
            elif method == 'account/updated' and self.bridge:
                self.bridge.invalidate_identity()
            elif method == 'item/agentMessage/delta':
                self.deltas += 1  # Never retain message text.
            elif method == 'item/completed':
                item = params.get('item') or {}
                if item.get('type') == 'commandExecution' and item.get('exitCode') == 0:
                    self.command_successes += 1
            elif method.endswith('/requestApproval') and 'id' in row:
                if self.bridge and thread in self.live:
                    self.bridge.waiting(self.epoch, thread, self.live[thread])
                self.process.stdin.write((json.dumps({'id': row['id'], 'result': {'decision': 'decline'}}) + '\n').encode())
                await self.process.stdin.drain()

    async def rpc(self, method, params):
        self.counter += 1
        identifier = self.counter
        future = asyncio.get_running_loop().create_future()
        self.pending[identifier] = future
        self.process.stdin.write((json.dumps({'id': identifier, 'method': method, 'params': params}) + '\n').encode())
        await self.process.stdin.drain()
        result = await asyncio.wait_for(future, 15)
        if 'error' in result:
            raise RuntimeError('native RPC rejected ' + method)  # No upstream URLs or credential-bearing context.
        return result['result']

    async def thread(self):
        result = await self.rpc('thread/start', {'cwd': str(self.directory), 'approvalPolicy': 'never',
                                               'sandbox': 'read-only', 'ephemeral': False})
        thread = result['thread']['id']
        if self.bridge:
            self.bridge.authorize_thread(self.epoch, thread)
        return thread

    async def start(self, thread):
        result = await self.rpc('turn/start', {'threadId': thread,
            'input': [{'type': 'text', 'text': 'Return a synthetic isolated fixture reply.'}]})
        return result['turn']['id']

    async def wait(self, turn, timeout=15):
        async with asyncio.timeout(timeout):
            while turn not in self.completed:
                if self.reader.done():
                    await self.reader
                await asyncio.sleep(0.005)
        return self.completed[turn]

    async def restore_direct_when_idle(self, thread):
        if thread in self.live:
            return False
        await self.rpc('thread/unsubscribe', {'threadId': thread})
        await self.rpc('thread/resume', {'threadId': thread, 'config': {'openai_base_url': self.direct_origin}})
        if self.bridge:
            self.bridge.revoke_thread(thread)
        return True
