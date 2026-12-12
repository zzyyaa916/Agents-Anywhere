"""R1 execution lifecycle register: strict model and pure transitions.

The register stores only current-generation execution facts. It never stores a
board column; "done" is derived at read time from these facts plus the durable
obligations (queue, recovery, approvals, Goal, review) read in one snapshot.

Every transition is pure: it takes the parsed current register (or None) and
returns the next register, the same object (idempotent no-op), or raises
LifecycleRejected. Persistence is a raw-value CAS in the repository.
"""

from __future__ import annotations

import base64
import json
import math
import re
import secrets
from dataclasses import dataclass
from typing import Any

VERSION = 1
MAX_BYTES = 8192
MAX_REVISION = 9223372036854775806
SOURCES = frozenset({"user", "steer", "queue", "autoResume", "recovery", "goal", "native", "review", "scheduled", "forward"})
OUTCOMES = frozenset({"normal", "failed", "interrupted", "cancelled", "unknown"})
NORMAL_SOURCES = frozenset({"codex.turn.completed", "claude.result.success"})
CONTROL_KINDS = frozenset({"cancelled", "interrupted", "failed", "unknown"})
_HEX64 = re.compile(r"[0-9a-f]{64}")

_TOP = ("version", "serverRevision", "work", "host", "execution", "terminal", "drain", "control")
_WORK = ("workId", "attemptId", "source", "acceptedAt", "reviewRequired")
_HOST = ("instanceId", "hostEpoch", "observationSeq", "retiredInstanceId")
_EXEC = ("workId", "attemptId", "instanceId", "hostEpoch", "nativeExecutionId")
_TERM = ("workId", "attemptId", "hostEpoch", "nativeExecutionId", "observationSeq", "outcome", "normalSource", "conflict")
_DRAIN = ("workId", "attemptId", "hostEpoch", "nativeExecutionId", "observationSeq")
_CONTROL = ("workId", "attemptId", "operationIdHash", "kind")


class LifecycleInvalid(ValueError):
    """Stored or proposed register does not satisfy the strict model."""


class LifecycleRejected(ValueError):
    """Event does not bind to the current generation (stale, replayed, or forged)."""


def new_id() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(16)).rstrip(b"=").decode()


