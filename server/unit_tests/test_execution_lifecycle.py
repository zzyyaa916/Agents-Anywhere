import json

import pytest

from agent_server.core import execution_lifecycle as lc
from agent_server.core.execution_lifecycle import HostEvent


def started(reg=None, *, native="n1", epoch="e1", seq=1):
    reg = lc.accept_work(reg, source="user", accepted_at=1.0)
    reg, attempt = lc.bind_attempt(reg, work_id=reg["work"]["workId"])
    ev = HostEvent(reg["work"]["workId"], attempt, "inst", epoch, native, seq)
    return lc.record_start(reg, ev), ev


def ev_at(ev, seq):
    return HostEvent(ev.work_id, ev.attempt_id, ev.instance_id, ev.host_epoch, ev.native_execution_id, seq)


def finished(**kw):
    reg, ev = started(**kw)
    reg = lc.record_terminal(reg, ev_at(ev, ev.observation_seq + 1), outcome="normal",
                             normal_source="codex.turn.completed")
    return lc.record_drain(reg, ev_at(ev, ev.observation_seq + 2)), ev


def test_normal_terminal_plus_drain_completes():
    reg, _ = finished()
    assert lc.execution_finished_normally(reg)
    assert lc.parse(lc.encode(reg)) == reg


def test_terminal_without_drain_is_not_complete():
    reg, ev = started()
    reg = lc.record_terminal(reg, ev_at(ev, 2), outcome="normal", normal_source="claude.result.success")
    assert not lc.execution_finished_normally(reg)


@pytest.mark.parametrize("outcome", ["failed", "interrupted", "cancelled", "unknown"])
def test_non_normal_outcomes_never_complete(outcome):
    reg, ev = started()
    reg = lc.record_terminal(reg, ev_at(ev, 2), outcome=outcome, normal_source=None)
    reg = lc.record_drain(reg, ev_at(ev, 3))
    assert not lc.execution_finished_normally(reg)
    assert lc.stopped_abnormally(reg)


def test_normal_without_whitelisted_source_degrades_to_unknown():
    reg, ev = started()
    reg = lc.record_terminal(reg, ev_at(ev, 2), outcome="normal", normal_source="ai.said.done")
    assert reg["terminal"]["outcome"] == "unknown"
    assert not lc.execution_finished_normally(lc.record_drain(reg, ev_at(ev, 3)))


def test_duplicate_terminal_is_idempotent_and_conflict_blocks():
    reg, ev = started()
    reg = lc.record_terminal(reg, ev_at(ev, 2), outcome="normal", normal_source="codex.turn.completed")
    assert lc.record_terminal(reg, ev_at(ev, 2), outcome="normal", normal_source="codex.turn.completed") is reg
    reg = lc.record_terminal(reg, ev_at(ev, 4), outcome="failed", normal_source=None)
    assert reg["terminal"]["conflict"]
    assert not lc.execution_finished_normally(lc.record_drain(reg, ev_at(ev, 5)))


def test_new_work_invalidates_completion_and_rejects_late_old_events():
    reg, ev = finished()
    nxt = lc.accept_work(reg, source="user", accepted_at=2.0)
    assert not lc.execution_finished_normally(nxt)
    assert nxt["host"] == reg["host"]  # host cursor kept
    with pytest.raises(lc.LifecycleRejected):
        lc.record_terminal(nxt, ev_at(ev, 9), outcome="normal", normal_source="codex.turn.completed")
    with pytest.raises(lc.LifecycleRejected):
        lc.record_drain(nxt, ev_at(ev, 9))


def test_out_of_order_drain_before_terminal_rejected():
    reg, ev = started()
    with pytest.raises(lc.LifecycleRejected):
        lc.record_drain(reg, ev_at(ev, 3))


