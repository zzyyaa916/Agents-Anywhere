"""Acceptance kit tests, never a real OAuth/Windows acceptance claim."""
import json

import pytest

from experiments.a8_local_bridge import client_acceptance as kit
from experiments.a8_local_bridge.bridge import LocalBridge
from experiments.a8_local_bridge.native import BINARY, Native
from experiments.a8_local_bridge.support import Supplier, fake_tokens, serve
from experiments.a8_local_bridge.test_websocket import supplier_websocket, system, until


def test_prepare_refuses_existing_directory_and_does_not_inherit_secrets(tmp_path, monkeypatch):
    root = tmp_path / 'profile'
    kit.prepare(root, BINARY)
    assert not (root / 'codex/config.toml').exists()
    assert (root / 'workspace').is_dir()
    marker = (root / 'acceptance.json').read_bytes()
    with pytest.raises(FileExistsError):
        kit.prepare(root, BINARY)
    assert (root / 'acceptance.json').read_bytes() == marker
    monkeypatch.setenv('OPENAI_API_KEY', 'never-inherited-secret')
    monkeypatch.setenv('HTTP_PROXY', 'never-inherited-proxy')
    env = kit.isolated_env(root, BINARY)
    assert 'OPENAI_API_KEY' not in env and 'HTTP_PROXY' not in env
    assert str(root / 'codex') == env['CODEX_HOME']
    assert kit.load_root(root) == (root.resolve(), BINARY)


@pytest.mark.anyio
async def test_live_runner_with_real_binary_but_synthetic_oauth_and_supplier(tmp_path, monkeypatch):
    supplier = Supplier()
    supplier_websocket(supplier)
    supplier.model_delay = 0.1  # Keep the native stream live long enough to observe the async proof deterministically.
    root = tmp_path / 'profile'
    kit.prepare(root, BINARY)
    async with serve(supplier.app) as (origin, _):
        # Official-style storage supplied by this isolated test, never read by the acceptance runner.
        (root / 'codex/auth.json').write_text(json.dumps({'auth_mode': 'chatgpt',
            'tokens': {**fake_tokens(), 'id_token': fake_tokens()['access_token'],
                       'refresh_token': 'synthetic-never-refresh'}, 'last_refresh': '2099-01-01T00:00:00Z'}))
        config = f'model="aa-fixture"\nopenai_base_url="{origin}"\nchatgpt_base_url="{origin}"\n'.encode()
        (root / 'codex/config.toml').write_bytes(config)
        monkeypatch.setattr(kit, 'MODEL_ORIGIN', origin)
        monkeypatch.setattr(kit, 'LocalBridge', lambda binary: LocalBridge(binary, test_targets=(origin, origin + '/usage')))
        results = await kit.live(root, BINARY)
        assert results['cli_passed'] and results['complete_acceptance'] is False, results
        assert results['reset_credit_calls'] == 0
        assert results['bridge']['goal_native_turn_observed']
        assert (root / 'codex/config.toml').read_bytes() == config
        assert fake_tokens()['access_token'] not in json.dumps(results)
        assert 'workspace-A' not in json.dumps(results)
        print('LIVE_KIT_FIXTURE', results)


@pytest.mark.anyio
async def test_real_native_logout_revokes_running_proof(tmp_path):
    async with system(BINARY) as (supplier, bridge, origin), Native(tmp_path / 'native', origin, bridge,
                                                                  synthetic_chatgpt=True) as native:
        thread = await native.thread()
        supplier.model_gate.clear()
        turn = await native.start(thread)
        await until(lambda: bridge.metrics['verified'] > 0)
        assert bridge.candidates
        await native.rpc('account/logout', {})
        await until(lambda: not bridge.candidates)
        assert thread in native.live
        supplier.model_gate.set()
        await native.wait(turn)


@pytest.mark.anyio
async def test_account_change_cannot_requalify_old_turn_with_fresh_request():
    from experiments.a8_local_bridge.test_bridge import headers, identity, scenario

    async with scenario() as (bridge, _supplier, client, origin):
        await client.post(origin + '/responses', headers=headers(), json={})
        await until(lambda: bridge.consumption_snapshot('thread', 'turn', identity()) is not None)
        bridge.invalidate_identity()
        bridge.started(bridge.epoch, 'thread', 'turn', attempt='attempt-1')
        await client.post(origin + '/responses', headers=headers(), json={})
        assert bridge.consumption_snapshot('thread', 'turn', identity()) is None
        bridge.started(bridge.epoch, 'thread', 'turn-2', attempt='attempt-2')
        await client.post(origin + '/responses', headers=headers(turn='turn-2'), json={})
        await until(lambda: bridge.consumption_snapshot('thread', 'turn-2', identity()) is not None)