def _no_duplicates(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise LifecycleInvalid(f"duplicate key {key!r}")
        out[key] = value
    return out


def _ident(value, *, limit=256, nullable=False):
    if value is None and nullable:
        return
    if not isinstance(value, str) or not 1 <= len(value.encode()) <= limit:
        raise LifecycleInvalid("identifier must be a bounded non-empty string")


def _seq(value):
    if type(value) is not int or not 1 <= value <= MAX_REVISION:
        raise LifecycleInvalid("sequence must be a strictly positive integer")


def _enum(value, allowed, name):
    # Type first: a list/dict is valid JSON but unhashable for set membership.
    if not isinstance(value, str) or value not in allowed:
        raise LifecycleInvalid(f"invalid {name}")


def _exact(obj, keys, name):
    if not isinstance(obj, dict) or tuple(sorted(obj)) != tuple(sorted(keys)):
        raise LifecycleInvalid(f"{name} has unexpected shape")


def validate(reg: dict) -> dict:
    _exact(reg, _TOP, "register")
    if type(reg["version"]) is not int or reg["version"] != VERSION:
        raise LifecycleInvalid("unsupported version")
    if type(reg["serverRevision"]) is not int or not 0 <= reg["serverRevision"] <= MAX_REVISION:
        raise LifecycleInvalid("serverRevision out of range")
    work = reg["work"]
    _exact(work, _WORK, "work")
    _ident(work["workId"])
    _ident(work["attemptId"], nullable=True)
    _enum(work["source"], SOURCES, "work source")
    if type(work["acceptedAt"]) not in (int, float) or not math.isfinite(work["acceptedAt"]):
        raise LifecycleInvalid("acceptedAt must be finite")
    if type(work["reviewRequired"]) is not bool:
        raise LifecycleInvalid("reviewRequired must be boolean")
    if reg["host"] is not None:
        _exact(reg["host"], _HOST, "host")
        _ident(reg["host"]["instanceId"])
        _ident(reg["host"]["hostEpoch"], limit=128)
        _seq(reg["host"]["observationSeq"])
        _ident(reg["host"]["retiredInstanceId"], nullable=True)
    if reg["execution"] is not None:
        e = reg["execution"]
        _exact(e, _EXEC, "execution")
        for k in ("workId", "attemptId", "instanceId", "nativeExecutionId"):
            _ident(e[k])
        _ident(e["hostEpoch"], limit=128)
    if reg["terminal"] is not None:
        t = reg["terminal"]
        _exact(t, _TERM, "terminal")
        for k in ("workId", "attemptId", "nativeExecutionId"):
            _ident(t[k])
        _ident(t["hostEpoch"], limit=128)
        _seq(t["observationSeq"])
        _enum(t["outcome"], OUTCOMES, "terminal outcome")
        if type(t["conflict"]) is not bool:
            raise LifecycleInvalid("invalid terminal conflict flag")
        if (t["outcome"] == "normal") != (t["normalSource"] is not None):
            raise LifecycleInvalid("normalSource only with normal outcome")
        if t["normalSource"] is not None:
            _enum(t["normalSource"], NORMAL_SOURCES, "normalSource")
    if reg["drain"] is not None:
        d = reg["drain"]
        _exact(d, _DRAIN, "drain")
        for k in ("workId", "attemptId", "nativeExecutionId"):
            _ident(d[k])
        _ident(d["hostEpoch"], limit=128)
        _seq(d["observationSeq"])
    if reg["control"] is not None:
        c = reg["control"]
        _exact(c, _CONTROL, "control")
        _ident(c["workId"])
        _ident(c["attemptId"], nullable=True)
        if c["operationIdHash"] is not None and not (
                isinstance(c["operationIdHash"], str) and _HEX64.fullmatch(c["operationIdHash"])):
            raise LifecycleInvalid("operationIdHash must be sha256 hex")
        _enum(c["kind"], CONTROL_KINDS, "control kind")
    if len(encode(reg).encode()) > MAX_BYTES:
        raise LifecycleInvalid("register too large")
    return reg


def encode(reg: dict) -> str:
    return json.dumps(reg, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def parse(raw: str | None) -> dict | None:
    """Strictly parse stored text. Raises LifecycleInvalid on anything unexpected."""
    if raw is None:
        return None
    if len(raw.encode()) > MAX_BYTES:
        raise LifecycleInvalid("register too large")
    try:
        value = json.loads(raw, object_pairs_hook=_no_duplicates,
                           parse_constant=lambda c: (_ for _ in ()).throw(LifecycleInvalid(c)))
    except (ValueError, RecursionError) as exc:  # JSONDecodeError is a ValueError
        raise LifecycleInvalid("register is not JSON") from exc
    return validate(value)


def parse_or_unknown(raw: str | None) -> tuple[dict | None, bool]:
    """Read-side helper: (register, readable). Unreadable registers never complete."""
    try:
        return parse(raw), True
    except LifecycleInvalid:
        return None, False


# ---------------------------------------------------------------- transitions


def accept_work(current: dict | None, *, source: str, accepted_at: float,
                review_required: bool = False, work_id: str | None = None,
                attempt_id: str | None = None) -> dict:
    """New effective work: new workId, clear execution facts, keep host cursor."""
    _enum(source, SOURCES, "work source")
    return validate({
        "version": VERSION,
        "serverRevision": current["serverRevision"] if current else 0,
        "work": {"workId": work_id or new_id(), "attemptId": attempt_id, "source": source,
                 "acceptedAt": float(accepted_at), "reviewRequired": bool(review_required)},
        "host": current["host"] if current else None,
        "execution": None, "terminal": None, "drain": None, "control": None,
    })


def continue_work(current: dict, *, work_id: str, attempt_id: str | None = None) -> dict:
    """Same-task continuation (auto-resume, retry): keep workId, new attempt."""
    if current is None or current["work"]["workId"] != work_id:
        raise LifecycleRejected("continuation does not bind to current work")
    nxt = _copy(current)
    nxt["work"]["attemptId"] = attempt_id or new_id()
    nxt.update(execution=None, terminal=None, drain=None, control=None)
    return validate(nxt)


def bind_attempt(current: dict, *, work_id: str) -> tuple[dict, str]:
    """Dispatch: issue attemptId for current work if not yet issued (idempotent)."""
    if current is None or current["work"]["workId"] != work_id:
        raise LifecycleRejected("dispatch does not bind to current work")
    if current["work"]["attemptId"] is not None:
        return current, current["work"]["attemptId"]
    nxt = _copy(current)
    nxt["work"]["attemptId"] = new_id()
    return validate(nxt), nxt["work"]["attemptId"]


@dataclass(frozen=True)
class HostEvent:
    work_id: str
    attempt_id: str
    instance_id: str
    host_epoch: str
    native_execution_id: str
    observation_seq: int


def _bound(current: dict | None, ev: HostEvent) -> None:
    if current is None:
        raise LifecycleRejected("no current work")
    work = current["work"]
    if work["workId"] != ev.work_id or work["attemptId"] != ev.attempt_id:
        raise LifecycleRejected("event binds to a superseded work or attempt")


def _host_order(current: dict, ev: HostEvent, *, allow_new_epoch: bool) -> None:
    host = current["host"]
    if host is None or host["hostEpoch"] != ev.host_epoch or host["instanceId"] != ev.instance_id:
        if not allow_new_epoch:
            raise LifecycleRejected("event from a different host epoch")
        return
    if ev.observation_seq <= host["observationSeq"]:
        raise LifecycleRejected("observation sequence did not advance")


def _advance_host(nxt: dict, ev: HostEvent) -> None:
    previous = nxt["host"]
    retired = previous["retiredInstanceId"] if previous else None
    if previous and previous["instanceId"] != ev.instance_id:
        retired = previous["instanceId"]  # bounded: only the immediately previous host
    nxt["host"] = {"instanceId": ev.instance_id, "hostEpoch": ev.host_epoch,
                   "observationSeq": ev.observation_seq, "retiredInstanceId": retired}


def record_start(current: dict | None, ev: HostEvent, *, trusted_instance: str | None = None) -> dict:
    _bound(current, ev)
    _host_trusted(current, ev.instance_id, ev.host_epoch, trusted_instance)
    e = current["execution"]
    if e is not None:
        same = (e["nativeExecutionId"], e["hostEpoch"], e["instanceId"]) == (
            ev.native_execution_id, ev.host_epoch, ev.instance_id)
        if same:
            return current
        raise LifecycleRejected("attempt already bound to another native execution")
    # The first start of an attempt may come from a new host epoch (reconnect/restart).
    _host_order(current, ev, allow_new_epoch=True)
    nxt = _copy(current)
    nxt["execution"] = {"workId": ev.work_id, "attemptId": ev.attempt_id,
                        "instanceId": ev.instance_id, "hostEpoch": ev.host_epoch,
                        "nativeExecutionId": ev.native_execution_id}
    _advance_host(nxt, ev)
    return validate(nxt)


def _host_trusted(current: dict | None, instance_id: str, host_epoch: str,
                  trusted_instance: str | None) -> None:
    """R1-CX-02: a retired host can never supersede the current host's work.

    Authoritative: trusted_instance, the process registered by the live
    connection (always supplied by the notification handler). Defence in
    depth without it: the immediately previous host is remembered as retired.
    """
    if trusted_instance is not None:
        if instance_id != trusted_instance:
            raise LifecycleRejected("event from a host that is not the current live instance")
        return
    host = current["host"] if current else None
    if host is not None and host["retiredInstanceId"] == instance_id and host["instanceId"] != instance_id:
        raise LifecycleRejected("event from a retired host")


def record_native_start(current: dict | None, *, accepted_at: float, instance_id: str,
                        host_epoch: str, native_execution_id: str, observation_seq: int,
                        source: str = "native", trusted_instance: str | None = None) -> dict:
    """Host-originated autonomous execution (Goal continuation, desktop IPC).

    Invalidates any prior completion and opens a server-issued generation bound
    to the reported native execution. Duplicate reports are idempotent.
    """
    _host_trusted(current, instance_id, host_epoch, trusted_instance)
    if current is not None:
        e = current["execution"]
        if e and (e["nativeExecutionId"], e["hostEpoch"]) == (native_execution_id, host_epoch):
            return current
        host = current["host"]
        if (host and host["hostEpoch"] == host_epoch and host["instanceId"] == instance_id
                and observation_seq <= host["observationSeq"]):
            raise LifecycleRejected("observation sequence did not advance")
    nxt = accept_work(current, source=source, accepted_at=accepted_at, attempt_id=new_id())
    ev = HostEvent(nxt["work"]["workId"], nxt["work"]["attemptId"], instance_id, host_epoch,
                   native_execution_id, observation_seq)
    nxt["execution"] = {"workId": ev.work_id, "attemptId": ev.attempt_id, "instanceId": instance_id,
                        "hostEpoch": host_epoch, "nativeExecutionId": native_execution_id}
    _advance_host(nxt, ev)
    return validate(nxt)


def record_terminal(current: dict | None, ev: HostEvent, *, outcome: str,
                    normal_source: str | None) -> dict:
    _bound(current, ev)
    _enum(outcome, OUTCOMES, "outcome")
    if outcome != "normal" or not isinstance(normal_source, str) or normal_source not in NORMAL_SOURCES:
        # Anything not on the native whitelist cannot be a normal completion.
        outcome, normal_source = ("unknown" if outcome == "normal" else outcome), None
    e = current["execution"]
    if e is None or (e["nativeExecutionId"], e["hostEpoch"], e["instanceId"]) != (
            ev.native_execution_id, ev.host_epoch, ev.instance_id):
        raise LifecycleRejected("terminal does not bind to the confirmed native execution")
    t = current["terminal"]
    if t is not None:
        if (t["outcome"], t["normalSource"]) == (outcome, normal_source):
            return current  # duplicate delivery
        if t["conflict"]:
            return current
        nxt = _copy(current)
        nxt["terminal"]["conflict"] = True
        return validate(nxt)
    _host_order(current, ev, allow_new_epoch=False)
    nxt = _copy(current)
    nxt["terminal"] = {"workId": ev.work_id, "attemptId": ev.attempt_id, "hostEpoch": ev.host_epoch,
                       "nativeExecutionId": ev.native_execution_id,
                       "observationSeq": ev.observation_seq, "outcome": outcome,
                       "normalSource": normal_source, "conflict": False}
    _advance_host(nxt, ev)
    return validate(nxt)


def record_drain(current: dict | None, ev: HostEvent) -> dict:
    """Host observed, after slot release and finally, no local pending work."""
    _bound(current, ev)
    t = current["terminal"]
    if t is None or (t["nativeExecutionId"], t["hostEpoch"]) != (ev.native_execution_id, ev.host_epoch):
        raise LifecycleRejected("drain without matching terminal")
    if current["drain"] is not None:
        if current["drain"]["observationSeq"] == ev.observation_seq:
            return current
        raise LifecycleRejected("attempt already drained")
    if ev.observation_seq <= t["observationSeq"]:
        raise LifecycleRejected("drain must be observed after terminal")
    _host_order(current, ev, allow_new_epoch=False)
    nxt = _copy(current)
    nxt["drain"] = {"workId": ev.work_id, "attemptId": ev.attempt_id, "hostEpoch": ev.host_epoch,
                    "nativeExecutionId": ev.native_execution_id, "observationSeq": ev.observation_seq}
    _advance_host(nxt, ev)
    return validate(nxt)


def _native_event(current: dict | None, *, instance_id: str, host_epoch: str, native_execution_id: str,
                  observation_seq: int, trusted_instance: str | None) -> HostEvent:
    """TA-02: bind an unbound terminal/drain to work opened by nativeStarted.

    Accepted only when the current work was host-originated (native/goal) and its
    confirmed execution is exactly this native execution on this host epoch.
    """
    if current is None or current["execution"] is None:
        raise LifecycleRejected("no host-originated execution")
    _host_trusted(current, instance_id, host_epoch, trusted_instance)
    work, execution = current["work"], current["execution"]
    if work["source"] not in {"native", "goal"}:
        raise LifecycleRejected("Server-dispatched work requires its execution binding")
    if (execution["nativeExecutionId"], execution["hostEpoch"], execution["instanceId"]) != (
            native_execution_id, host_epoch, instance_id):
        raise LifecycleRejected("event does not match the current host-originated execution")
    return HostEvent(work["workId"], work["attemptId"], instance_id, host_epoch, native_execution_id,
                     observation_seq)


def record_native_terminal(current: dict | None, *, outcome: str, normal_source: str | None,
                           trusted_instance: str | None = None, **identity) -> dict:
    return record_terminal(current, _native_event(current, trusted_instance=trusted_instance, **identity),
                           outcome=outcome, normal_source=normal_source)


def record_native_drain(current: dict | None, *, trusted_instance: str | None = None, **identity) -> dict:
    return record_drain(current, _native_event(current, trusted_instance=trusted_instance, **identity))


def record_control(current: dict | None, *, kind: str, work_id: str | None = None,
                   attempt_id: str | None = None,
                   operation_id_hash: str | None = None) -> dict | None:
    """Server-accepted control (cancel/interrupt/failed dispatch) on current work."""
    if current is None:
        return None
    if work_id is not None and current["work"]["workId"] != work_id:
        raise LifecycleRejected("control does not bind to current work")
    if attempt_id is not None and current["work"]["attemptId"] != attempt_id:
        raise LifecycleRejected("control does not bind to current attempt")
    if current["control"] is not None and current["control"]["kind"] == kind:
        return current
    nxt = _copy(current)
    nxt["control"] = {"workId": current["work"]["workId"], "attemptId": current["work"]["attemptId"],
                      "operationIdHash": operation_id_hash, "kind": kind}
    return validate(nxt)


def require_review(current: dict | None) -> dict | None:
    if current is None or current["work"]["reviewRequired"]:
        return current
    nxt = _copy(current)
    nxt["work"]["reviewRequired"] = True
    return validate(nxt)


# ---------------------------------------------------------------- projection


def execution_finished_normally(reg: dict | None) -> bool:
    """Lifecycle facts alone say: current attempt ended natively normal and drained."""
    if reg is None or reg["control"] is not None:
        return False
    work, e, t, d = reg["work"], reg["execution"], reg["terminal"], reg["drain"]
    if work["attemptId"] is None or e is None or t is None or d is None:
        return False
    binding = (work["workId"], work["attemptId"])
    if (e["workId"], e["attemptId"]) != binding or (t["workId"], t["attemptId"]) != binding \
            or (d["workId"], d["attemptId"]) != binding:
        return False
    if (t["nativeExecutionId"], t["hostEpoch"]) != (e["nativeExecutionId"], e["hostEpoch"]):
        return False
    if (d["nativeExecutionId"], d["hostEpoch"]) != (t["nativeExecutionId"], t["hostEpoch"]):
        return False
    if t["outcome"] != "normal" or t["conflict"] or t["normalSource"] not in NORMAL_SOURCES:
        return False
    return d["observationSeq"] > t["observationSeq"]


def stopped_abnormally(reg: dict | None) -> bool:
    if reg is None:
        return False
    if reg["control"] is not None:
        return True
    t = reg["terminal"]
    return t is not None and (t["outcome"] != "normal" or t["conflict"])


def _copy(reg: dict) -> dict:
    return json.loads(json.dumps(reg))


def public_view(reg: dict | None) -> dict[str, Any] | None:
    """Fields safe to expose to clients (no host identifiers)."""
    if reg is None:
        return None
    return {"workId": reg["work"]["workId"], "revision": reg["serverRevision"]}