def test_drain_must_follow_terminal_sequence():
    reg, ev = started()
    reg = lc.record_terminal(reg, ev_at(ev, 5), outcome="normal", normal_source="codex.turn.completed")
    with pytest.raises(lc.LifecycleRejected):
        lc.record_drain(reg, ev_at(ev, 5))


def test_old_epoch_terminal_rejected_after_host_restart():
    reg, ev = started(epoch="old")
    restarted = HostEvent(ev.work_id, ev.attempt_id, "inst", "new", ev.native_execution_id, 1)
    with pytest.raises(lc.LifecycleRejected):
        lc.record_terminal(reg, restarted, outcome="normal", normal_source="codex.turn.completed")


def test_control_blocks_late_normal():
    reg, ev = started()
    reg = lc.record_control(reg, kind="cancelled")
    reg = lc.record_terminal(reg, ev_at(ev, 2), outcome="normal", normal_source="codex.turn.completed")
    reg = lc.record_drain(reg, ev_at(ev, 3))
    assert not lc.execution_finished_normally(reg)


def test_native_autonomous_start_invalidates_completion():
    reg, _ = finished()
    nxt = lc.record_native_start(reg, accepted_at=3.0, instance_id="inst", host_epoch="e1",
                                 native_execution_id="goal-turn-2", observation_seq=10)
    assert nxt["work"]["workId"] != reg["work"]["workId"]
    assert not lc.execution_finished_normally(nxt)
    assert lc.record_native_start(nxt, accepted_at=4.0, instance_id="inst", host_epoch="e1",
                                  native_execution_id="goal-turn-2", observation_seq=11) is nxt
    with pytest.raises(lc.LifecycleRejected):
        lc.record_native_start(nxt, accepted_at=4.0, instance_id="inst", host_epoch="e1",
                               native_execution_id="goal-turn-3", observation_seq=10)


def test_continuation_keeps_work_and_requires_new_completion():
    reg, _ = finished()
    nxt = lc.continue_work(reg, work_id=reg["work"]["workId"])
    assert nxt["work"]["workId"] == reg["work"]["workId"]
    assert nxt["work"]["attemptId"] != reg["work"]["attemptId"]
    assert not lc.execution_finished_normally(nxt)


@pytest.mark.parametrize("raw", [
    '{"version":1,"version":1}',
    "[]",
    "not json",
    '{"version":2}',
    "NaN",
])
def test_parse_rejects_invalid(raw):
    with pytest.raises(lc.LifecycleInvalid):
        lc.parse(raw)


def test_parse_rejects_extra_keys_and_bool_as_int():
    reg, _ = finished()
    bad = dict(reg, extra=1)
    with pytest.raises(lc.LifecycleInvalid):
        lc.parse(json.dumps(bad))
    bad = json.loads(json.dumps(reg))
    bad["host"]["observationSeq"] = True
    with pytest.raises(lc.LifecycleInvalid):
        lc.parse(json.dumps(bad))
    assert lc.parse_or_unknown("garbage") == (None, False)


def test_oversize_rejected():
    with pytest.raises(lc.LifecycleInvalid):
        lc.parse(" " * 9000)


# R1-CX-01: valid JSON with wrong value types must degrade to unknown, never raise.
@pytest.mark.parametrize("path,value", [
    (("work", "source"), []), (("work", "source"), {}), (("work", "source"), 1), (("work", "source"), None),
    (("work", "workId"), []), (("work", "attemptId"), {}), (("work", "acceptedAt"), "1"),
    (("work", "reviewRequired"), 0), (("version",), "1"), (("serverRevision",), []),
    (("host",), []), (("execution",), "x"),
])
def test_malformed_value_types_read_as_unknown(path, value):
    reg, _ = finished()
    bad = json.loads(json.dumps(reg))
    target = bad
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    assert lc.parse_or_unknown(json.dumps(bad)) == (None, False)