def test_windows_endpoint_probe_does_not_pretend_linux_is_windows():
    import os

    from experiments.a8_local_bridge.windows_probe import probe

    if os.name != 'nt':
        assert probe() == {'windows_actual': False, 'ipc_probe': 'requires Windows; not simulated'}


@pytest.mark.anyio
async def test_kernel_source_rejects_reused_pid_timestamp_and_changed_executable():
    from pathlib import Path

    from experiments.a8_local_bridge.test_bridge import scenario

    async with scenario() as (bridge, _supplier, client, origin):
        original_host, original_executable = bridge.host, bridge.expected_binary
        bridge.host = (original_host[0], original_host[1] - 1)
        assert (await client.get(origin + '/models')).status_code == 403
        bridge.host = original_host
        bridge.expected_binary = Path('/not-the-trusted-executable')
        assert (await client.get(origin + '/models')).status_code == 403
        bridge.expected_binary = original_executable
        assert (await client.get(origin + '/models')).status_code == 200


def test_existing_live_evidence_prevents_even_starting_another_native_run(tmp_path, monkeypatch):
    import sys

    root = tmp_path / 'profile'
    kit.prepare(root, BINARY)
    evidence = root / 'evidence/live.json'
    evidence.write_bytes(b'original incomplete run evidence\n')
    monkeypatch.setattr(sys, 'argv', ['client_acceptance', 'live', '--directory', str(root)])
    async def unexpected_run(*_args):
        raise AssertionError('billable native work was started again')
    monkeypatch.setattr(kit, 'live', unexpected_run)
    with pytest.raises(FileExistsError):
        kit.main()
    assert evidence.read_bytes() == b'original incomplete run evidence\n'


def test_official_logout_removes_only_owned_file_credentials(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from experiments.a8_local_bridge import client_acceptance as kit
    root = tmp_path / 'owned'
    (root / 'codex').mkdir(parents=True)
    auth = root / 'codex/auth.json'
    auth.write_text('synthetic fixture, never read')
    session = root / 'codex/session-preserved'
    session.write_text('session')
    binary = tmp_path / 'codex.exe'
    monkeypatch.setattr(kit, 'load_root', lambda _: (root, binary))
    def logout(argv, **kwargs):
        assert argv == [str(binary), '-c', 'cli_auth_credentials_store="file"', 'logout']
        assert kwargs['env']['CODEX_HOME'] == str(root / 'codex')
        assert kwargs['stdout'] == kit.subprocess.DEVNULL
        auth.unlink()
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(kit.subprocess, 'run', logout)
    result = kit.cleanup_login(root)
    assert result['restored'] is True
    assert result['cleanupStatus'] == 'succeeded'
    assert session.read_text() == 'session'


def test_logout_success_with_remaining_credentials_is_not_restored(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from experiments.a8_local_bridge import client_acceptance as kit
    (tmp_path / 'codex').mkdir()
    (tmp_path / 'codex/auth.json').write_text('synthetic fixture, never read')
    monkeypatch.setattr(kit, 'load_root', lambda _: (tmp_path, tmp_path / 'codex.exe'))
    monkeypatch.setattr(kit.subprocess, 'run', lambda *_args, **_kwargs: SimpleNamespace(returncode=0))
    result = kit.cleanup_login(tmp_path)
    assert result['restored'] is False
    assert result['cleanupStatus'] == 'failed'


def test_cleanup_without_login_is_not_required(tmp_path, monkeypatch):
    from experiments.a8_local_bridge import client_acceptance as kit

    (tmp_path / 'codex').mkdir()
    monkeypatch.setattr(kit, 'load_root', lambda _: (tmp_path, tmp_path / 'codex.exe'))
    def unexpected_logout(*_args, **_kwargs):
        raise AssertionError('no file-store login exists to clean up')
    monkeypatch.setattr(kit.subprocess, 'run', unexpected_logout)
    assert kit.cleanup_login(tmp_path) == {
        'cleanupStatus': 'not_required', 'officialLogoutExitCode': None,
        'credentialFileAbsent': True, 'restored': True, 'credentialContentsRead': False}


def test_cleanup_nonzero_logout_is_failed_even_if_file_disappears(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from experiments.a8_local_bridge import client_acceptance as kit
    (tmp_path / 'codex').mkdir()
    auth = tmp_path / 'codex/auth.json'
    auth.write_text('synthetic fixture, never read')
    monkeypatch.setattr(kit, 'load_root', lambda _: (tmp_path, tmp_path / 'codex.exe'))
    def logout(*_args, **_kwargs):
        auth.unlink()
        return SimpleNamespace(returncode=1)
    monkeypatch.setattr(kit.subprocess, 'run', logout)
    result = kit.cleanup_login(tmp_path)
    assert result['cleanupStatus'] == 'failed'
    assert result['restored'] is False
