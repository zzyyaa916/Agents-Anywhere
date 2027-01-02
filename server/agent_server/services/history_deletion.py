from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any
import asyncio
import hashlib

from loguru import logger

from agent_server.core.history_deletion import (
    BUSY_SESSION_STATUSES,
    CLEANUP_REFUSAL_CODES,
    DeviceCleanupIncomplete,
    HistoryDeletionConflict,
)
from agent_server.services.repository_ports import HistoryDeletionRepository

# Preparing a project tree can walk many directories; keep this separate from
# the commit/release timeouts so a large project is not reported as offline.
PROJECT_PREPARE_TIMEOUT_SECONDS = 300
DEVICE_CLEANUP_PREPARE_TIMEOUT_SECONDS = 15
DEVICE_CLEANUP_COMMIT_TIMEOUT_SECONDS = 120

if TYPE_CHECKING:
    from agent_server.infra.terminal_broker import TerminalBroker
    from agent_server.services.session_runtime_state_cache import (
        SessionRuntimeStateCache,
    )
    from agent_server.services.timeline_write_buffer import TimelineWriteBuffer


def _cleanup_refusal(exc: BaseException) -> str | None:
    """Return the fixed refusal code a device cleanup raised, if any.

    The Connector refuses an unsafe cleanup by raising a short code, and the
    code may reach us as the exception itself when the call is in-process or
    as an RPC error whose ``code``/``message`` carries it. Anything else is a
    genuine failure and must keep its own handling.
    """
    for candidate in (
        getattr(exc, "code", None),
        getattr(exc, "message", None),
        str(exc),
    ):
        if isinstance(candidate, str) and candidate in CLEANUP_REFUSAL_CODES:
            return candidate
    return None


def _failure(exc: BaseException) -> str:
    if isinstance(exc, (TimeoutError, asyncio.CancelledError)):
        return "timeout"
    if type(exc).__name__ == "ConnectorDispatchUnknownError":
        return "dispatch_unknown"
    if type(exc).__name__ in {"ConnectorOfflineError", "ConnectorDispatchNotStartedError"}:
        return "offline"
    if isinstance(exc, PermissionError):
        return "cleanup_permission_denied"
    return _cleanup_refusal(exc) or "unconfirmed"


async def cleanup_deleted_history(
    store: HistoryDeletionRepository,
    timeline_buffer: TimelineWriteBuffer,
    runtime_state_cache: SessionRuntimeStateCache,
    audits: list[dict[str, Any]],
    terminals: TerminalBroker | None = None,
    manager: Any = None,
) -> None:
    for audit in audits:
        plan = json.loads(audit["device_cleanup_json"]) if audit.get("device_cleanup_json") else None
        operation = plan["request"]["operationId"] if plan else None
        phase = "commit"
        try:
            if audit.get("device_cleanup_json"):
                if manager is None:
                    raise DeviceCleanupIncomplete("device cleanup requires an online Connector")
                if not plan.get("deviceComplete"):
                    result = await manager.request(plan["request"]["connectorId"], "history.cleanup.commit", plan, timeout=DEVICE_CLEANUP_COMMIT_TIMEOUT_SECONDS if audit.get("object_type") != "session" else 12)
                    if not isinstance(result, dict) or result.get("complete") is not True:
                        raise DeviceCleanupIncomplete("device cleanup did not complete")
                    plan["deviceComplete"] = True
                    await store.mark_device_cleanup_complete(audit["id"], plan)
            phase = "server_files"
            if not plan or not plan.get("serverComplete"):
                for sid in audit["session_ids"]:
                    await store.files.delete_session(sid)
                    await timeline_buffer.discard_session(sid)
                    await runtime_state_cache.discard(sid)
                    if terminals is not None:
                        for terminal in await terminals.get_for_session(sid):
                            await terminals.remove(terminal.id)
                if plan:
                    plan["serverComplete"] = True
                    await store.mark_device_cleanup_complete(audit["id"], plan)
            if audit.get("device_cleanup_json"):
                phase = "release"
                result = await manager.request(plan["request"]["connectorId"], "history.cleanup.release", plan, timeout=10)
                if not isinstance(result, dict) or result.get("released") is not True:
                    raise DeviceCleanupIncomplete("device cleanup receipt was not released")
            await store.finish_history_cleanup(audit["id"])
        except (Exception, asyncio.CancelledError) as exc:
            if operation:
                await store.cleanup_phase(operation, phase, _failure(exc))
                if _cleanup_refusal(exc):
                    raise DeviceCleanupIncomplete(_cleanup_refusal(exc)) from exc
                if isinstance(exc, OSError) and not isinstance(exc, TimeoutError):
                    raise DeviceCleanupIncomplete(_failure(exc)) from exc
            raise


