"""Independent Codex review of Claude R1; calls product transitions, no product edits."""
from agent_server.core import execution_lifecycle as lc


def test_corrupt_but_valid_json_register_reads_as_unknown_without_crashing():
    register = lc.accept_work(None, source='user', accepted_at=0)
    register['work']['source'] = []
    raw = lc.encode(register)
    parsed, readable = lc.parse_or_unknown(raw)
    assert parsed is None and readable is False


def test_retired_host_native_start_cannot_supersede_new_host_execution():
    old = lc.record_native_start(None, accepted_at=0, instance_id='old-instance', host_epoch='old-epoch',
                                native_execution_id='old-turn', observation_seq=1)
    current = lc.record_native_start(old, accepted_at=1, instance_id='new-instance', host_epoch='new-epoch',
                                    native_execution_id='new-turn', observation_seq=1)
    try:
        late = lc.record_native_start(current, accepted_at=2, instance_id='old-instance', host_epoch='old-epoch',
                                     native_execution_id='old-turn', observation_seq=99)
    except lc.LifecycleRejected:
        return
    assert late['work']['workId'] == current['work']['workId'], 'late retired host reopened and superseded current work'
    assert late['execution']['nativeExecutionId'] == 'new-turn'
