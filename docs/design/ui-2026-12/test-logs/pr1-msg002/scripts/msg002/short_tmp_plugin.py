"""Environment-only relocation for three unchanged tests hardcoding full /tmp."""
import pathlib
import tempfile
import os
import pytest

CASES = {
    'test_controller_materialises_attachments_for_ipc_turns',
    'test_candidate_thread_ids_prefers_locks_then_recent_sessions',
    'test_service_scans_candidates_and_follows_announced_threads',
}


@pytest.fixture(autouse=True)
def short_owned_tmp(monkeypatch, request):
    if request.node.name not in CASES:
        return
    target = pathlib.Path('/var/lib/ai-agents/codex/t')
    target.mkdir(mode=0o700, exist_ok=True)
    assert target.stat().st_uid == os.getuid()
    original = tempfile.mkdtemp

    def relocated(*args, **kwargs):
        if kwargs.get('dir') == '/tmp':
            kwargs['dir'] = str(target)
        return original(*args, **kwargs)

    monkeypatch.setattr(tempfile, 'mkdtemp', relocated)