@pytest.mark.parametrize("field,value", [
    ("outcome", []), ("outcome", {"a": 1}), ("normalSource", ["codex.turn.completed"]), ("conflict", "no"),
])
def test_malformed_terminal_types_read_as_unknown(field, value):
    reg, _ = finished()
    bad = json.loads(json.dumps(reg))
    bad["terminal"][field] = value
    assert lc.parse_or_unknown(json.dumps(bad)) == (None, False)


def test_malformed_control_and_deep_nesting_read_as_unknown():
    reg, _ = started()
    reg = lc.record_control(reg, kind="cancelled")
    bad = json.loads(json.dumps(reg))
    bad["control"]["kind"] = ["cancelled"]
    assert lc.parse_or_unknown(json.dumps(bad)) == (None, False)
    assert lc.parse_or_unknown("[" * 5000 + "]" * 5000) == (None, False)


def test_transition_inputs_reject_wrong_types():
    with pytest.raises(lc.LifecycleInvalid):
        lc.accept_work(None, source=[], accepted_at=1.0)
    reg, ev = started()
    with pytest.raises(lc.LifecycleInvalid):
        lc.record_terminal(reg, ev_at(ev, 2), outcome=[], normal_source=None)
    degraded = lc.record_terminal(reg, ev_at(ev, 2), outcome="normal", normal_source=["codex.turn.completed"])
    assert degraded["terminal"]["outcome"] == "unknown"


# TA-02: host-originated (Goal/IPC) executions finish through native identity.
def _native(reg=None, native="goal-1", seq=1, instance="inst"):
    return lc.record_native_start(reg, accepted_at=1.0, instance_id=instance, host_epoch=instance,
                                  native_execution_id=native, observation_seq=seq, source="goal")


def _ident(native="goal-1", seq=2, instance="inst"):
    return {"instance_id": instance, "host_epoch": instance, "native_execution_id": native, "observation_seq": seq}


def test_native_goal_turn_completes_with_whitelisted_terminal_and_drain():
    reg = _native()
    reg = lc.record_native_terminal(reg, outcome="normal", normal_source="codex.turn.completed", **_ident(seq=2))
    assert not lc.execution_finished_normally(reg)
    reg = lc.record_native_drain(reg, **_ident(seq=3))
    assert lc.execution_finished_normally(reg)


@pytest.mark.parametrize("outcome", ["failed", "cancelled", "interrupted", "unknown"])
def test_native_goal_turn_non_normal_never_completes(outcome):
    reg = lc.record_native_terminal(_native(), outcome=outcome, normal_source=None, **_ident(seq=2))
    reg = lc.record_native_drain(reg, **_ident(seq=3))
    assert not lc.execution_finished_normally(reg) and lc.stopped_abnormally(reg)


def test_native_terminal_rejected_for_other_execution_host_or_server_work():
    reg = _native()
    for bad in (_ident(native="other"), _ident(instance="other")):
        with pytest.raises(lc.LifecycleRejected):
            lc.record_native_terminal(reg, outcome="normal", normal_source="codex.turn.completed", **bad)
    with pytest.raises(lc.LifecycleRejected):
        lc.record_native_terminal(reg, outcome="normal", normal_source="codex.turn.completed",
                                  trusted_instance="someone-else", **_ident())
    dispatched, _ = started()
    with pytest.raises(lc.LifecycleRejected):
        lc.record_native_terminal(dispatched, outcome="normal", normal_source="codex.turn.completed",
                                  **_ident(native="n1", instance="inst"))


def test_new_goal_turn_invalidates_previous_goal_completion():
    reg = lc.record_native_drain(lc.record_native_terminal(
        _native(), outcome="normal", normal_source="codex.turn.completed", **_ident(seq=2)), **_ident(seq=3))
    nxt = _native(reg, native="goal-2", seq=4)
    assert not lc.execution_finished_normally(nxt)
    with pytest.raises(lc.LifecycleRejected):
        lc.record_native_drain(nxt, **_ident(native="goal-1", seq=5))  # late event of the old turn
