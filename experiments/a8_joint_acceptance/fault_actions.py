"""Faults act only on a live OwnedCommand job/process group held by this executor."""
import asyncio
import time

import psutil

from experiments.a8_joint_acceptance.desktop_observation import ProcessIdentity
from experiments.a8_joint_acceptance.owned_process import OwnedCommand


class OwnedFaultTarget:
    def __init__(self, command, expected_executable):
        if not isinstance(command, OwnedCommand) or command.closed:
            raise ValueError('a held test launcher handle is required; PID files cannot authorize termination')
        self.command = command
        self.identity = ProcessIdentity.read(command.process.pid)
        if self.identity.executable != str(expected_executable.resolve()):
            raise ValueError('registered test executable mismatch')

    def kill(self):
        started = time.monotonic()
        if not self.identity.current():
            raise ValueError('registered process identity changed; refuse PID fallback')
        children = psutil.Process(self.identity.pid).children(recursive=True)
        registered = [self.identity, *[ProcessIdentity.read(p.pid) for p in children]]
        restored = self.command.terminate_tree()
        remaining = [p.public() for p in registered if p.current()]
        return {'action': 'terminate-held-test-job', 'startedMonotonic': started,
                'finishedMonotonic': time.monotonic(), 'registered': [p.public() for p in registered],
                'remaining': remaining, 'restored': restored and not remaining,
                'status': 'PASS' if restored and not remaining else 'FAIL',
                'scope': 'owned process termination only; not proof of model recovery, replay safety, or OAuth'}


async def disconnect_follower(client, expected_home):
    if client.codex_home.resolve() != expected_home.resolve() or client.allow_router:
        raise ValueError('only the isolated follower connection may be closed')
    await asyncio.wait_for(client.stop(), 10)
    return {'action': 'close-owned-ipc-follower', 'closed': not client.connected,
            'scope': 'IPC follower disconnection; not native model network failure'}
