from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import json
import re
import time
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager, nullcontext
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from loguru import logger

from agent_server.core import execution_lifecycle as lc
from agent_server.core.api_namespace import api_v2_path
from agent_server.core.capabilities import (
    CATALOG_MODEL,
    CATALOG_PERMISSION,
    RUNTIME_ATTACHMENT,
    SESSION_INTERRUPT,
    SESSION_PLANNING,
    SESSION_SEND_MESSAGE,
    SESSION_STEER,
)
from agent_server.core.history_deletion import SessionDeletedError
from agent_server.core.models import (
    AttachmentRef,
    InlineAttachmentRef,
    MessageCreateRequest,
    RpcResponsePayload,
    SessionCreateAndStartRequest,
    SessionCreateRequest,
    SessionRuntimeState,
    SessionSelectionPatchRequest,
    SessionStatus,
    SessionSteerRequest,
    SessionView,
)
from agent_server.core.protocol import ProtocolCapabilitySet
from agent_server.core.runtime_identity import (
    SessionRuntimeBindingError,
    resolve_session_runtime_binding,
)
from agent_server.core.utc import utc_now
from agent_server.infra.connector_rpc import (
    ConnectorDispatchNotStartedError,
    ConnectorDispatchUnknownError,
    ConnectorOfflineError,
    ConnectorRpcError,
    ConnectorRpcManager,
)
from agent_server.infra.repositories.projects import _clean_workspace_path
from agent_server.services.device_runtimes import (
    DeviceRuntimeError,
    DeviceRuntimeService,
)
from agent_server.services.effective_capabilities import (
    derive_session_effective_capabilities,
    read_runtime_capability_facts,
    read_session_capability_facts,
)
from agent_server.services.repository_ports import SessionRunRepository
from agent_server.services.usage_events import (
    NullUsageRecorder,
    UsageRecorder,
    message_sent_event,
    session_created_event,
)


class SessionRunError(RuntimeError):
    status_code = 500

    def __init__(self, detail: Any) -> None:
        super().__init__(detail)
        self.detail = detail


class SessionRunNotFoundError(SessionRunError):
    status_code = 404


class SessionRunConflictError(SessionRunError):
    status_code = 409


class SessionRunUpstreamError(SessionRunError):
    status_code = 502


class SessionRunTimeoutError(SessionRunError):
    status_code = 504


class SessionRunInvalidConfigError(SessionRunError):
    status_code = 422


SESSION_SOURCE_ERROR_CODES = {
    "archived": "session_archived",
    "unavailable": "session_unavailable",
    "deleted": "session_deleted",
    "missing": "session_missing",
}


@dataclass(frozen=True, slots=True)
class PersistedInlineAttachment:
    file_id: str
    name: str
    media_type: str
    size: int
    sha256: str


