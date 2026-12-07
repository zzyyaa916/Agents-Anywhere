"""Bounded desktop observations for the existing joint runner; never an account-proof producer."""
from __future__ import annotations

import asyncio
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path

import psutil

ID = re.compile(r'[A-Za-z0-9_-]{1,128}\Z')


def identifier(value):
    return value if isinstance(value, str) and ID.fullmatch(value) else None


@dataclass(frozen=True)
class ProcessIdentity:
    pid: int
    created: float
    executable: str

    @classmethod
    def read(cls, pid):
        process = psutil.Process(pid)
        return cls(process.pid, process.create_time(), str(Path(process.exe()).resolve()))

    def current(self):
        try:
            return self == self.read(self.pid) and psutil.Process(self.pid).status() != psutil.STATUS_ZOMBIE
        except (psutil.Error, OSError):
            return False

    def public(self):
        return {'pid': self.pid, 'created': self.created, 'executable': self.executable}


def owned_host_candidates(root, expected_native, profile):
    """Report registered desktop descendants, not a guess that an IPC router performs inference."""
    if not root.current():
        raise ValueError('registered desktop process changed')
    process = psutil.Process(root.pid)
    if Path(process.cwd()).resolve() != (profile / 'workspace').resolve():
        raise ValueError('desktop was not launched in the owned test workspace')
    if process.username().casefold() != psutil.Process().username().casefold():
        raise ValueError('desktop belongs to a different Windows user')
    children = process.children(recursive=True)
    if len(children) > 64:
        raise ValueError('owned desktop process bound exceeded')
    result = []
    for child in children:
        observed = ProcessIdentity.read(child.pid)
        if Path(observed.executable) != expected_native.resolve() or not observed.current():
            continue
        # Connections are metadata only: do not inspect process environment or model payloads.
        connections = child.net_connections(kind='tcp')
        peers = [{'localPort': item.laddr.port, 'remotePort': item.raddr.port, 'state': item.status}
                 for item in connections if item.raddr]
        if not observed.current() or root.pid not in [parent.pid for parent in child.parents()]:
            raise ValueError('native process changed during observation')
        result.append({**observed.public(), 'tcpMetadata': peers, 'actualInferenceAccountProved': False})
    if not root.current():
        raise ValueError('desktop exited during observation')
    return result


class DesktopObservation:
    def __init__(self, authorized_threads):
        if not 0 < len(authorized_threads) <= 32 or any(not identifier(v) for v in authorized_threads):
            raise ValueError('explicit test-managed thread list required')
        self.threads = frozenset(authorized_threads)
        self.records = []
        self.active = {}
        self.revoked = set()
        self.sequence = 0
        self.epoch = 0

    def record(self, kind, **fields):
        if len(self.records) >= 2048:
            raise ValueError('desktop observation bound exceeded')
        self.sequence += 1
        self.records.append({'kind': kind, 'sequence': self.sequence, 'observedMonotonic': time.monotonic(),
                             'observationEpoch': self.epoch, **fields})

    async def follower_event(self, event):
        thread = event.thread
        if thread.thread_id not in self.threads:
            return
        # Never serialize conversationState, patches, text, credentials, or prompt/output content.
        self.record('ipc-follow', threadId=thread.thread_id, ownerClientId=identifier(thread.owner_client_id),
                    followStatus=thread.status if thread.status in {'following', 'no_owner', 'unreachable', 'owner_lost', 'offline'} else 'unknown',
                    revision=thread.revision if type(thread.revision) is int else None)

    def native_event(self, epoch, message):
        if epoch != self.epoch or not isinstance(message, dict):
            return
        params = message.get('params')
        if not isinstance(params, dict):
            return
        method = message.get('method')
        if method == 'account/updated':
            self.revoked.update(self.active.items())
            self.active.clear()
            self.record('authentication-invalidated')
            return
        thread = params.get('threadId')
        turn = params.get('turn')
        if thread not in self.threads or not isinstance(turn, dict) or not identifier(turn.get('id')):
            return
        if method == 'turn/started':
            if (thread, turn['id']) in self.revoked:
                return
            self.active[thread] = turn['id']
            self.record('native-start', threadId=thread, turnId=turn['id'])
        elif method == 'turn/completed' and self.active.get(thread) == turn['id']:
            self.active.pop(thread)
            self.record('native-terminal', threadId=thread, turnId=turn['id'],
                        status=turn.get('status') if turn.get('status') in {'completed', 'interrupted', 'failed'} else 'unknown')

    def disconnected(self):
        self.revoked.clear()
        self.active.clear()
        self.epoch += 1
        self.record('disconnected')

    def receipt(self):
        return {'windowsActual': os.name == 'nt', 'observations': self.records,
                'executionAccountProved': False,
                'results': {key: {'status': 'BLOCKED', 'reason': 'Observations alone do not prove desktop execution/account binding.'}
                            for key in ('desktop', 'owner_follower', 'websocket', 'goal')}}


async def observe_follower(client, observer, duration):
    from connector.runtimes.codex.ipc.follower import ThreadFollower

    if client.allow_router or not 0 < duration <= 300:
        raise ValueError('observation cannot create a router or wait without a bound')
    follower = ThreadFollower(client)
    follower.attach()
    unsubscribe = follower.add_listener(observer.follower_event)
    try:
        async with asyncio.timeout(duration + 20):
            await client.start()
            await client.wait_until_initialized(timeout=10)
            for thread in observer.threads:
                await follower.follow(thread)
            await asyncio.sleep(duration)
    finally:
        unsubscribe()
        follower.detach()
        try:
            await asyncio.wait_for(client.stop(), 10)
        finally:
            observer.disconnected()
