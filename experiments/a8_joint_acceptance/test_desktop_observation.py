"""Linux component tests are not Windows/desktop real acceptance results."""
import asyncio
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from experiments.a8_joint_acceptance.desktop_observation import (
    DesktopObservation,
    ProcessIdentity,
    owned_host_candidates,
)
from experiments.a8_joint_acceptance.fault_actions import (
    OwnedFaultTarget,
    disconnect_follower,
)
from experiments.a8_joint_acceptance.owned_process import OwnedCommand


def test_observer_does_not_record_payloads_or_turn_logical_owner_into_account_proof():
    observation = DesktopObservation(['thread'])
    event = SimpleNamespace(thread=SimpleNamespace(thread_id='thread', owner_client_id='owner',
        status='following', revision=1, state={'secret': 'never-save-this'}), patches=['never-save-this'])
    asyncio.run(observation.follower_event(event))
    observation.native_event(0, {'method': 'turn/started', 'params': {'threadId': 'thread',
        'turn': {'id': 'turn', 'prompt': 'never-save-this'}, 'access_token': 'never-save-this'}})
    receipt = observation.receipt()
    assert 'never-save-this' not in json.dumps(receipt)
    assert receipt['executionAccountProved'] is False
    assert all(item['status'] == 'BLOCKED' for item in receipt['results'].values())


def test_auth_restart_and_old_execution_events_are_invalidated():
    observation = DesktopObservation(['thread'])
    start = {'method': 'turn/started', 'params': {'threadId': 'thread', 'turn': {'id': 'turn'}}}
    observation.native_event(0, start)
    observation.native_event(0, {'method': 'account/updated', 'params': {'authMode': None}})
    assert not observation.active
    observation.native_event(0, start)
    assert not observation.active
    observation.disconnected()
    observation.native_event(0, start)
    assert not observation.active


def test_unknown_threads_and_unbounded_observation_are_refused():
    with pytest.raises(ValueError): DesktopObservation([])
    observer = DesktopObservation(['thread'])
    observer.native_event(0, {'method': 'turn/started', 'params': {'threadId': 'other', 'turn': {'id': 'turn'}}})
    assert not observer.records
    for _ in range(2048): observer.record('counter')
    with pytest.raises(ValueError): observer.record('overflow')


def test_fault_requires_held_launcher_and_preserves_unregistered_process():
    innocent = OwnedCommand([sys.executable, '-c', 'import time; time.sleep(30)'])
    owned = OwnedCommand([sys.executable, '-c', 'import time; time.sleep(30)'])
    try:
        with pytest.raises(ValueError): OwnedFaultTarget(SimpleNamespace(process=owned.process), Path(sys.executable))
        with pytest.raises(ValueError): OwnedFaultTarget(owned, Path('/not/the/test/executable'))
        target = OwnedFaultTarget(owned, Path(sys.executable))
        receipt = target.kill()
        assert receipt['status'] == 'PASS' and receipt['restored']
        assert receipt['remaining'] == []
        assert innocent.process.poll() is None
    finally:
        owned.terminate_tree()
        innocent.terminate_tree()


def test_changed_process_registration_does_not_authorize_fallback_kill():
    command = OwnedCommand([sys.executable, '-c', 'import time; time.sleep(30)'])
    try:
        target = OwnedFaultTarget(command, Path(sys.executable))
        target.identity = ProcessIdentity(target.identity.pid, target.identity.created - 1, target.identity.executable)
        with pytest.raises(ValueError): target.kill()
        assert command.process.poll() is None
    finally: command.terminate_tree()


@pytest.mark.anyio
async def test_follower_disconnect_cannot_touch_unrelated_profile(tmp_path):
    client = SimpleNamespace(codex_home=tmp_path / 'other', allow_router=False, stop=AsyncMock(), connected=True)
    with pytest.raises(ValueError): await disconnect_follower(client, tmp_path / 'owned')
    client.stop.assert_not_awaited()


def test_kernel_process_candidates_remain_distinct_from_inference_proof(tmp_path):
    import psutil
    (tmp_path / 'workspace').mkdir()
    command = OwnedCommand([sys.executable, '-c', 'import subprocess,sys,time; p=subprocess.Popen([sys.executable,"-c","import time; time.sleep(30)"]); time.sleep(30)'], cwd=tmp_path / 'workspace')
    try:
        deadline = time.monotonic() + 5
        while not psutil.Process(command.process.pid).children() and time.monotonic() < deadline:
            time.sleep(0.01)
        root = ProcessIdentity.read(command.process.pid)
        result = owned_host_candidates(root, Path(sys.executable), tmp_path)
        assert result and all(item['actualInferenceAccountProved'] is False for item in result)
        changed = ProcessIdentity(root.pid, root.created - 1, root.executable)
        with pytest.raises(ValueError): owned_host_candidates(changed, Path(sys.executable), tmp_path)
    finally:
        command.terminate_tree()
