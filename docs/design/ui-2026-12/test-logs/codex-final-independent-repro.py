"""Independent review cases for Claude 086b89a1. NOT RUN: task admission denied.

Run with an admitted Python/pytest, PYTHONPATH pointing to Claude server and
connector. No product patch, service writes, credentials or production debit.
The Windows case must run in the existing joint window on real NTFS.
"""
import asyncio
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize('field,value', [('event', []), ('event', {}), ('source', []), ('outcome', {})])
def test_r1_cx01_invalid_wire_enum_is_controlled(monkeypatch, field, value):
    from agent_server.services import connector_notifications as mod

    async def matches(*args, **kwargs):
        return True

    async def current(_):
        return 'A'

    monkeypatch.setattr(mod, '_session_matches_runtime', matches)
    store = SimpleNamespace(current_lifecycle_instance=current)
    handler = mod.ExecutionLifecycleNotificationHandler(store)
    params = dict(event='nativeStarted', sessionId='s', runtime='codex', runtimeId='codex',
                  instanceId='A', hostEpoch='A', nativeExecutionId='t', observationSeq=1, source='native')
    if field == 'outcome':
        params.update(event='terminal', executionBinding=dict(version=1, workId='w', attemptId='a'))
    params[field] = value
    with pytest.raises(mod.NotificationValidationError):
        asyncio.run(handler.apply(connector_id='c', method='session.executionLifecycle', params=params))


def test_r1_cx02_trust_must_be_rechecked_at_write(monkeypatch):
    from agent_server.core import execution_lifecycle as lc
    from agent_server.services import connector_notifications as mod

    async def matches(*args, **kwargs):
        return True

    monkeypatch.setattr(mod, '_session_matches_runtime', matches)

    class Store:
        def __init__(self):
            self.register = lc.record_native_start(None, accepted_at=0, instance_id='A', host_epoch='A',
                native_execution_id='old', observation_seq=1, trusted_instance='A')

        async def current_lifecycle_instance(self, _):
            return 'A'

        async def transition_execution_lifecycle(self, sid, transition, **kwargs):
            # A was checked above. B registers and commits before A's write reads fresh state.
            self.register = lc.record_native_start(self.register, accepted_at=1, instance_id='B', host_epoch='B',
                native_execution_id='new', observation_seq=1, trusted_instance='B')
            try:
                self.register = transition(self.register)
            except lc.LifecycleRejected:
                pass

    store = Store()
    params = dict(event='nativeStarted', sessionId='s', runtime='codex', runtimeId='codex',
                  instanceId='A', hostEpoch='A', nativeExecutionId='late-old', observationSeq=99)
    asyncio.run(mod.ExecutionLifecycleNotificationHandler(store).apply(
        connector_id='c', method='session.executionLifecycle', params=params))
    assert store.register['execution']['instanceId'] == 'B', 'stale checked host A replaced current B'


@pytest.mark.skipif(sys.platform != 'win32', reason='real Windows joint window required')
def test_ta04_authorized_root_ancestor_junction_is_refused(tmp_path):
    from connector.local.secure_fs import AccessDenied, Grant, open_beneath

    parent = tmp_path / 'parent'
    root = parent / 'Project'
    root.mkdir(parents=True)
    (root / 'file.txt').write_text('inside')
    grants = [Grant(str(root))]
    outside = tmp_path / 'outside'
    (outside / 'Project').mkdir(parents=True)
    (outside / 'Project' / 'file.txt').write_text('outside')
    parent.rename(tmp_path / 'parent-moved')
    subprocess.run(['cmd', '/c', 'mklink', '/J', str(parent), str(outside)],
                   check=True, capture_output=True)
    try:
        with pytest.raises(AccessDenied), open_beneath(
                grants, 'file.txt', default_root=str(root), want='file'):
            pass
    finally:
        os.rmdir(parent)  # remove only the test junction, never its target