async def _confirm_stopped(manager, session):
    # Never fall back to cached state or default a missing status to idle.
    target = {"sessionId": session.id, "runtime": session.runtime,
              "runtimeId": session.runtimeId or session.runtime,
              "externalSessionId": session.externalSessionId}
    reply = await manager.request(session.connectorId, "session.state", {**target, "cleanupProbe": True}, timeout=5)
    state = reply.get("state") if isinstance(reply, dict) else None
    if (not isinstance(state, dict) or state.get("status") not in {"idle", "completed", "interrupted"}
            or any(state.get(k, reply.get(k)) != v for k, v in target.items())
            or any(k in reply and reply[k] != target[k] for k in ("runtime", "runtimeId"))):
        raise HistoryDeletionConflict([session.id])


async def delete_history_data(
    object_id: str,
    *,
    user_id: str,
    project: bool,
    store: HistoryDeletionRepository,
    runtime_state_cache: SessionRuntimeStateCache,
    timeline_buffer: TimelineWriteBuffer,
    expected_count: int | None = None,
    terminals: TerminalBroker | None = None,
    manager: Any = None,
    delete_contents: bool = False,
    force_stop: bool = False,
) -> list[str]:
    try:
        connector_id, ids = await store.history_deletion_target(
            object_id, user_id=user_id, project=project
        )
    except KeyError:
        audits = await store.pending_history_cleanup(
            object_id=object_id, project=project, user_id=user_id
        )
        if not audits:
            if delete_contents:
                tasks = await store.cleanup_tasks(user_id, object_id=object_id, project=project)
                if tasks and tasks[0]["phase"] == "complete":
                    return []
            raise
        if audits[0].get("device_cleanup_json"):
            connector_id = json.loads(audits[0]["device_cleanup_json"])["request"]["connectorId"]
            async with store.connector_lifecycle(connector_id):
                current = await store.pending_history_cleanup(object_id=object_id, project=project, user_id=user_id)
                if not current and delete_contents:
                    tasks = await store.cleanup_tasks(user_id, object_id=object_id, project=project)
                    if not tasks or tasks[0]["phase"] != "complete":
                        raise DeviceCleanupIncomplete("unconfirmed")
                await cleanup_deleted_history(store, timeline_buffer, runtime_state_cache, current, terminals, manager)
        else:
            await cleanup_deleted_history(store, timeline_buffer, runtime_state_cache, audits, terminals, manager)
        return [sid for audit in audits for sid in audit["session_ids"]]
    async with store.connector_lifecycle(connector_id):
        if delete_contents:
            # Another request may have committed while waiting for this device lock.
            try:
                current_connector, ids = await store.history_deletion_target(object_id, user_id=user_id, project=project)
            except KeyError:
                tasks = await store.cleanup_tasks(user_id, object_id=object_id, project=project)
                if tasks and tasks[0]["phase"] == "complete":
                    return []
                raise DeviceCleanupIncomplete("unconfirmed") from None
            if current_connector != connector_id:
                raise HistoryDeletionConflict([], "deletion_count_changed")
        states = await runtime_state_cache.get_many(ids)
        busy = {
            sid
            for sid, state in states.items()
            if state.status in BUSY_SESSION_STATUSES
        }
        stopped = None
        if force_stop:
            if project or not delete_contents or ids != [object_id] or manager is None:
                raise HistoryDeletionConflict(ids)
            session = await store.get_session(object_id, user_id=user_id)
            if not session.takeover or not session.externalSessionId or session.connectorId != connector_id:
                raise HistoryDeletionConflict(ids)
            previous = await store.get_active_run(object_id)
            stopped = (session.updatedSeq, previous and (previous["startedAt"], previous["updatedAt"]))
            await _confirm_stopped(manager, session)
            busy.clear()
        if busy:
            raise HistoryDeletionConflict(sorted(busy))
        if expected_count is not None and len(ids) != expected_count:
            raise HistoryDeletionConflict([], "deletion_count_changed")
        device_cleanup = None
        if delete_contents:
            if manager is None:
                raise DeviceCleanupIncomplete("device cleanup requires an online Connector")
            request = await store.history_device_cleanup_plan(object_id, user_id=user_id, project=project)
            request["sessions"].sort(key=lambda item: item["sessionId"])
            digest = hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()
            request["operationId"] = await store.begin_cleanup_task(user_id, object_id, project, connector_id, digest)
            try:
                prepared = await manager.request(connector_id, "history.cleanup.prepare", request, timeout=PROJECT_PREPARE_TIMEOUT_SECONDS if project else DEVICE_CLEANUP_PREPARE_TIMEOUT_SECONDS)
                if (not isinstance(prepared, dict) or prepared.get("prepared") is not True
                        or not isinstance(prepared.get("receipt"), str) or not prepared["receipt"]):
                    raise DeviceCleanupIncomplete("invalid_receipt")
            except (Exception, asyncio.CancelledError) as exc:
                await store.cleanup_phase(request["operationId"], "prepare", _failure(exc))
                code = _cleanup_refusal(exc)
                if code is None:
                    raise
                # The device protected shared or protected data. Translate the
                # refusal into the cleanup failure the API already reports as
                # 503, so the request keeps its retry semantics instead of
                # surfacing a bare internal error.
                raise DeviceCleanupIncomplete(code) from exc
            device_cleanup = {"request": request, "receipt": prepared["receipt"]}
        committed = False
        try:
            if device_cleanup:
                latest = await runtime_state_cache.get_many(ids)
                busy.update(sid for sid, state in latest.items() if state.status in BUSY_SESSION_STATUSES)
                if force_stop:
                    if latest != states:
                        raise HistoryDeletionConflict(ids)
                    await _confirm_stopped(manager, session)
                    busy.clear()
                if busy:
                    raise HistoryDeletionConflict(sorted(busy))
            ids = await store.delete_history(
                object_id,
                user_id=user_id,
                project=project,
                expected_count=expected_count,
                cached_busy=busy,
                **({"confirmed_stopped": stopped} if stopped is not None else {}),
                **({"device_cleanup": device_cleanup} if device_cleanup is not None else {}),
            )
            committed = True
        except BaseException as failure:
            if device_cleanup is not None and not committed:
                # A lost database acknowledgement must never cancel an audited receipt.
                pending = await store.pending_history_cleanup(object_id=object_id, project=project, user_id=user_id)
                if pending:
                    raise
                await store.cleanup_phase(request["operationId"], "cancelled",
                                          "busy" if isinstance(failure, HistoryDeletionConflict) else "sql")
                try:
                    await manager.request(connector_id, "history.cleanup.cancel", device_cleanup, timeout=10)
                except Exception as exc:  # noqa: BLE001 - preserve the deletion error
                    logger.warning(
                        "device cleanup cancel failed connector_id={} error={}",
                        connector_id,
                        type(exc).__name__,
                    )
            raise
        audits = await store.pending_history_cleanup(
            object_id=object_id, project=project, user_id=user_id
        )
        await cleanup_deleted_history(
            store, timeline_buffer, runtime_state_cache, audits, terminals, manager
        )
    return ids


