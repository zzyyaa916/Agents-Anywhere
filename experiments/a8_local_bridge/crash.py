"""Private subprocess test control. No replay, automatic turn restart, or persistent bridge config."""
import asyncio
import json
import secrets
import sys


class ProcessBridge:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        if self.process.returncode is None:
            self.process.kill()
            await self.process.wait()

    @classmethod
    async def launch(cls, origin, *, port=0):
        instance = cls()
        instance.process = await asyncio.create_subprocess_exec(
            sys.executable, '-m', 'experiments.a8_local_bridge.crash_worker', origin, str(port),
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        try:
            async with asyncio.timeout(10):
                line = await instance.process.stdout.readline()
                if not line:
                    await instance.process.wait()
                    raise RuntimeError('isolated bridge startup failed')
                row = json.loads(line)
        except BaseException:
            if instance.process.returncode is None:
                instance.process.kill()
                await instance.process.wait()
            raise
        instance.port, instance.nonce, instance.epoch = row['port'], row['nonce'], row['epoch']
        return instance

    def _send(self, method, *args):
        if self.process.returncode is None:
            try:
                self.process.stdin.write((json.dumps({'method': method, 'args': args}) + '\n').encode())
            except (BrokenPipeError, ConnectionResetError):
                pass

    async def barrier(self):
        self._send('barrier')
        async with asyncio.timeout(5):
            state = json.loads(await self.process.stdout.readline())
            if set(state) != {'port', 'epoch', 'nonce'} or state['port'] != self.port:
                raise RuntimeError('private worker state invalid')
            self.epoch, self.nonce = state['epoch'], state['nonce']
            return state

    def register_host(self, pid):
        self._send('register_host', pid)

    def authorize_thread(self, epoch, thread):
        self._send('authorize_thread', epoch, thread)

    def started(self, epoch, thread, turn, *, attempt):
        self._send('started', epoch, thread, turn, attempt)

    def finished(self, *args):
        self._send('finished', *args)

    def waiting(self, *args):
        self._send('waiting', *args)

    def invalidate_identity(self):
        self._send('invalidate_identity')

    def revoke_thread(self, thread):
        self._send('revoke_thread', thread)

    async def reset_host(self):
        self._send('reset_host')
        if self.process.returncode is None:
            await self.barrier()  # The worker, not the controller, owns the new epoch/nonce.
        else:
            self.epoch, self.nonce = secrets.token_hex(16), secrets.token_urlsafe(32)