class SessionRunService:
    def __init__(
        self,
        store: SessionRunRepository,
        manager: ConnectorRpcManager,
        device_runtimes: DeviceRuntimeService,
        *,
        usage_recorder: UsageRecorder | NullUsageRecorder | None = None,
        prepare_model_channel: Callable[..., Awaitable[str]] | None = None,
        admit_runtime: Callable[..., AbstractAsyncContextManager[None]] | None = None,
        quota_finished: Callable[[SessionView], Awaitable[None]] | None = None,
        review_user: Callable[[str], Awaitable[None]] | None = None,
    ) -> None:
        self._store = store
        self._manager = manager
        self._device_runtimes = device_runtimes
        self._usage = usage_recorder or NullUsageRecorder()
        self._prepare_model_channel = prepare_model_channel
        self._admit_runtime = admit_runtime
        self._quota_finished = quota_finished
        self._review_user = review_user

    async def finish_quota(self, session_id: str, *, stopped=False, resumed=False, expected=None):
        quota, changed = await self._store.finish_session_quota(session_id, stopped=stopped, resumed=resumed, expected=expected)
        if changed and quota and quota.get("state") != "limited" and self._quota_finished is not None:
            session = await self._store.get_session(session_id)
            # Never close a newer limit that raced with this completion.
            if session.quotaLimit == quota:
                await self._quota_finished(session)
        return quota

    def _admitted(self, connector_id: str, runtime_id: str, *, user_id: str) -> AbstractAsyncContextManager[None]:
        """Keep a model channel switch from restarting the runtime under this request."""
        if self._admit_runtime is None:
            return nullcontext()
        return self._admit_runtime(connector_id, runtime_id, user_id=user_id)

    async def create_session(
        self,
        payload: SessionCreateRequest,
        *,
        user_id: str,
    ) -> dict[str, Any]:
        try:
            connector = await self._store.get_connector(payload.connectorId)
            if connector.userId != user_id:
                raise KeyError(payload.connectorId)
        except KeyError:
            raise SessionRunNotFoundError("connector not found") from None
        project_id, project_cwd = await self._validate_project_binding(
            payload.projectId,
            connector_id=payload.connectorId,
            cwd=payload.cwd,
            user_id=user_id,
        )
        payload.cwd = project_cwd
        runtime_id = _request_runtime_id(payload)
        await self._require_runtime_instance(
            payload.connectorId,
            payload.runtime,
            runtime_id,
            user_id=user_id,
            require_running=False,
        )

        connector_result = None
        if payload.externalSessionId is not None:
            try:
                session = await self._store.create_session(
                    connector_id=payload.connectorId,
                    project_id=project_id,
                    user_id=user_id,
                    runtime=payload.runtime,
                    runtime_id=runtime_id,
                    external_session_id=payload.externalSessionId,
                    title=payload.title,
                    cwd=payload.cwd,
                )
            except SessionDeletedError:
                raise SessionRunConflictError({"code": "session_deleted", "message": "session was deleted"}) from None
            return {"session": session, "connectorResult": connector_result}

        raise SessionRunInvalidConfigError(
            "new sessions must use /sessions/create-and-start"
        )

    async def create_and_start_session(
        self,
        payload: SessionCreateAndStartRequest,
        *,
        user_id: str,
        reserved_session_id: str | None = None,
    ) -> dict[str, Any]:
        from agent_server.core.goal.models import GoalCreationIntent

        initial_content = payload.content
        if payload.skills and not payload.clientMessageId:
            payload.clientMessageId = str(uuid4())

        if (
            re.match(r"^/goal(?:\s|$)", payload.content.lstrip())
            and payload.goalIntent is None
        ):
            payload.content = payload.content.lstrip()[5:].strip()
            payload.goalIntent = GoalCreationIntent(
                operationId=payload.clientMessageId or str(uuid4())
            )
        if payload.goalIntent is not None:
            payload.content = payload.content.strip()
            if not payload.content:
                raise SessionRunInvalidConfigError("goal_objective_required")
        from agent_server.core.planning.commands import parse_plan_command
        from agent_server.core.planning.models import PlanningCreationIntent

        if payload.planningIntent is None and payload.goalIntent is None:
            intent = parse_plan_command(payload.content)
            if intent:
                if intent["command"] != "submit_task":
                    raise SessionRunInvalidConfigError("新会话的裸 /plan 只设置客户端意图，请填写规划任务后再发送。")
                payload.content = intent["content"]
                payload.planningIntent = PlanningCreationIntent(mode="plan", operationId=payload.clientMessageId or str(uuid4()))
        try:
            connector = await self._store.get_connector(payload.connectorId)
            if connector.userId != user_id:
                raise KeyError(payload.connectorId)
        except KeyError:
            raise SessionRunNotFoundError("connector not found") from None
        project_id, project_cwd = await self._validate_project_binding(
            payload.projectId,
            connector_id=payload.connectorId,
            cwd=payload.cwd,
            user_id=user_id,
            task_group_session_id=reserved_session_id,
        )
        payload.cwd = project_cwd
        runtime_id = _request_runtime_id(payload)
        if self._prepare_model_channel is not None:
            runtime_id = await self._prepare_model_channel(payload.connectorId, runtime_id, user_id=user_id)
            payload.runtimeId = runtime_id
        async with self._admitted(payload.connectorId, runtime_id, user_id=user_id):
            return await self._create_and_start_admitted(
                payload, user_id=user_id, runtime_id=runtime_id, project_id=project_id,
                reserved_session_id=reserved_session_id,
                initial_content=initial_content,
            )

    async def _create_and_start_admitted(
        self,
        payload: SessionCreateAndStartRequest,
        *,
        user_id: str,
        runtime_id: str,
        project_id: str | None,
        reserved_session_id: str | None = None,
        initial_content: str | None = None,
    ) -> dict[str, Any]:
        await self._require_runtime_instance(
            payload.connectorId,
            payload.runtime,
            runtime_id,
            user_id=user_id,
            require_running=True,
        )
        if not await self._manager.is_online(payload.connectorId):
            raise SessionRunConflictError("connector is offline")
        if payload.attachments:
            await self._require_runtime_capability(
                payload.connectorId,
                payload.runtime,
                runtime_id,
                RUNTIME_ATTACHMENT,
                user_id=user_id,
                attachment_media_types=[attachment.mediaType for attachment in payload.attachments],
            )

        if payload.goalIntent is not None:
            await self._require_runtime_capability(
                payload.connectorId,
                payload.runtime,
                payload.runtimeId or payload.runtime,
                "session.goal",
                user_id=user_id,
                live=True,
            )
            payload.clientMessageId = (
                payload.clientMessageId or payload.goalIntent.operationId
            )
            previous = await self._store.reserve_goal_creation(payload, user_id=user_id)
            if previous is not None:
                if not previous.get("sessionId"):
                    raise SessionRunConflictError("goal_creation_outcome_unknown")
                existing = await self._store.get_session(
                    previous["sessionId"], user_id=user_id
                )
                return {
                    "session": existing,
                    "connectorResult": previous.get("connectorResult")
                    or {"ok": False, "code": "goal_outcome_unknown"},
                    "attachments": previous.get("attachments", []),
                }
        if payload.planningIntent is not None:
            await self._require_runtime_capability(payload.connectorId, payload.runtime, runtime_id, SESSION_PLANNING, user_id=user_id, live=True)
            payload.clientMessageId = payload.clientMessageId or payload.planningIntent.operationId
            fingerprint = hashlib.sha256(json.dumps(payload.model_dump(mode="json", exclude={"skills"} if not payload.skills else set()), sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            try:
                previous = await self._store.reserve_planning_creation(payload.connectorId, runtime_id, payload.planningIntent.operationId, fingerprint)
            except ValueError as exc:
                raise SessionRunConflictError(str(exc)) from exc
            if previous is not None:
                if not previous.get("sessionId"):
                    raise SessionRunConflictError("规划会话创建结果尚不确定，请先刷新设备会话列表；不要重复创建。")
                existing = await self._store.get_session(previous["sessionId"], user_id=user_id)
                return {"session": existing, "connectorResult": previous.get("connectorResult") or {"ok": False, "code": "command_outcome_unknown", "message": "首轮派发结果尚不确定，请查看会话状态。"}, "attachments": previous.get("attachments", [])}

        selections = _selections_from_mapping(payload.selections)
        session = await self._store.create_session(
            **({"session_id": reserved_session_id} if reserved_session_id else {}),
            connector_id=payload.connectorId,
            project_id=project_id,
            user_id=user_id,
            runtime=payload.runtime,
            runtime_id=runtime_id,
            external_session_id=None,
            title=payload.title,
            cwd=payload.cwd,
            selections=selections,
            takeover=True,
        )
        await self._grant_created_workdir(session, payload.cwd, user_id=user_id)
        if payload.planningIntent is not None:
            await self._store.save_planning_creation(payload.connectorId, runtime_id, payload.planningIntent.operationId, {"sessionId": session.id})
        return await self._dispatch_initial_message(
            session, payload, user_id=user_id, runtime_id=runtime_id,
            initial_content=initial_content,
            lifecycle_source="scheduled" if reserved_session_id and reserved_session_id.startswith("sess_scheduled_") else "user",
        )

    async def _codex_account_binding(self, user_id, connector_id, runtime_id, *, resuming=False):
        enabled = (await self._store.ai_preferences(user_id)).get("autoConsumeResetCredit") is True
        if enabled or resuming:
            try:
                await self._store.request_codex_rediscovery(user_id, connector_id, runtime_id)
            except Exception as exc:  # Optional discovery must not block conversation delivery.
                logger.debug("Codex login rediscovery unavailable: {}", type(exc).__name__)
        return enabled

    async def _dispatch_initial_message(
        self, session, payload, *, user_id, runtime_id, receipt=None, initial_content=None,
        initial_attachments=None, lifecycle_source="user",
    ):
        """First native message, including a proven pre-dispatch recovery.

        The original creation payload is a non-final receipt checkpoint; it is
        replaced by the real result on dispatch. Unknown never enters here again.
        """
        selections = _selections_from_mapping(payload.selections)
        params: dict[str, Any] = {
            "runtime": payload.runtime,
            "runtimeId": runtime_id,
            "sessionId": session.id,
            "content": payload.content,
        }
        if payload.runtime == "codex":
            params["autoResetAccountBinding"] = await self._codex_account_binding(
                user_id, session.connectorId, runtime_id
            )
        if payload.skills:
            params["skills"] = payload.skills
        if payload.goalIntent is not None:
            params["goalIntent"] = payload.goalIntent.model_dump(mode="json")
        if payload.planningIntent is not None:
            params["planningIntent"] = dict(payload.planningIntent)
        if payload.title is not None:
            params["title"] = payload.title
        if payload.cwd is not None:
            params["cwd"] = payload.cwd
        if selections:
            params["selections"] = selections
        if payload.runtimeOptions:
            params["runtimeOptions"] = dict(payload.runtimeOptions)
        if payload.clientMessageId:
            params["clientMessageId"] = payload.clientMessageId
        persisted_attachment_refs: list[dict[str, Any]] = []
        if initial_attachments is not None:
            attachment_payloads = await self._attachment_payloads(
                session_id=session.id, user_id=user_id,
                file_ids=[ref["fileId"] for ref in initial_attachments],
            )
            persisted_attachment_refs = [_timeline_attachment_payload(item) for item in attachment_payloads]
            params["attachments"] = attachment_payloads
            params["timelineAttachments"] = persisted_attachment_refs
        elif payload.attachments:
            persisted_attachments = await self._persist_inline_attachments(
                session_id=session.id,
                user_id=user_id,
                attachments=payload.attachments,
            )
            persisted_attachment_refs = [
                _timeline_payload_from_persisted_inline_attachment(attachment)
                for attachment in persisted_attachments
            ]
            params["attachments"] = [
                _connector_attachment_reference_payload(attachment)
                for attachment in persisted_attachments
            ]
            params["timelineAttachments"] = persisted_attachment_refs

        message = MessageCreateRequest(
            content=payload.content if initial_content is None else initial_content, skills=payload.skills,
            attachments=[AttachmentRef(fileId=ref["fileId"]) for ref in persisted_attachment_refs],
            clientMessageId=payload.clientMessageId,
        )
        receipt = receipt or await self._claim_message_receipt(
            session.id, message, initial_payload={
                "request": payload.model_dump(mode="json", exclude={"attachments"}),
                "attachments": persisted_attachment_refs,
            },
        )
        if receipt and receipt["status"] == "duplicate":
            return {"session": session, "connectorResult": receipt["result"],
                    "attachments": persisted_attachment_refs}
        if receipt and not receipt.get("initialNotStarted", True):
            await self._finish_client_message(
                session.id, payload.clientMessageId, receipt["attemptId"], "unknown",
                error_code="initial_session_binding_unknown",
            )
            raise SessionRunConflictError(_unconfirmed_creation_detail(
                session.id, "initial_session_binding_unknown",
                "native session may exist; refresh its binding before retrying",
            ))
        binding = None
        try:
            binding = await self._accept_execution_work(
                session.id, source=lifecycle_source, receipt=receipt,
                client_message_id=payload.clientMessageId,
            )
            if binding:
                params["executionBinding"] = binding
                if receipt:
                    await self._bind_client_message(
                        session.id, payload.clientMessageId, receipt["attemptId"], binding,
                    )
        except Exception as exc:
            if receipt:
                await self._finish_client_message(
                    session.id, payload.clientMessageId, receipt["attemptId"], "failed",
                    error_code="pre_dispatch_failed", error_message=str(exc), not_dispatched=True,
                )
            await self._control_execution_work(session.id, binding, "failed")
            raise

        try:
            if payload.goalIntent is not None:
                await self._store.save_goal_creation(
                    payload, user_id=user_id, result={"sessionId": session.id}
                )
                request = {
                    "operationId": payload.goalIntent.operationId,
                    "expectedRevision": 0,
                    "action": "set",
                    "objective": payload.content,
                    "attachments": [
                        {
                            key: ref.get(key)
                            for key in ("fileId", "name", "mediaType", "size", "sha256")
                        }
                        for ref in persisted_attachment_refs
                    ],
                }
                await self._store.reserve_goal_operation(session.id, request)
                await self._store.mark_goal_dispatched(
                    session.id, payload.goalIntent.operationId
                )
            await self._store.start_active_run(
                session_id=session.id,
                runtime=payload.runtime,
                runtime_id=runtime_id,
                params=params,
            )
        except Exception as exc:
            if receipt:
                await self._finish_client_message(
                    session.id, payload.clientMessageId, receipt["attemptId"], "failed",
                    error_code="pre_dispatch_failed", error_message=str(exc), not_dispatched=True,
                )
            await self._control_execution_work(session.id, binding, "failed")
            raise
        try:
            connector_result = await self._manager.request(
                payload.connectorId,
                "session.create",
                params,
                timeout=60,
                **({"late_callback": self._receipt_late_callback(
                    session, message, receipt, binding, creation=True,
                )} if receipt else {}),
            )
        except ConnectorDispatchNotStartedError as exc:
            await self._store.clear_active_run(session.id, expected_binding=binding)
            await self._control_execution_work(session.id, binding, "failed")
            if receipt:
                await self._finish_client_message(
                    session.id, payload.clientMessageId, receipt["attemptId"], "failed",
                    error_code="not_dispatched", error_message=str(exc), not_dispatched=True,
                )
            discarded = await self._store.discard_unstarted_session(session.id)
            if discarded:
                await self._store.delete_runtime_session_files([session.id])
            raise SessionRunConflictError({
                "code": "not_dispatched", "message": str(exc), "sessionId": session.id,
                "platformSessionCreated": not discarded, "resultUnknown": False,
                "retryable": True,
            }) from exc
        except ConnectorOfflineError as exc:
            if receipt:
                await self._finish_client_message(
                    session.id, payload.clientMessageId, receipt["attemptId"], "unknown",
                    error_code="dispatch_unknown", error_message=str(exc),
                )
            raise SessionRunConflictError(_unconfirmed_creation_detail(
                session.id, "connector_offline", str(exc),
            )) from exc
        except ConnectorRpcError as exc:
            if receipt:
                await self._finish_client_message(
                    session.id, payload.clientMessageId, receipt["attemptId"], "unknown",
                    error_code=exc.code, error_message=exc.message,
                )
            raise SessionRunUpstreamError({
                "code": exc.code,
                "message": exc.message or exc.code,
                "sessionId": session.id,
                "platformSessionCreated": True,
                "resultUnknown": True,
                "retryable": False,
            }) from exc
        except asyncio.CancelledError:
            if receipt:
                await asyncio.shield(self._finish_client_message(
                    session.id, payload.clientMessageId, receipt["attemptId"], "unknown",
                    error_code="request_cancelled",
                ))
            raise
        except Exception as exc:
            if receipt:
                await self._finish_client_message(
                    session.id, payload.clientMessageId, receipt["attemptId"], "unknown",
                    error_code="dispatch_unknown", error_message=str(exc),
                )
            raise

        if not isinstance(connector_result, dict):
            if receipt:
                await self._finish_client_message(
                    session.id, payload.clientMessageId, receipt["attemptId"], "unknown",
                    error_code="invalid_connector_result",
                )
            raise SessionRunUpstreamError(_unconfirmed_creation_detail(
                session.id, "invalid_connector_result", "connector did not return a session result",
            ))
        if payload.goalIntent is not None:
            goal_result = connector_result.get("goal")
            if isinstance(goal_result, dict):
                goal_result = {**goal_result, "state": None}
                connector_result["goal"] = goal_result
                await self._store.save_goal_operation(session.id, goal_result)
            await self._store.save_goal_creation(
                payload,
                user_id=user_id,
                result={
                    "sessionId": session.id,
                    "connectorResult": connector_result,
                    "attachments": persisted_attachment_refs,
                },
            )
        dispatch_state = self._dispatch_result_state(connector_result)
        if dispatch_state == "unknown":
            if receipt:
                await self._finish_client_message(
                    session.id, payload.clientMessageId, receipt["attemptId"], "unknown",
                    error_code=str(connector_result.get("code") or "dispatch_unknown"),
                )
            raise SessionRunConflictError(_unconfirmed_creation_detail(
                session.id, "dispatch_unknown", "initial message dispatch outcome is unknown",
            ))
        if dispatch_state == "failed":
            try:
                resolve_session_runtime_binding(
                    connector_result, session_id=session.id,
                    runtime_type=payload.runtime, runtime_id=runtime_id,
                )
            except SessionRuntimeBindingError as exc:
                if receipt:
                    await self._finish_client_message(
                        session.id, payload.clientMessageId, receipt["attemptId"], "unknown",
                        error_code="invalid_runtime_binding",
                    )
                raise SessionRunUpstreamError(_unconfirmed_creation_detail(
                    session.id, "invalid_runtime_binding", str(exc),
                )) from exc
            await self._store.clear_active_run(session.id)
            await self._control_execution_work(session.id, binding, "failed")
            # IDs in a refusal can be deterministic placeholders, not native sessions.
            # Only explicit pre-admission evidence permits rolling back the allocation.
            not_started = (
                connector_result.get("created") is False
                and connector_result.get("messageAccepted") is False
                and connector_result.get("sessionId") == session.id
                and connector_result.get("runtime", payload.runtime) == payload.runtime
                and connector_result.get("runtimeId", runtime_id) == runtime_id
            )
            if (not not_started and connector_result.get("created") is not False
                    and isinstance(connector_result.get("externalSessionId"), str)
                    and connector_result["externalSessionId"]):
                # A native thread can be allocated before its first message is
                # rejected. Preserve a proven binding rather than recreate it.
                try:
                    resolve_session_runtime_binding(
                        connector_result, session_id=session.id,
                        runtime_type=payload.runtime, runtime_id=runtime_id,
                    )
                except SessionRuntimeBindingError:
                    pass
                else:
                    await self._store.upsert_connector_session(
                        connector_id=payload.connectorId, session_id=session.id,
                        runtime=payload.runtime, runtime_id=runtime_id,
                        external_session_id=connector_result["externalSessionId"],
                        title=session.title, cwd=session.cwd,
                        last_synced_at=utc_now(), origin="platform",
                    )
            if receipt:
                await self._finish_client_message(
                    session.id, payload.clientMessageId, receipt["attemptId"], "failed",
                    error_code=str(connector_result.get("code") or "runtime_operation_failed"),
                    not_dispatched=not_started,
                )
            discarded = not_started and await self._store.discard_unstarted_session(session.id)
            if discarded:
                await self._store.delete_runtime_session_files([session.id])
            else:
                await self._persist_operation_source_state(session, connector_result)
            raise SessionRunConflictError({
                "code": connector_result.get("code") or "runtime_operation_failed",
                "message": connector_result.get("message") or "runtime rejected session creation",
                "sessionId": session.id,
                "platformSessionCreated": not discarded,
                "created": connector_result.get("created"),
                "messageAccepted": connector_result.get("messageAccepted"),
                "resultUnknown": not discarded,
                "retryable": False,
            })
        try:
            resolve_session_runtime_binding(
                connector_result,
                session_id=session.id,
                runtime_type=payload.runtime,
                runtime_id=runtime_id,
            )
        except SessionRuntimeBindingError as exc:
            if receipt:
                await self._finish_client_message(
                    session.id, payload.clientMessageId, receipt["attemptId"], "unknown",
                    error_code="invalid_runtime_binding", error_message=str(exc),
                )
            await self._mark_create_and_start_failed(
                session.id,
                runtime=payload.runtime,
                code="invalid_runtime_binding",
                message=str(exc),
            )
            detail = _unconfirmed_creation_detail(
                session.id, "invalid_runtime_binding", str(exc),
            )
            # Expose the expected binding alongside the rejected connector identity.
            # The caller can diagnose the mismatch without parsing a human message.
            detail.update(
                runtime=payload.runtime,
                runtimeId=runtime_id,
                connectorIdentity={
                    field: connector_result[field]
                    for field in ("sessionId", "runtime", "runtimeId")
                    if field in connector_result
                },
            )
            raise SessionRunUpstreamError(detail) from exc
        external_session_id = connector_result.get("externalSessionId")
        if external_session_id is not None and (
            not isinstance(external_session_id, str) or not external_session_id
        ):
            if receipt:
                await self._finish_client_message(
                    session.id, payload.clientMessageId, receipt["attemptId"], "unknown",
                    error_code="missing_external_session_id",
                )
            await self._mark_create_and_start_failed(
                session.id,
                runtime=payload.runtime,
                code="missing_external_session_id",
                message="connector returned an invalid external session id",
            )
            raise SessionRunUpstreamError(_unconfirmed_creation_detail(
                session.id, "missing_external_session_id", "connector returned an invalid external session id",
            ))
        if receipt:
            await self._finish_client_message(
                session.id, payload.clientMessageId, receipt["attemptId"],
                "dispatched", result=connector_result,
            )
        await self._store.start_active_run(
            session_id=session.id,
            runtime=payload.runtime,
            runtime_id=runtime_id,
            external_session_id=external_session_id if isinstance(external_session_id, str) else None,
            params=params,
        )
        session = await self._store.upsert_connector_session(
            connector_id=payload.connectorId,
            session_id=session.id,
            runtime=payload.runtime,
            runtime_id=runtime_id,
            external_session_id=external_session_id if isinstance(external_session_id, str) else None,
            title=payload.title,
            cwd=payload.cwd,
            last_synced_at=utc_now(),
            origin="platform",
        )
        if payload.planningIntent is not None:
            await self._store.save_planning_creation(payload.connectorId, runtime_id, payload.planningIntent.operationId,
                {"sessionId": session.id, "connectorResult": connector_result, "attachments": persisted_attachment_refs})
            if not payload.content.strip() and not payload.attachments:
                await self._store.clear_active_run(session.id)
        if payload.goalIntent is not None:
            await self._store.save_goal_creation(
                payload,
                user_id=user_id,
                result={
                    "sessionId": session.id,
                    "connectorResult": connector_result,
                    "attachments": persisted_attachment_refs,
                },
            )
        await self._usage.record(session_created_event(session, user_id=user_id))
        if payload.skills:
            await self._store.record_skill_usage(session, payload.clientMessageId, payload.skills, user_id)
        await self._usage.record(
            message_sent_event(
                session,
                user_id=user_id,
                client_message_id=payload.clientMessageId,
            )
        )
        return {
            "session": session,
            "connectorResult": connector_result,
            "attachments": persisted_attachment_refs,
        }

    async def _validate_project_binding(
        self,
        project_id: str | None,
        *,
        connector_id: str,
        cwd: str | None,
        user_id: str,
        task_group_session_id: str | None = None,
    ) -> tuple[str, str]:
        if not project_id:
            raise SessionRunInvalidConfigError(
                {
                    "code": "project_required",
                    "message": "a project must be selected for every session",
                }
            )
        try:
            project = await self._store.get_project(project_id, user_id=user_id)
        except KeyError:
            raise SessionRunNotFoundError("project not found") from None
        if project.connectorId != connector_id:
            raise SessionRunInvalidConfigError(
                {
                    "code": "project_workspace_mismatch",
                    "message": (
                        "project connector and workspace must match the session"
                    ),
                }
            )
        if task_group_session_id and await self._store.get_task_group_session_project(
            session_id=task_group_session_id, connector_id=connector_id, cwd=cwd, user_id=user_id
        ) == project.id:
            return project.id, cwd
        if cwd is None:
            # Keep the connector request and the persisted session on the
            # project's canonical workspace path.
            cwd = project.workspacePath
        else:
            try:
                _cleaned_cwd, cwd_key = _clean_workspace_path(cwd, None)
                _project_path, project_key = _clean_workspace_path(
                    project.workspacePath,
                    None,
                )
            except ValueError:
                cwd_key = ""
                project_key = "__invalid__"
            if cwd_key != project_key:
                raise SessionRunInvalidConfigError(
                    {
                        "code": "project_workspace_mismatch",
                        "message": (
                            "project connector and workspace must match the session"
                        ),
                    }
                )
        return project.id, project.workspacePath

    async def _mark_create_and_start_failed(
        self,
        session_id: str,
        *,
        runtime: str,
        code: str,
        message: str,
    ) -> None:
        await self._store.clear_active_run(session_id)

    @staticmethod
    def _message_digest(payload: MessageCreateRequest) -> str:
        # Only the message fields shared by create/send/steer participate.
        # Creation metadata never turns this into a cross-session request ID.
        return hashlib.sha256(json.dumps(
            payload.model_dump(mode="json", exclude={"clientMessageId"}),
            sort_keys=True, ensure_ascii=False,
        ).encode()).hexdigest()

    async def _claim_message_receipt(self, session_id, payload, *, initial_payload=None):
        if not payload.clientMessageId:
            return None
        claim = await self._claim_client_message(
            session_id, payload.clientMessageId, self._message_digest(payload),
            initial_payload=initial_payload,
        )
        errors = {
            "conflict": ("client_message_conflict", "clientMessageId was already used with different content"),
            "unknown": ("client_message_unknown", "previous dispatch outcome is unknown; automatic retry is disabled"),
            "in_progress": ("client_message_in_progress", "the same clientMessageId is still being processed"),
        }
        if claim["status"] in errors:
            code, message = errors[claim["status"]]
            raise SessionRunConflictError({"code": code, "message": message})
        return claim

    async def _replay_message(self, session_id, payload):
        if not payload.clientMessageId:
            return None
        existing = await self._lookup_client_message(
            session_id, payload.clientMessageId, self._message_digest(payload),
        )
        if existing is None:
            return None
        if existing["status"] == "duplicate":
            result = existing["result"]
            if (hasattr(self._store, "resume_queue_sent")
                    and await self._store.resume_queue_sent(session_id, payload)):
                result = {**result, "queueConsumed": True}
            return RpcResponsePayload(ok=True, result=result)
        if existing["status"] == "conflict":
            raise SessionRunConflictError({
                "code": "client_message_conflict",
                "message": "clientMessageId was already used with different content",
            })
        raise SessionRunConflictError({
            "code": "client_message_unknown",
            "message": "previous dispatch outcome is unknown; automatic retry is disabled",
        })

    async def _initial_message_checkpoint(self, session_id, payload):
        from sqlalchemy import select
        from agent_server.infra.db.schema import client_message_receipts as receipts

        async with self._store._engine.connect() as conn:
            raw = (await conn.execute(select(receipts.c.result_json).where(
                receipts.c.session_id == session_id,
                receipts.c.client_message_id == payload.clientMessageId,
                receipts.c.content_digest == self._message_digest(payload),
                receipts.c.state.in_(["claimed", "failed", "unknown"]),
            ))).scalar_one_or_none()
        if raw is None:
            return None
        try:
            original = json.loads(raw).get("_aa_initial_message_v1")
            if original is None:
                return None
            attachments = original["attachments"]
            if not isinstance(attachments, list):
                raise ValueError("invalid initial attachment checkpoint")
            for ref in attachments:
                AttachmentRef.model_validate({"fileId": ref["fileId"]})
            return SessionCreateAndStartRequest.model_validate(original["request"]), attachments
        except (ValueError, TypeError, AttributeError, KeyError) as exc:
            raise SessionRunConflictError({"code": "initial_checkpoint_invalid"}) from exc

    def _receipt_late_callback(self, session, payload, receipt, binding, *, creation=False):
        if receipt is None:
            return None

        async def reconcile(response):
            result = response.get("result")
            error = response.get("error") or {}
            state = (self._dispatch_result_state(result) if response.get("ok") is True
                     else "failed" if error.get("type") == "not_started" else "unknown")
            if creation and response.get("ok") is True:
                try:
                    if not isinstance(result, dict):
                        raise ValueError("creation result is not an object")
                    resolve_session_runtime_binding(
                        result, session_id=session.id, runtime_type=session.runtime,
                        runtime_id=_session_runtime_id(session),
                    )
                    external = result.get("externalSessionId")
                    if external is not None and (not isinstance(external, str) or not external):
                        raise ValueError("invalid external session id")
                except (ValueError, SessionRuntimeBindingError):
                    state = "unknown"
            changed = await self._finish_client_message(
                session.id, payload.clientMessageId, receipt["attemptId"], state,
                result=result,
                error_code=(None if state == "dispatched" else str(
                    (result.get("code") if isinstance(result, dict) else None)
                    or error.get("code") or "late_ack_unknown")),
                not_dispatched=(state == "failed" and (
                    error.get("type") == "not_started"
                    or (creation and isinstance(result, dict)
                        and result.get("created") is False
                        and result.get("messageAccepted") is False)
                )),
            )
            if state == "failed" and changed and binding:
                await self._control_execution_work(session.id, binding, "failed")
                await self._store.clear_active_run(session.id, expected_binding=binding)

        return reconcile

    async def _lookup_client_message(
        self, session_id: str, client_message_id: str, digest: str
    ) -> dict[str, Any] | None:
        """Read an existing receipt before admission/busy checks.

        A completed dispatch is a durable result and must replay even if the
        native session is currently busy.
        """
        from sqlalchemy import select
        from agent_server.infra.db.schema import client_message_receipts as receipts

        await self._reconcile_client_message(session_id)
        async with self._store._engine.begin() as conn:
            # Public retries must persist the same conservative recovery used
            # by claim(), even when admission is currently busy/offline.
            from sqlalchemy import update, or_
            await conn.execute(
                update(receipts).where(
                    receipts.c.session_id == session_id,
                    receipts.c.client_message_id == client_message_id,
                    receipts.c.content_digest == digest,
                    receipts.c.state == "claimed",
                    receipts.c.phase != "claimed",
                    or_(receipts.c.lease_expires_at.is_(None),
                        receipts.c.lease_expires_at < utc_now()),
                ).values(state="unknown", phase="unknown", lease_expires_at=None,
                         updated_at=utc_now(), error_code="stale_claim_dispatch_unknown")
            )
            row = (
                await conn.execute(
                    select(
                        receipts.c.content_digest,
                        receipts.c.state,
                        receipts.c.result_json,
                        receipts.c.phase,
                        receipts.c.lease_expires_at,
                    ).where(
                        receipts.c.session_id == session_id,
                        receipts.c.client_message_id == client_message_id,
                    )
                )
            ).mappings().one_or_none()
        if row is None:
            return None
        if row["content_digest"] != digest:
            return {"status": "conflict"}
        if row["state"] == "dispatched" and row["result_json"]:
            try:
                return {"status": "duplicate", "result": json.loads(row["result_json"])}
            except (TypeError, json.JSONDecodeError):
                return {"status": "unknown"}
        if row["state"] == "unknown":
            return {"status": "unknown"}
        if row["state"] == "claimed" and row["phase"] != "claimed":
            return {"status": "unknown"}
        return None

    @staticmethod
    def _lease_now(seconds: int = 300) -> str:
        return datetime.fromtimestamp(
            time.time() + seconds, timezone.utc
        ).isoformat().replace("+00:00", "Z")

    async def _claim_client_message(
        self, session_id: str, client_message_id: str, digest: str, *, initial_payload=None,
    ) -> dict[str, Any]:
        """Atomically claim a client message or return its durable outcome.

        A lease plus phase lets a later request distinguish a crashed attempt
        that never entered the transport (safe to retry) from one that may
        have reached the Connector (unknown, never blind-retried).
        """
        from sqlalchemy import select, update
        from sqlalchemy.dialects.postgresql import insert as pg_insert
        from agent_server.infra.db.schema import client_message_receipts as receipts

        now = utc_now()
        lease = self._lease_now()
        attempt_id = "att_" + uuid4().hex
        checkpoint = ({"_aa_initial_message_v1": initial_payload}
                      if initial_payload is not None else None)

        def claimed_result(attempt, context, safe):
            result = {"status": "claimed", "attemptId": attempt}
            if context is not None:
                result.update(initialPayload=context, initialNotStarted=safe)
            return result

        async with self._store._engine.begin() as conn:
            inserted = await conn.execute(
                pg_insert(receipts)
                .values(
                    session_id=session_id,
                    client_message_id=client_message_id,
                    content_digest=digest,
                    state="claimed",
                    phase="claimed",
                    attempt_id=attempt_id,
                    lease_expires_at=lease,
                    created_at=now,
                    updated_at=now,
                    result_json=json.dumps(checkpoint, ensure_ascii=False) if checkpoint else None,
                )
                .on_conflict_do_nothing(
                    index_elements=["session_id", "client_message_id"]
                )
                .returning(receipts.c.client_message_id)
            )
            if inserted.first() is not None:
                return claimed_result(attempt_id, initial_payload, True)

            row = (
                await conn.execute(
                    select(
                        receipts.c.content_digest,
                        receipts.c.state,
                        receipts.c.result_json,
                        receipts.c.phase,
                        receipts.c.lease_expires_at,
                    ).where(
                        receipts.c.session_id == session_id,
                        receipts.c.client_message_id == client_message_id,
                    ).with_for_update()
                )
            ).mappings().one()
            if row["content_digest"] != digest:
                return {"status": "conflict"}
            if row["state"] == "dispatched" and row["result_json"]:
                try:
                    return {"status": "duplicate", "result": json.loads(row["result_json"])}
                except (TypeError, json.JSONDecodeError):
                    return {"status": "unknown"}
            if row["state"] in {"unknown", "dispatched"}:
                return {"status": "unknown"}

            context = None
            if row["result_json"]:
                try:
                    context = json.loads(row["result_json"]).get("_aa_initial_message_v1")
                except (ValueError, AttributeError, TypeError):
                    return {"status": "unknown"}
                if context is not None and not isinstance(context, dict):
                    return {"status": "unknown"}

            expired = (
                row["lease_expires_at"] is None
                or str(row["lease_expires_at"]) < now
            )
            if row["state"] == "claimed" and expired:
                if row["phase"] == "claimed":
                    # Proven not to have entered the transport. Fence the old
                    # attempt before allowing a new claim.
                    await conn.execute(
                        update(receipts)
                        .where(
                            receipts.c.session_id == session_id,
                            receipts.c.client_message_id == client_message_id,
                            receipts.c.state == "claimed",
                            receipts.c.phase == "claimed",
                        )
                        .values(
                            state="failed",
                            phase="not_dispatched",
                            error_code="stale_claim_not_dispatched",
                            error_message="previous claim never entered dispatch",
                            updated_at=now,
                        )
                    )
                    row = {**dict(row), "state": "failed", "phase": "not_dispatched"}
                else:
                    await conn.execute(
                        update(receipts)
                        .where(
                            receipts.c.session_id == session_id,
                            receipts.c.client_message_id == client_message_id,
                            receipts.c.state == "claimed",
                        )
                        .values(
                            state="unknown",
                            phase="unknown",
                            error_code="stale_claim_dispatch_unknown",
                            error_message="previous claim may have reached the Connector",
                            updated_at=now,
                        )
                    )
                    return {"status": "unknown"}
            if row["state"] == "claimed":
                return {"status": "in_progress"}
            if row["state"] == "failed":
                attempt_id = "att_" + uuid4().hex
                retried = await conn.execute(
                    update(receipts)
                    .where(
                        receipts.c.session_id == session_id,
                        receipts.c.client_message_id == client_message_id,
                        receipts.c.content_digest == digest,
                        receipts.c.state == "failed",
                    )
                    .values(
                        state="claimed",
                        phase="claimed",
                        attempt_id=attempt_id,
                        lease_expires_at=lease,
                        result_json=row["result_json"] if context is not None else None,
                        error_code=None,
                        error_message=None,
                        updated_at=now,
                        dispatched_at=None,
                        work_id=None,
                        lifecycle_attempt_id=None,
                    )
                )
                if retried.rowcount:
                    return claimed_result(attempt_id, context, row["phase"] == "not_dispatched")
                return {"status": "in_progress"}
            return {"status": "in_progress"}

    async def _bind_client_message(
        self, session_id: str, client_message_id: str, attempt_id: str, binding
    ) -> None:
        if not binding:
            return
        from sqlalchemy import update
        from agent_server.infra.db.schema import client_message_receipts as receipts

        async with self._store._engine.begin() as conn:
            await conn.execute(
                update(receipts)
                .where(
                    receipts.c.session_id == session_id,
                    receipts.c.client_message_id == client_message_id,
                    receipts.c.attempt_id == attempt_id,
                )
                .values(
                    work_id=binding.get("workId"),
                    lifecycle_attempt_id=binding.get("attemptId"),
                    updated_at=utc_now(),
                )
            )

    async def _start_client_dispatch(
        self, session_id: str, client_message_id: str, attempt_id: str
    ) -> bool:
        """Fence the claim immediately before touching the transport."""
        from sqlalchemy import update
        from agent_server.infra.db.schema import client_message_receipts as receipts

        async with self._store._engine.begin() as conn:
            result = await conn.execute(
                update(receipts)
                .where(
                    receipts.c.session_id == session_id,
                    receipts.c.client_message_id == client_message_id,
                    receipts.c.attempt_id == attempt_id,
                    receipts.c.state == "claimed",
                    receipts.c.phase == "claimed",
                    receipts.c.lease_expires_at >= utc_now(),
                )
                .values(
                    phase="sending",
                    lease_expires_at=self._lease_now(180),
                    updated_at=utc_now(),
                )
            )
        return bool(result.rowcount)

    async def _finish_client_message(
        self,
        session_id: str,
        client_message_id: str,
        attempt_id: str,
        state: str,
        *,
        result: Any = None,
        error_code: str | None = None,
        error_message: str | None = None,
        not_dispatched: bool = False,
    ) -> bool:
        """CAS the receipt outcome; a late attempt cannot overwrite a newer one."""
        from sqlalchemy import update, or_, and_
        from agent_server.infra.db.schema import client_message_receipts as receipts

        values: dict[str, Any] = {
            "state": state,
            "phase": "not_dispatched" if state == "failed" and not_dispatched else state,
            "updated_at": utc_now(),
            "lease_expires_at": None,
            "error_code": error_code,
            "error_message": error_message,
        }
        if state == "dispatched":
            values["result_json"] = json.dumps(
                result, ensure_ascii=False, separators=(",", ":")
            )
            values["dispatched_at"] = utc_now()
        async with self._store._engine.begin() as conn:
            updated = await conn.execute(
                update(receipts)
                .where(
                    receipts.c.session_id == session_id,
                    receipts.c.client_message_id == client_message_id,
                    receipts.c.attempt_id == attempt_id,
                    or_(
                        receipts.c.state.in_(["claimed", "unknown"]),
                        and_(
                            state == "dispatched",
                            receipts.c.state == "dispatched",
                            receipts.c.result_json == '{"ok":true,"reconciled":"native_terminal"}',
                        ),
                    ),
                )
                .values(**values)
            )
        if state == "unknown":
            await self._reconcile_client_message(session_id)
        return bool(updated.rowcount)

    async def _reconcile_client_message(self, session_id: str) -> None:
        read = getattr(self._store, "read_execution_lifecycle", None)
        if read is not None:
            from agent_server.services.connector_notifications import _reconcile_client_receipts
            reg, _ = await read(session_id)
            if reg is not None:
                await _reconcile_client_receipts(self._store, session_id, reg)

    @staticmethod
    def _dispatch_result_state(result: Any) -> str:
        if not isinstance(result, dict):
            return "dispatched"
        if result.get("messageAccepted") is True:
            return "dispatched"
        if (("messageAccepted" in result and result["messageAccepted"] is None)
                or (result.get("messageAccepted") is None
             and result.get("phase") in {"outcome_unknown", "unknown"})
                or result.get("code") in {"operation_outcome_unknown",
                                          "command_outcome_unknown", "message_outcome_unknown"}):
            return "unknown"
        if any(result.get(field) is False for field in ("ok", "accepted", "messageAccepted")):
            return "failed"
        return "dispatched"

    async def send_message(
        self,
        session_id: str,
        payload: MessageCreateRequest,
        *,
        user_id: str,
        automation: bool = False,
        lifecycle_source: str = "user",
        resume_account: str | None = None,
    ) -> RpcResponsePayload:
        try:
            session = await self._store.get_session(session_id, user_id=user_id)
        except KeyError:
            raise SessionRunNotFoundError("session not found") from None

        replay = await self._replay_message(session_id, payload)
        if replay is not None:
            return replay

        if not automation and self._review_user is not None:
            await self._review_user(session_id)
        if session.archived:
            raise SessionRunConflictError(_session_source_error_detail(session))
        if not session.takeover:
            raise SessionRunConflictError("session is read-only until takeover is enabled")
        if not automation and hasattr(self._store, "cancel_auto_resume"):
            await self._store.cancel_auto_resume(session_id)
        if not await self._manager.is_online(session.connectorId):
            raise SessionRunConflictError("connector is offline")
        async with self._admitted(session.connectorId, _session_runtime_id(session), user_id=user_id):
            claimed = "unmanaged"
            if not automation and hasattr(self._store, "claim_manual_resume_queue"):
                try:
                    claimed = await self._store.claim_manual_resume_queue(session_id, payload)
                except ValueError as error:
                    raise SessionRunConflictError(str(error)) from error
                if claimed == "sent":
                    return RpcResponsePayload(ok=True, result={"queueConsumed":True})
            source = "queue" if claimed == "claimed" else lifecycle_source
            try:
                result = await self._send_message_admitted(session, payload, user_id=user_id,
                                                           lifecycle_source=source, resume_account=resume_account)
            except Exception:
                if claimed == "claimed": await self._store.finish_manual_resume_queue(session_id,payload.clientMessageId,"unknown")
                raise
            if claimed == "claimed": await self._store.finish_manual_resume_queue(session_id,payload.clientMessageId,"sent")
            return result

    async def _send_message_admitted(
        self,
        session: SessionView,
        payload: MessageCreateRequest,
        *,
        user_id: str,
        lifecycle_source: str = "user",
        resume_account: str | None = None,
    ) -> RpcResponsePayload:
        session_id = session.id
        if payload.skills and not payload.clientMessageId:
            payload.clientMessageId = str(uuid4())
        # Re-read inside admission; the caller's dashboard/session may be stale.
        session = await self._store.get_session(session_id, user_id=user_id)
        quota = session.quotaLimit
        if quota and quota.get("state") == "limited":
            raise SessionRunConflictError({"code": "session_usage_limited", "message": "仍在用量限额中，请等待恢复或重新检查。", "resetsAt": quota.get("resetsAt")})
        if quota and quota.get("state") == "ready" and (not quota.get("externalSessionId") or session.externalSessionId != quota["externalSessionId"]):
            raise SessionRunConflictError({"code": "session_resume_identity_missing", "message": "原 Runtime 会话标识不可用，不能创建新会话替代。"})
        if resume_account and (
            session.runtime != "codex" or lifecycle_source != "autoResume"
            or not session.externalSessionId or not quota or quota.get("state") != "ready"
        ):
            raise SessionRunConflictError("invalid resume binding")
        if payload.clientMessageId and session.externalSessionId is None:
            checkpoint = await self._initial_message_checkpoint(session_id, payload)
            if checkpoint is not None:
                original, initial_attachments = checkpoint
                if (original.connectorId != session.connectorId
                        or original.runtime != session.runtime
                        or original.runtimeId != _session_runtime_id(session)
                        or original.projectId != session.projectId
                        or original.clientMessageId != payload.clientMessageId):
                    raise SessionRunConflictError({"code": "initial_checkpoint_binding_invalid"})
                await self._validate_project_binding(
                    original.projectId, connector_id=session.connectorId,
                    cwd=original.cwd, user_id=user_id, task_group_session_id=session_id,
                )
                await self._require_runtime_instance(
                    session.connectorId, session.runtime, _session_runtime_id(session),
                    user_id=user_id, require_running=True,
                )
                if not await self._manager.is_online(session.connectorId):
                    raise SessionRunConflictError("connector is offline")
                if initial_attachments:
                    await self._require_runtime_capability(
                        session.connectorId, session.runtime, _session_runtime_id(session),
                        RUNTIME_ATTACHMENT, user_id=user_id,
                        attachment_media_types=[a.get("mediaType", "application/octet-stream") for a in initial_attachments],
                    )
                if original.goalIntent is not None or original.planningIntent is not None:
                    await self._require_runtime_capability(
                        session.connectorId, session.runtime, _session_runtime_id(session),
                        "session.goal" if original.goalIntent is not None else SESSION_PLANNING,
                        user_id=user_id, live=True,
                    )
                receipt = await self._claim_message_receipt(session_id, payload)
                response = await self._dispatch_initial_message(
                    session, original, user_id=user_id, runtime_id=_session_runtime_id(session),
                    receipt=receipt, initial_content=payload.content,
                    initial_attachments=initial_attachments,
                )
                return RpcResponsePayload(ok=True, result=response["connectorResult"])
        await self._ensure_session_runtime_running(session, user_id=user_id)
        from agent_server.core.planning.commands import parse_plan_command
        intent = parse_plan_command(payload.content)
        if not intent or lifecycle_source == "autoResume":
            runtime_status = await self._read_runtime_status(session, resume_probe=lifecycle_source == "autoResume")
            if runtime_status not in {"idle", "error"}:
                raise SessionRunConflictError(f"session is {runtime_status}")
        if intent:
            from agent_server.core.models import RpcError
            from agent_server.core.planning.models import PlanningRequest
            from agent_server.services.planning.service import PlanningService
            await self._require_session_capability(session, SESSION_PLANNING, user_id=user_id)
            if payload.attachments:
                await self._require_session_capability(session, RUNTIME_ATTACHMENT, user_id=user_id)
            try:
                request = PlanningRequest(**intent, operationId=payload.clientMessageId or str(uuid4()), skills=payload.skills,
                    attachments=[attachment.model_dump() for attachment in payload.attachments])
                auto_reset = await self._codex_account_binding(
                    user_id, session.connectorId, _session_runtime_id(session), resuming=True
                ) if resume_account else False
                result = await PlanningService(self._store, self._manager).execute(
                    session, request, user_id=user_id,
                    resume_account=resume_account, auto_reset_binding=auto_reset,
                )
            except ValueError as exc:
                raise SessionRunInvalidConfigError(str(exc)) from exc
            if result.ok and payload.skills:
                await self._store.record_skill_usage(session, payload.clientMessageId, payload.skills, user_id)
            return RpcResponsePayload(ok=result.ok, result={"planning": result.model_dump(mode="json")},
                error=None if result.ok else RpcError(code=result.code or "planning_rejected", message=result.message or "规划操作未完成。"))
        await self._require_session_capability(
            session,
            SESSION_SEND_MESSAGE,
            user_id=user_id,
        )
        params: dict[str, Any] = {
            "sessionId": session_id,
            "runtime": session.runtime,
            "runtimeId": _session_runtime_id(session),
            "content": payload.content,
        }
        if resume_account:
            params["resumeAccountKey"] = resume_account
        if session.runtime == "codex":
            params["autoResetAccountBinding"] = await self._codex_account_binding(
                user_id, session.connectorId, params["runtimeId"], resuming=bool(resume_account)
            )
        if payload.skills:
            params["skills"] = payload.skills
        if session.cwd:
            params["cwd"] = session.cwd
        if session.externalSessionId:
            params["externalSessionId"] = session.externalSessionId
        if payload.clientMessageId:
            params["clientMessageId"] = payload.clientMessageId
        if payload.attachments:
            attachment_payloads = await self._attachment_payloads(
                session_id=session_id,
                user_id=user_id,
                file_ids=[a.fileId for a in payload.attachments],
            )
            await self._require_session_capability(
                session,
                RUNTIME_ATTACHMENT,
                user_id=user_id,
                attachment_media_types=[item["mediaType"] for item in attachment_payloads],
            )
            params["attachments"] = attachment_payloads
            params["timelineAttachments"] = [_timeline_attachment_payload(item) for item in attachment_payloads]

        receipt = await self._claim_message_receipt(session_id, payload)
        if receipt and receipt["status"] == "duplicate":
            return RpcResponsePayload(ok=True, result=receipt["result"])

        # R1: the new work is durably accepted in PG before dispatch or ACK.
        try:
            binding = await self._accept_execution_work(
                session_id, source=lifecycle_source,
                receipt=receipt, client_message_id=payload.clientMessageId,
            )
            if binding:
                # Older Connectors ignore unknown params; they never report bound facts.
                params["executionBinding"] = binding
                if receipt:
                    await self._bind_client_message(
                        session_id, payload.clientMessageId,
                        receipt["attemptId"], binding,
                    )
            try:
                await self._store.start_active_run(
                    session_id=session_id,
                    runtime=session.runtime,
                    runtime_id=_session_runtime_id(session),
                    external_session_id=session.externalSessionId,
                    params=params,
                )
            except KeyError:
                raise SessionRunNotFoundError("session not found") from None
        except Exception as exc:
            if receipt:
                await self._finish_client_message(
                    session_id, payload.clientMessageId, receipt["attemptId"],
                    "failed", error_code="pre_dispatch_failed", error_message=str(exc), not_dispatched=True,
                )
            raise

        late_callback = self._receipt_late_callback(session, payload, receipt, binding)

        try:
            result = await self._manager.request(
                session.connectorId,
                "session.send_message",
                params,
                late_callback=late_callback,
            )
        except ConnectorDispatchNotStartedError as exc:
            await self._store.clear_active_run(session_id)
            await self._control_execution_work(session_id, binding, "failed")
            if receipt:
                await self._finish_client_message(
                    session_id, payload.clientMessageId, receipt["attemptId"],
                    "failed", error_code="not_dispatched", error_message=str(exc), not_dispatched=True,
                )
            raise SessionRunConflictError(str(exc)) from exc
        except (ConnectorDispatchUnknownError, ConnectorOfflineError) as exc:
            # Offline after the send boundary is unknown, not a definite failure.
            if receipt:
                await self._finish_client_message(
                    session_id, payload.clientMessageId, receipt["attemptId"],
                    "unknown", error_code="dispatch_unknown", error_message=str(exc),
                )
            raise SessionRunConflictError({
                "code": "dispatch_unknown",
                "message": "dispatch result is unknown; automatic retry is disabled",
            }) from exc
        except ConnectorRpcError as exc:
            await self._store.clear_active_run(session_id)
            if receipt:
                await self._finish_client_message(
                    session_id, payload.clientMessageId, receipt["attemptId"],
                    "unknown", error_code=exc.code, error_message=exc.message,
                )
            raise SessionRunUpstreamError(exc.message or exc.code) from exc
        except asyncio.CancelledError:
            if receipt:
                await asyncio.shield(self._finish_client_message(
                    session_id, payload.clientMessageId, receipt["attemptId"],
                    "unknown", error_code="request_cancelled",
                    error_message="request cancelled; dispatch outcome requires reconciliation",
                ))
            raise
        except Exception as exc:
            # The transport phase was not classified; conservatively keep the
            # attempt unknown rather than inviting a duplicate native turn.
            if receipt:
                await self._finish_client_message(
                    session_id, payload.clientMessageId, receipt["attemptId"],
                    "unknown", error_code="dispatch_unknown", error_message=str(exc),
                )
            raise
        dispatch_state = self._dispatch_result_state(result)
        if dispatch_state != "dispatched":
            unknown_outcome = dispatch_state == "unknown"
            if unknown_outcome:
                if receipt:
                    await self._finish_client_message(
                        session_id, payload.clientMessageId, receipt["attemptId"],
                        "unknown", error_code=str(result.get("code") or "outcome_unknown"),
                        error_message=str(result.get("message") or "runtime outcome unknown"),
                    )
                raise SessionRunConflictError({
                    "code": "dispatch_unknown",
                    "message": "runtime accepted outcome is unknown; automatic retry is disabled",
                })
            await self._store.clear_active_run(session_id)
            await self._control_execution_work(session_id, binding, "failed")
            if receipt:
                await self._finish_client_message(
                    session_id, payload.clientMessageId, receipt["attemptId"],
                    "failed", error_code=str(result.get("code") or "runtime_operation_failed"),
                    error_message=str(result.get("message") or "runtime operation failed"),
                )
            await self._persist_operation_source_state(session, result)
            code = result.get("code")
            message = result.get("message")
            raise SessionRunConflictError(
                {
                    "code": code if isinstance(code, str) else "runtime_operation_failed",
                    "message": (
                        message
                        if isinstance(message, str)
                        else "runtime operation failed"
                    ),
                }
            )
        if receipt:
            await self._finish_client_message(
                session_id, payload.clientMessageId, receipt["attemptId"],
                "dispatched", result=result,
            )
        if quota:
            await self.finish_quota(session_id, resumed=True, expected=quota)
        if payload.skills:
            await self._store.record_skill_usage(session, payload.clientMessageId, payload.skills, user_id)
        await self._usage.record(
            message_sent_event(
                session,
                user_id=user_id,
                client_message_id=payload.clientMessageId,
            )
        )
        return RpcResponsePayload(ok=True, result=result)

    async def _grant_created_workdir(self, session, cwd, *, user_id: str) -> None:
        """A-12: the user explicitly created this session in ``cwd``.

        Broad roots (filesystem/drive root, top-level dirs, a home directory)
        are never granted implicitly; the user must confirm them separately.
        """
        grant = getattr(self._store, "grant_file_root", None)
        if grant is None or not cwd:
            return
        from agent_server.core.file_access import FileAccessDenied, is_broad_root, normalise_root

        connector = await self._store.get_connector(session.connectorId)
        windows = getattr(connector, "deviceOs", None) == "windows"
        try:
            root = normalise_root(cwd, windows=windows)
        except FileAccessDenied:
            return
        if not is_broad_root(root, windows=windows):
            await grant(session.id, user_id=user_id, root=root, kind="workdir")

    async def _accept_execution_work(
        self, session_id: str, *, source: str,
        receipt: dict[str, Any] | None = None, client_message_id: str | None = None,
    ) -> dict[str, Any] | None:
        """Accept new effective work: new workId+attemptId, completion invalidated."""
        # Reserve the non-retryable phase before any lifecycle/active-run
        # side effect. An expired/superseded claimant cannot mutate the winner.
        if receipt and not await self._start_client_dispatch(
            session_id, client_message_id, receipt["attemptId"]
        ):
            raise SessionRunConflictError({
                "code": "client_message_dispatch_fenced",
                "message": "this claim expired or was superseded before dispatch",
            })
        transition = getattr(self._store, "transition_execution_lifecycle", None)
        if transition is None:
            return None
        def admit(cur):
            # Automatic recovery continues the same unfinished work with a new
            # attempt; every other effective request is new work.
            if source == "autoResume" and cur is not None and not lc.execution_finished_normally(cur):
                return lc.continue_work(cur, work_id=cur["work"]["workId"], attempt_id=lc.new_id())
            return lc.accept_work(cur, source=source, accepted_at=time.time(), attempt_id=lc.new_id())

        reg = await transition(session_id, admit, repair_invalid=True)
        return {"version": 1, "workId": reg["work"]["workId"], "attemptId": reg["work"]["attemptId"]}

    async def _control_execution_work(self, session_id: str, binding, kind: str) -> None:
        transition = getattr(self._store, "transition_execution_lifecycle", None)
        if transition is None or not binding:
            return
        try:
            await transition(session_id, lambda cur: lc.record_control(
                cur, kind=kind, work_id=binding.get("workId"),
                attempt_id=binding.get("attemptId"),
            ))
        except (lc.LifecycleRejected, KeyError):
            pass  # superseded by newer work; nothing to mark

    async def _persist_operation_source_state(
        self,
        session: SessionView,
        result: dict[str, Any],
    ) -> None:
        source_state = result.get("sourceState")
        if not isinstance(source_state, dict):
            return
        availability = source_state.get("availability")
        observation_origin = source_state.get("observationOrigin")
        if availability not in SESSION_SOURCE_ERROR_CODES:
            return
        if observation_origin not in {"event", "inventory", "operation"}:
            return
        if source_state.get("sessionId") not in {None, session.id}:
            return
        if source_state.get("runtime") not in {None, session.runtime}:
            return
        reason = source_state.get("reason")
        observed_at = source_state.get("observedAt")
        await self._store.update_session_source_state(
            session.id,
            availability=availability,
            reason=reason if isinstance(reason, str) else None,
            observed_at=observed_at if isinstance(observed_at, str) else None,
            observation_origin=observation_origin,
        )

    async def _read_runtime_status(self, session: SessionView, *, resume_probe: bool = False) -> SessionStatus:
        params: dict[str, Any] = {
            "sessionId": session.id,
            "runtime": session.runtime,
            "runtimeId": _session_runtime_id(session),
        }
        if session.externalSessionId:
            params["externalSessionId"] = session.externalSessionId
        if resume_probe:
            params["resumeProbe"] = True
        try:
            result = await self._manager.request(
                session.connectorId,
                "session.state",
                params,
                timeout=10,
            )
        except ConnectorOfflineError as exc:
            raise SessionRunConflictError(str(exc)) from exc
        except ConnectorRpcError as exc:
            raise SessionRunUpstreamError(exc.message or exc.code) from exc
        state = result.get("state") if isinstance(result, dict) else None
        if resume_probe and (
            not isinstance(state, dict)
            or not session.externalSessionId
            or state.get("externalSessionId") != session.externalSessionId
        ):
            raise SessionRunUpstreamError("Unconfirmed native session for automatic continuation")
        if not isinstance(state, dict):
            return "idle"
        try:
            resolve_session_runtime_binding(
                state,
                session_id=session.id,
                runtime_type=session.runtime,
                runtime_id=_session_runtime_id(session),
            )
        except SessionRuntimeBindingError as exc:
            raise SessionRunUpstreamError(str(exc)) from exc
        status = state.get("status")
        if status in {
            "idle",
            "waiting",
            "pending",
            "running",
            "stopping",
            "waiting_approval",
            "error",
            "blocked",
        }:
            return status
        if resume_probe:
            raise SessionRunUpstreamError("Unconfirmed native status for automatic continuation")
        return "idle"

    async def update_session_selections(
        self,
        session_id: str,
        payload: SessionSelectionPatchRequest,
        *,
        user_id: str,
    ) -> tuple[SessionRuntimeState, dict[str, Any] | None]:
        try:
            session = await self._store.get_session(session_id, user_id=user_id)
        except KeyError:
            raise SessionRunNotFoundError("session not found") from None
        if not session.takeover:
            raise SessionRunConflictError("session is read-only until takeover is enabled")
        if not await self._manager.is_online(session.connectorId):
            raise SessionRunConflictError("connector is offline")
        for selection_type, capability_id in (
            ("model", CATALOG_MODEL),
            ("permission", CATALOG_PERMISSION),
        ):
            if selection_type in payload.selections:
                await self._require_session_capability(
                    session,
                    capability_id,
                    user_id=user_id,
                )
        await self._ensure_session_runtime_running(session, user_id=user_id)
        params: dict[str, Any] = {
            "sessionId": session_id,
            "runtime": session.runtime,
            "runtimeId": _session_runtime_id(session),
            "selections": payload.selections,
        }
        if session.externalSessionId:
            params["externalSessionId"] = session.externalSessionId
        try:
            result = await self._manager.request(
                session.connectorId,
                "session.selections.update",
                params,
                timeout=30,
            )
        except ConnectorOfflineError as exc:
            raise SessionRunConflictError(str(exc)) from exc
        except ConnectorRpcError as exc:
            raise SessionRunUpstreamError(exc.message or exc.code) from exc
        if isinstance(result, dict) and result.get("ok") is False:
            code = result.get("code")
            message = result.get("message")
            raise SessionRunUpstreamError(
                str(message or code or "runtime rejected selection update")
            )
        try:
            state = _runtime_state_from_selection_result(
                session,
                payload.selections,
                result,
            )
        except SessionRuntimeBindingError as exc:
            raise SessionRunUpstreamError(str(exc)) from exc
        return state, result if isinstance(result, dict) else None

    async def steer_session(self, session_id, payload, *, user_id):
        if not hasattr(self._store, "claim_manual_resume_queue"):
            return await self._steer_session(session_id, payload, user_id=user_id)
        try:
            session = await self._store.get_session(session_id, user_id=user_id)
        except KeyError:
            raise SessionRunNotFoundError("session not found") from None
        replay = await self._replay_message(session_id, payload)
        if replay is not None:
            return replay
        if session.archived or not session.takeover:
            raise SessionRunConflictError("session is not writable")
        await self._store.cancel_auto_resume(session_id)
        message = MessageCreateRequest(content=payload.content, skills=payload.skills, attachments=payload.attachments, clientMessageId=payload.clientMessageId)
        try:
            claimed = await self._store.claim_manual_resume_queue(session_id, message)
        except ValueError as error:
            raise SessionRunConflictError(str(error)) from error
        if claimed == "sent":
            return RpcResponsePayload(ok=True, result={"queueConsumed": True})
        try:
            result = await self._steer_session(session_id, payload, user_id=user_id)
        except Exception:
            if claimed == "claimed": await self._store.finish_manual_resume_queue(session_id,payload.clientMessageId,"unknown")
            raise
        if claimed == "claimed": await self._store.finish_manual_resume_queue(session_id,payload.clientMessageId,"sent" if result.ok else "unknown")
        return result

    async def _steer_session(
        self,
        session_id: str,
        payload: SessionSteerRequest,
        *,
        user_id: str,
    ) -> RpcResponsePayload:
        try:
            session = await self._store.get_session(session_id, user_id=user_id)
        except KeyError:
            raise SessionRunNotFoundError("session not found") from None
        replay = await self._replay_message(session_id, payload)
        if replay is not None:
            return replay
        if self._review_user is not None:
            await self._review_user(session_id)
        if session.archived:
            raise SessionRunConflictError(_session_source_error_detail(session))
        if not session.takeover:
            raise SessionRunConflictError(
                "session is read-only until takeover is enabled"
            )
        quota = session.quotaLimit
        if quota and quota.get("state") == "limited":
            raise SessionRunConflictError(
                {
                    "code": "session_usage_limited",
                    "message": "仍在用量限额中，请等待恢复或重新检查。",
                    "resetsAt": quota.get("resetsAt"),
                }
            )
        if (
            quota
            and quota.get("state") == "ready"
            and (
                not quota.get("externalSessionId")
                or session.externalSessionId != quota["externalSessionId"]
            )
        ):
            raise SessionRunConflictError(
                {
                    "code": "session_resume_identity_missing",
                    "message": "原 Runtime 会话标识不可用，不能创建新会话替代。",
                }
            )
        if not await self._manager.is_online(session.connectorId):
            raise SessionRunConflictError("connector is offline")
        await self._ensure_session_runtime_running(session, user_id=user_id)
        runtime_status = await self._read_runtime_status(session)
        if runtime_status != "running":
            raise SessionRunConflictError("session is not running")
        await self._require_session_capability(
            session,
            SESSION_STEER,
            user_id=user_id,
        )

        params: dict[str, Any] = {
            "sessionId": session_id,
            "runtime": session.runtime,
            "runtimeId": _session_runtime_id(session),
            "content": payload.content,
        }
        if payload.skills:
            payload.clientMessageId = payload.clientMessageId or str(uuid4())
            params["skills"] = payload.skills
        external_session_id = session.externalSessionId
        if external_session_id:
            params["externalSessionId"] = external_session_id
        if session.cwd:
            params["cwd"] = session.cwd
        if payload.clientMessageId:
            params["clientMessageId"] = payload.clientMessageId
        if payload.attachments:
            attachment_payloads = await self._attachment_payloads(
                session_id=session_id,
                user_id=user_id,
                file_ids=[attachment.fileId for attachment in payload.attachments],
            )
            await self._require_session_capability(
                session,
                RUNTIME_ATTACHMENT,
                user_id=user_id,
                attachment_media_types=[item["mediaType"] for item in attachment_payloads],
            )
            params["attachments"] = attachment_payloads
            params["timelineAttachments"] = [
                _timeline_attachment_payload(item) for item in attachment_payloads
            ]

        message = MessageCreateRequest(
            content=payload.content, skills=payload.skills,
            attachments=payload.attachments, clientMessageId=payload.clientMessageId,
        )
        receipt = await self._claim_message_receipt(session_id, message)
        if receipt:
            if receipt["status"] == "duplicate":
                return RpcResponsePayload(ok=True, result=receipt["result"])
            if not await self._start_client_dispatch(session_id, payload.clientMessageId, receipt["attemptId"]):
                raise SessionRunConflictError({"code": "client_message_dispatch_fenced"})
        # Steering amends an existing native turn. Its completion is NOT proof
        # that this particular amendment arrived, so do not bind this receipt
        # to the original turn or create/replace lifecycle work.
        try:
            result = await self._manager.request(
                session.connectorId,
                "session.steer",
                params,
                **({"late_callback": self._receipt_late_callback(
                    session, message, receipt, None,
                )} if receipt else {}),
            )
        except ConnectorDispatchNotStartedError as exc:
            if receipt:
                await self._finish_client_message(
                    session_id, payload.clientMessageId, receipt["attemptId"], "failed",
                    error_code="not_dispatched", error_message=str(exc), not_dispatched=True,
                )
            raise SessionRunConflictError(str(exc)) from exc
        except ConnectorOfflineError as exc:
            if receipt:
                await self._finish_client_message(
                    session_id, payload.clientMessageId, receipt["attemptId"], "unknown",
                    error_code="dispatch_unknown", error_message=str(exc),
                )
            raise SessionRunConflictError(str(exc)) from exc
        except ConnectorRpcError as exc:
            if receipt:
                await self._finish_client_message(
                    session_id, payload.clientMessageId, receipt["attemptId"], "unknown",
                    error_code=exc.code, error_message=exc.message,
                )
            raise SessionRunUpstreamError(exc.message or exc.code) from exc
        except BaseException as exc:
            if receipt:
                await asyncio.shield(self._finish_client_message(
                    session_id, payload.clientMessageId, receipt["attemptId"], "unknown",
                    error_code="dispatch_unknown", error_message=str(exc),
                ))
            raise
        state = self._dispatch_result_state(result)
        if receipt:
            await self._finish_client_message(
                session_id, payload.clientMessageId, receipt["attemptId"], state, result=result,
            )
        if state == "unknown":
            raise SessionRunConflictError({"code": "dispatch_unknown", "message": "steering outcome is unknown"})
        if state == "failed":
            raise SessionRunConflictError({
                "code": str(result.get("code") or "runtime_operation_failed"),
                "message": str(result.get("message") or "runtime rejected steering"),
            })
        if not (isinstance(result, dict) and result.get("ok") is False):
            if payload.skills:
                await self._store.record_skill_usage(session, payload.clientMessageId, payload.skills, user_id)
            await self._usage.record(
                message_sent_event(
                    session,
                    user_id=user_id,
                    client_message_id=payload.clientMessageId,
                )
            )
        return RpcResponsePayload(ok=True, result=result)

    async def _require_runtime_capability(
        self,
        connector_id: str,
        runtime: str,
        runtime_id: str,
        capability_id: str,
        *,
        user_id: str,
        attachment_media_types: list[str] | None = None,
        live: bool = False,
    ) -> None:
        try:
            if live:
                capability_set = await read_runtime_capability_facts(
                    self._manager, connector_id, runtime=runtime, runtime_id=runtime_id,
                )
            else:
                capability_set = ProtocolCapabilitySet.model_validate(
                    await self._store.get_protocol_capabilities(
                        connector_id, user_id=user_id,
                    )
                )
        except ConnectorOfflineError as exc:
            raise SessionRunConflictError(str(exc)) from exc
        except TimeoutError as exc:
            raise SessionRunTimeoutError({
                "code": "runtime_capabilities_timeout",
                "message": "connector runtime capabilities request timed out",
            }) from exc
        except ConnectorRpcError as exc:
            raise SessionRunUpstreamError(exc.message or exc.code) from exc
        except (TypeError, ValueError) as exc:
            raise SessionRunUpstreamError(str(exc)) from exc
        capability = next(
            (
                item
                for item in capability_set.capabilities
                if item.runtime == runtime
                and item.scope == "runtime"
                and item.capabilityId == capability_id
                and _capability_runtime_id(item) == runtime_id
            ),
            None,
        )
        if capability is None:
            capability = next(
                (
                    item
                    for item in capability_set.capabilities
                    if item.runtime == runtime
                    and item.scope == "runtime"
                    and item.capabilityId == capability_id
                    and _capability_runtime_id(item) is None
                ),
                None,
            )
        if capability is None or not (
            capability.supported and capability.available and capability.allowed
        ):
            raise SessionRunConflictError(
                f"runtime capability is unavailable: {capability_id}"
            )

        if attachment_media_types:
            _validate_attachment_mime_types(_capability_metadata(capability), attachment_media_types)

    async def _require_session_capability(
        self,
        session: SessionView,
        capability_id: str,
        *,
        user_id: str,
        attachment_media_types: list[str] | None = None,
    ) -> None:
        try:
            capability_set = await read_session_capability_facts(
                self._manager, session, runtime_id=_session_runtime_id(session),
            )
        except ConnectorOfflineError as exc:
            raise SessionRunConflictError(str(exc)) from exc
        except TimeoutError as exc:
            raise SessionRunTimeoutError({
                "code": "runtime_capabilities_timeout",
                "message": "connector session capabilities request timed out",
            }) from exc
        except ConnectorRpcError as exc:
            raise SessionRunUpstreamError(exc.message or exc.code) from exc
        except ValueError as exc:
            raise SessionRunUpstreamError(str(exc)) from exc
        online_session = session.model_copy(update={"connectorStatus": "online"})
        effective = derive_session_effective_capabilities(
            session=online_session,
            runtime_capabilities=capability_set,
        )
        capability = next(
            (
                item
                for item in effective.capabilities
                if item.capabilityId == capability_id
            ),
            None,
        )
        if capability is None or not (
            capability.supported and capability.available and capability.allowed
        ):
            raise SessionRunConflictError(
                f"session capability is unavailable: {capability_id}"
            )

        if attachment_media_types:
            _validate_attachment_mime_types(_capability_metadata(capability), attachment_media_types)

    async def _require_runtime_instance(
        self,
        connector_id: str,
        runtime: str,
        runtime_id: str,
        *,
        user_id: str,
        require_running: bool,
    ) -> None:
        try:
            await self._device_runtimes.ensure_session_routable(
                connector_id,
                runtime_type=runtime,
                runtime_id=runtime_id,
                user_id=user_id,
                ensure_running=require_running,
            )
        except DeviceRuntimeError as exc:
            self._raise_device_runtime_error(exc)

    async def _ensure_session_runtime_running(
        self,
        session: SessionView,
        *,
        user_id: str,
    ) -> None:
        await self._require_runtime_instance(
            session.connectorId,
            session.runtime,
            _session_runtime_id(session),
            user_id=user_id,
            require_running=True,
        )

    @staticmethod
    def _raise_device_runtime_error(exc: DeviceRuntimeError) -> None:
        if exc.status_code == 404:
            raise SessionRunNotFoundError(exc.message) from exc
        if exc.status_code == 422:
            raise SessionRunInvalidConfigError(exc.detail) from exc
        if exc.status_code == 502:
            raise SessionRunUpstreamError(exc.detail) from exc
        raise SessionRunConflictError(exc.detail) from exc

    async def _attachment_payloads(
        self,
        *,
        session_id: str,
        user_id: str,
        file_ids: list[str],
    ) -> list[PersistedInlineAttachment]:
        payloads: list[dict[str, Any]] = []
        for file_id in file_ids:
            try:
                metadata = await self._store.read_uploaded_file(
                    session_id=session_id,
                    file_id=file_id,
                    user_id=user_id,
                )
            except KeyError:
                raise SessionRunNotFoundError(f"attachment not found: {file_id}") from None
            except ValueError as exc:
                raise SessionRunInvalidConfigError(str(exc)) from exc
            payloads.append(
                {
                    "fileId": metadata.get("fileId") or file_id,
                    "name": metadata.get("name") or file_id,
                    "mediaType": metadata.get("mediaType") or "",
                    "size": metadata.get("size"),
                    "sha256": metadata.get("sha256"),
                    "downloadUrl": api_v2_path(f"/connector/sessions/{session_id}/attachments/{file_id}/content"),
                    "platformOpenUrl": api_v2_path(f"/sessions/{session_id}/attachments/{file_id}/open"),
                }
            )
        return payloads

    async def _persist_inline_attachments(
        self,
        *,
        session_id: str,
        user_id: str,
        attachments: list[InlineAttachmentRef],
    ) -> list[dict[str, Any]]:
        """Persist create-and-start inline attachments into session file storage.

        Side effects:
        - decodes request base64
        - writes each attachment into the server session-scoped file store
        """

        persisted: list[PersistedInlineAttachment] = []
        for attachment in attachments:
            data = _decode_inline_attachment(attachment)
            saved = await self._store.save_user_uploaded_file(
                session_id=session_id,
                user_id=user_id,
                name=attachment.name,
                data=data,
                media_type=attachment.mediaType,
            )
            persisted.append(
                PersistedInlineAttachment(
                    file_id=str(saved["fileId"]),
                    name=str(saved["name"]),
                    media_type=str(saved.get("mediaType") or ""),
                    size=int(saved["size"]),
                    sha256=str(saved["sha256"]),
                )
            )
        return persisted

    async def interrupt_session(
        self,
        session_id: str,
        *,
        user_id: str,
    ) -> RpcResponsePayload:
        return await self._interrupt_session(session_id, user_id=user_id, require_takeover=True)

    async def interrupt_session_internal(
        self,
        session_id: str,
        *,
        user_id: str,
    ) -> RpcResponsePayload:
        return await self._interrupt_session(session_id, user_id=user_id, require_takeover=False)

    async def _interrupt_session(
        self,
        session_id: str,
        *,
        user_id: str,
        require_takeover: bool,
    ) -> RpcResponsePayload:
        try:
            session = await self._store.get_session(session_id, user_id=user_id)
        except KeyError:
            raise SessionRunNotFoundError("session not found") from None
        if require_takeover and not session.takeover:
            raise SessionRunConflictError("session is read-only until takeover is enabled")
        if require_takeover and hasattr(self._store, "cancel_auto_resume"):
            await self._store.cancel_auto_resume(session_id, stopped=True)
        if session.quotaLimit and (
            session.quotaLimit.get("state") == "limited"
            or (session.quotaLimit.get("state") == "ready" and session.status in {"idle", "error", "limited"})
        ):
            await self.finish_quota(session_id, stopped=True, expected=session.quotaLimit)
            await self._store.clear_active_run(session_id)
            return RpcResponsePayload(ok=True, result={"stopped": True})
        if require_takeover:
            await self._require_session_capability(
                session,
                SESSION_INTERRUPT,
                user_id=user_id,
            )
        await self._ensure_session_runtime_running(session, user_id=user_id)
        params: dict[str, Any] = {
            "sessionId": session_id,
            "runtime": session.runtime,
            "runtimeId": _session_runtime_id(session),
        }
        # A user stop is a server-accepted control on the current work: a late
        # native "completed" for it can no longer yield automatic completion.
        await self._control_execution_work(session_id, {"workId": None}, "interrupted")
        try:
            result = await self._manager.request(
                session.connectorId,
                "session.interrupt",
                params,
            )
        except ConnectorOfflineError as exc:
            raise SessionRunConflictError(str(exc)) from exc
        except ConnectorRpcError as exc:
            raise SessionRunUpstreamError(exc.message or exc.code) from exc
        await self._store.clear_active_run(session_id)
        return RpcResponsePayload(ok=True, result=result)


def _unconfirmed_creation_detail(session_id: str, code: str, message: str) -> dict[str, Any]:
    return {
        "code": code,
        "message": message,
        "sessionId": session_id,
        "platformSessionCreated": True,
        "resultUnknown": True,
        "retryable": False,
    }


def _session_source_error_detail(session: SessionView) -> dict[str, str]:
    availability = session.sourceAvailability
    code = SESSION_SOURCE_ERROR_CODES.get(availability, "session_archived")
    if session.userArchived and session.archiveSource == "user":
        message = "session is archived in Agents Anywhere"
    else:
        message = f"session is {availability} in the local runtime"
    return {"code": code, "message": message}


def _selections_from_mapping(value: dict[str, str | None]) -> dict[str, str]:
    return {key: item for key, item in value.items() if isinstance(item, str) and item}


def _request_runtime_id(
    payload: SessionCreateRequest | SessionCreateAndStartRequest,
) -> str:
    return payload.runtimeId or payload.runtime


def _session_runtime_id(session: SessionView) -> str:
    return session.runtimeId or session.runtime


def _capability_runtime_id(capability: Any) -> str | None:
    value = getattr(capability, "runtimeId", None)
    return value if isinstance(value, str) and value else None


def _runtime_state_from_selection_result(
    session: SessionView,
    selections: dict[str, str | None],
    result: object,
) -> SessionRuntimeState:
    now = utc_now()
    raw_state = result.get("state") if isinstance(result, dict) else None
    reported = result.get("selections") if isinstance(result, dict) else None
    reported = dict(reported) if isinstance(reported, dict) else {}
    effect = result.get("selectionEffect") if isinstance(result, dict) else None
    if isinstance(result, dict) and isinstance(result.get("applied"), bool):
        effect = "applied" if result["applied"] else "next_turn"
    effect_metadata = {"selection_effect": effect} if effect in {"applied", "next_turn"} else {}

    if isinstance(raw_state, dict):
        session_id, runtime, runtime_id = resolve_session_runtime_binding(
            raw_state,
            session_id=session.id,
            runtime_type=session.runtime,
            runtime_id=_session_runtime_id(session),
        )
        return SessionRuntimeState.model_validate(
            {
                "sessionId": session_id,
                "runtime": runtime,
                "runtimeId": runtime_id,
                "externalSessionId": raw_state.get("externalSessionId")
                or session.externalSessionId,
                "status": raw_state.get("status") or "idle",
                "selections": raw_state.get("selections")
                if isinstance(raw_state.get("selections"), dict)
                else reported,
                "statusReason": raw_state.get("statusReason"),
                "error": raw_state.get("error")
                if isinstance(raw_state.get("error"), dict)
                else None,
                "metadata": {**(raw_state.get("metadata") if isinstance(raw_state.get("metadata"), dict) else {}), **effect_metadata},
                "updatedSeq": session.updatedSeq,
                "createdAt": now,
                "updatedAt": now,
            }
        )
    return SessionRuntimeState(
        sessionId=session.id,
        runtime=session.runtime,
        runtimeId=_session_runtime_id(session),
        externalSessionId=session.externalSessionId,
        status="idle",
        selections=reported,
        metadata=effect_metadata,
        updatedSeq=session.updatedSeq,
        createdAt=now,
        updatedAt=now,
    )


def _timeline_attachment_payload(value: dict[str, Any]) -> dict[str, Any]:
    return {
        "fileId": value.get("fileId"),
        "name": value.get("name"),
        "mediaType": value.get("mediaType"),
        "size": value.get("size"),
        "sha256": value.get("sha256"),
    }


def _connector_attachment_reference_payload(attachment: PersistedInlineAttachment) -> dict[str, Any]:
    return {
        "fileId": attachment.file_id,
        "name": attachment.name,
        "mediaType": attachment.media_type,
        "size": attachment.size,
        "sha256": attachment.sha256,
    }


def _timeline_payload_from_persisted_inline_attachment(
    attachment: PersistedInlineAttachment,
) -> dict[str, Any]:
    return {
        "fileId": attachment.file_id,
        "name": attachment.name,
        "mediaType": attachment.media_type,
        "size": attachment.size,
        "sha256": attachment.sha256,
    }


def _decode_inline_attachment(attachment: InlineAttachmentRef) -> bytes:
    try:
        data = base64.b64decode(attachment.contentBase64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise SessionRunInvalidConfigError(
            f"attachment {attachment.fileId} contentBase64 is invalid"
        ) from exc
    if attachment.size is not None and attachment.size != len(data):
        raise SessionRunInvalidConfigError(
            f"attachment {attachment.fileId} size does not match content"
        )
    if attachment.sha256 is not None:
        actual_sha256 = hashlib.sha256(data).hexdigest()
        if attachment.sha256 != actual_sha256:
            raise SessionRunInvalidConfigError(
                f"attachment {attachment.fileId} sha256 does not match content"
            )
    return data


def _capability_metadata(capability: Any) -> dict[str, Any]:
    """Optional runtime restrictions a capability may not publish at all."""
    metadata = getattr(capability, "metadata", None)
    return metadata if isinstance(metadata, dict) else {}


def _validate_attachment_mime_types(metadata: dict[str, Any], media_types: list[str]) -> None:
    """Enforce optional runtime MIME restrictions on stored upload metadata."""
    if "allowedMimeTypes" not in metadata:
        return
    raw = metadata["allowedMimeTypes"]
    allowed = {
        value.strip().lower() for value in raw if isinstance(value, str)
        and re.fullmatch(r"[a-z0-9!#$&^_.+-]+/[a-z0-9!#$&^_.+-]+", value.strip().lower())
    } if isinstance(raw, list) else set()
    for media_type in media_types:
        normalized = media_type.split(";", 1)[0].strip().lower()
        if normalized not in allowed:
            raise SessionRunConflictError(f"attachment type is not supported by this runtime: {normalized}")