async def abandon_device_cleanup(object_id, *, user_id, project, store, manager, timeline_buffer, runtime_state_cache, terminals=None):
    audits = await store.pending_history_cleanup(object_id=object_id, project=project, user_id=user_id)
    if not audits:
        raise KeyError(object_id)
    for audit in audits:
        if not audit.get("device_cleanup_json"):
            continue
        plan = json.loads(audit["device_cleanup_json"])
        connector_id = plan["request"]["connectorId"]
        async with store.connector_lifecycle(connector_id):
            # Re-read after acquiring the same lock used by deletion and recovery.
            pending = await store.pending_history_cleanup(object_id=object_id, project=project, user_id=user_id)
            current = next((row for row in pending if row["id"] == audit["id"]), None)
            if current is None or not current.get("device_cleanup_json"):
                continue
            try:
                result = await manager.request(connector_id, "history.cleanup.cancel", plan, timeout=120)
            except Exception as exc:  # noqa: BLE001 - re-raised with the refusal code
                code = _cleanup_refusal(exc)
                if code is None:
                    raise
                raise DeviceCleanupIncomplete(code) from exc
            if result.get("released") is not True:
                raise DeviceCleanupIncomplete("device did not cancel cleanup")
            await store.abandon_device_cleanup(audit["id"])
            current = {**current, "device_cleanup_json": None}
            await cleanup_deleted_history(store, timeline_buffer, runtime_state_cache, [current], terminals)
