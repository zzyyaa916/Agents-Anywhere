import asyncio
import hashlib
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from agent_server.core.models import (
    MessageCreateRequest,
    SessionCreateAndStartRequest,
    TimelineItemIn,
)


class ScheduledJobsService:
    def __init__(
        self, store, rpc, sessions, publish=None, clock=None, confirm_recovery=None
    ):
        self.store, self.rpc, self.sessions, self.publish = (
            store,
            rpc,
            sessions,
            publish,
        )
        self.confirm_recovery = confirm_recovery
        self.clock = clock or (lambda: datetime.now(UTC))

    async def _resolve_target(self, request, user_id):
        if request.sessionId:
            session = await self.store.get_session(request.sessionId, user_id=user_id)
            if session.archived or not session.takeover:
                raise ValueError("Choose a writable, unarchived session")
            return (
                session.projectId,
                session.runtimeId or session.runtime,
                session.connectorId,
                session.runtime,
            )
        project = await self.store.get_project(request.projectId, user_id=user_id)
        instance = await self.store.get_device_runtime(
            project.connectorId, request.runtimeId, user_id=user_id
        )
        return (
            project.id,
            request.runtimeId,
            project.connectorId,
            instance["runtimeType"],
        )

    async def create(self, request, user_id):
        project_id, runtime_id, connector_id, runtime = await self._resolve_target(
            request, user_id
        )
        job = request.model_dump(mode="json") | {
            "id": uuid4().hex,
            "userId": user_id,
            "projectId": project_id,
            "runtimeId": runtime_id,
            "connectorId": connector_id,
            "runtime": runtime,
            "createdAt": self.clock().isoformat(),
            "nextRunAt": request.schedule.next_after(None).isoformat(),
        }
        await self.store.create_scheduled_job(job)
        return job

    async def replace(self, identifier, request, user_id):
        """Edit a task while keeping its id, owner, creation time and enabled state."""
        existing = await self.store.get_scheduled_job(identifier, user_id)
        project_id, runtime_id, connector_id, runtime = await self._resolve_target(
            request, user_id
        )
        job = request.model_dump(mode="json") | {
            "id": existing["id"],
            "userId": user_id,
            "projectId": project_id,
            "runtimeId": runtime_id,
            "connectorId": connector_id,
            "runtime": runtime,
            "createdAt": existing.get("createdAt", self.clock().isoformat()),
            "nextRunAt": request.schedule.next_after(None).isoformat(),
        }
        await self.store.replace_scheduled_job(job)
        return job

    async def run_now(self, identifier, user_id):
        """Materialize one immediate occurrence for an enabled task.

        The regular worker claims it through the same fence as any scheduled
        occurrence, so the UI never fakes a local run.
        """
        job = await self.store.get_scheduled_job(identifier, user_id)
        # A paused task may still be run once manually; enabling stays a separate action.
        return await self.store.create_manual_scheduled_occurrence(job, self.clock())

    async def marker(self, item, text):
        sid = item.get("sessionId") or item["job"].get("sessionId")
        if not sid:
            return
        content = {
            "kind": "notice",
            "code": "scheduled_job",
            "text": "定时任务 · " + text,
            "scheduledJobId": item["jobId"],
            "occurrenceId": item["id"],
            "href": "/?scheduledJob=" + item["jobId"],
        }
        marker = TimelineItemIn(
            id="scheduled-"
            + hashlib.sha256(
                (item["id"] + text + str(item.get("attempt", 0))).encode()
            ).hexdigest()[:40],
            sessionId=sid,
            type="system",
            role="system",
            status="done",
            orderSeq=0,
            source={"runtime": "platform"},
            content=content,
            contentHash=hashlib.sha256(str(content).encode()).hexdigest(),
        )
        written = await self.store.upsert_timeline_item(
            session_id=sid, item=marker, append=True
        )
        if self.publish:
            await self.publish(
                sid,
                {
                    "sessionId": sid,
                    "nextSeq": written.item.updatedSeq,
                    "item": written.item.model_dump(mode="json"),
                },
            )

    async def prepare_target(self, item):
        job = item["job"]
        if job.get("sessionId"):
            session = await self.store.get_session(
                job["sessionId"], user_id=job["userId"]
            )
            item["sessionId"] = session.id
            return session
        # Reserve a deterministic session only for an executable occurrence.
        sid = "sess_scheduled_" + hashlib.sha256(item["id"].encode()).hexdigest()[:32]
        try:
            session = await self.store.get_session(sid, user_id=job["userId"])
        except KeyError:
            project = await self.store.get_project(
                job["projectId"], user_id=job["userId"]
            )
            session = await self.store.create_session(
                connector_id=job["connectorId"],
                project_id=project.id,
                user_id=job["userId"],
                runtime=job["runtime"],
                runtime_id=job["runtimeId"],
                external_session_id=None,
                title="定时任务",
                cwd=project.workspacePath,
                session_id=sid,
                takeover=True,
            )
        item["sessionId"] = session.id
        return session

    async def step(self):
        now = self.clock()
        await self.store.materialize_scheduled_jobs(now)
        item = await self.store.claim_scheduled_occurrence(now)
        if not item:
            resolved = await self.store.reconcile_scheduled_dispatch(now)
            if resolved:
                await self.marker(resolved, resolved["error"] or "收到延迟回执，设备已确认派发")
                return True
            return False
        if item["state"] == "dispatching":
            item.update(state="outcome_unknown", error="执行结果待核查")
            await self.store.save_scheduled_occurrence(item, now)
            await self.marker(item, "执行结果待核查")
            return True
        if item["disabled"]:
            item["state"] = "skipped"
            await self.store.save_scheduled_occurrence(item, now)
            await self.marker(item, "已跳过（任务已停用或删除）")
            return True
        try:
            if item["state"] == "skip_notice_pending":
                item.update(
                    state="skipped",
                    error=(
                        "已跳过（错过超过 1 小时）"
                        if now - datetime.fromisoformat(item["scheduledAt"])
                        > timedelta(hours=1)
                        else "已跳过（较早执行点）"
                    ),
                )
                await self.store.save_scheduled_occurrence(item, now)
                await self.marker(item, item["error"])
                return True
            session = await self.prepare_target(item)
            if item.get("skipAudit"):
                await self.marker(item, item["skipAudit"])
            if session.archived or not session.takeover:
                raise ValueError("目标会话已归档或只读")
            instance = await self.store.get_device_runtime(
                session.connectorId,
                session.runtimeId or session.runtime,
                user_id=item["job"]["userId"],
            )
            if instance.get("status") != "running" or not instance.get("available"):
                if item["state"] != "waiting_recovery":
                    item["state"] = "waiting_runtime"
                await self.store.save_scheduled_occurrence(item, now, delay=30)
                return True
            if not await self.rpc.is_online(session.connectorId):
                item["state"] = "waiting_runtime"
                await self.store.save_scheduled_occurrence(item, now, delay=30)
                return True
            if not item["job"].get("sessionId"):
                inventory = await self.store.list_session_inventory(
                    user_id=item["job"]["userId"]
                )
                blocker = next(
                    (
                        s
                        for s in inventory
                        if s.connectorId == session.connectorId
                        and (s.runtimeId or s.runtime)
                        == (session.runtimeId or session.runtime)
                        and (s.quotaLimit or {}).get("state") == "limited"
                    ),
                    None,
                )
                if blocker:
                    item.update(
                        state="waiting_recovery",
                        requiresRecovery=True,
                        recoverySessionId=blocker.id,
                    )
                    await self.store.save_scheduled_occurrence(item, now, delay=30)
                    return True
            state_result = (
                await self.rpc.request(
                    session.connectorId,
                    "session.state",
                    {
                        "sessionId": session.id,
                        "runtime": session.runtime,
                        "runtimeId": session.runtimeId,
                        "externalSessionId": session.externalSessionId,
                    },
                    timeout=30,
                )
                if session.externalSessionId
                else {}
            )
            native = state_result.get("state") or {}
            limited = (
                (session.quotaLimit or {}).get("state") == "limited"
                or native.get("status") == "limited"
                or (native.get("metadata") or {}).get("quotaLimited") is True
                or (native.get("error") or {}).get("code") == "ACCOUNT_QUOTA"
            )
            if item["state"] == "waiting_recovery" or item.get("requiresRecovery"):
                recovery_session = (
                    await self.store.get_session(
                        item["recoverySessionId"], user_id=item["job"]["userId"]
                    )
                    if item.get("recoverySessionId")
                    else session
                )
                if self.confirm_recovery is None or not await self.confirm_recovery(
                    recovery_session, item
                ):
                    await self.store.save_scheduled_occurrence(item, now, delay=30)
                    return True
                item.pop("requiresRecovery", None)
                # The confirmation may resolve the native quota notice; discard the earlier observation.
                session = await self.store.get_session(
                    session.id, user_id=item["job"]["userId"]
                )
            elif limited:
                item["requiresRecovery"] = True
                item["state"] = "waiting_recovery"
                await self.store.save_scheduled_occurrence(item, now, delay=30)
                return True
            if await self.store.get_active_run(session.id) or session.status in {
                "running",
                "waiting",
                "pending",
                "stopping",
                "waiting_approval",
                "blocked",
            }:
                item["state"] = "waiting_runtime"
                await self.store.save_scheduled_occurrence(item, now, delay=15)
                return True
            item["state"] = "dispatching"
            # Durable fence before the first possibly paid call.
            if not await self.store.reserve_scheduled_dispatch(item, now):
                item["state"] = "skipped"
                await self.store.save_scheduled_occurrence(item, now)
                await self.marker(item, "已跳过（任务已停用或删除）")
                return True
            await self.marker(item, "派发尝试")
            message_id = "scheduled-" + item["id"] + "-" + str(item.get("attempt", 0))
            job = item["job"]
            if session.externalSessionId:
                response = await self.sessions.send_message(
                    session.id,
                    MessageCreateRequest(
                        content=job["content"], clientMessageId=message_id
                    ),
                    user_id=job["userId"],
                    lifecycle_source="scheduled",
                )
                if not response.ok:
                    raise ValueError("Runtime did not confirm execution")
            else:
                response = await self.sessions.create_and_start_session(
                    SessionCreateAndStartRequest(
                        connectorId=job["connectorId"],
                        projectId=job["projectId"],
                        runtime=job["runtime"],
                        runtimeId=job["runtimeId"],
                        cwd=session.cwd,
                        content=job["content"],
                        title="定时任务",
                        selections=job["selections"],
                        clientMessageId=message_id,
                    ),
                    user_id=job["userId"],
                    reserved_session_id=session.id,
                )
                result = response.get("connectorResult") if isinstance(response, dict) else None
                if (
                    not isinstance(result, dict)
                    or result.get("ok") is False
                    or result.get("messageAccepted") is False
                    or not (result.get("messageAccepted") is True or result.get("ok") is True
                            or result.get("externalSessionId"))
                ):
                    raise ValueError("Runtime did not confirm creation")
            item.update(state="succeeded", error=None)
            await self.store.save_scheduled_occurrence(item, self.clock())
        except Exception as error:  # noqa: BLE001 - persist uncertainty before releasing a paid attempt
            # Once dispatch was fenced, receipt loss cannot authorize an automatic retry.
            detail = getattr(error, "detail", None)
            code = detail.get("code") if isinstance(detail, dict) else None
            proven_unexecuted = isinstance(detail, dict) and (
                not detail.get("resultUnknown", False)
                or (
                    detail.get("created") is False
                    and detail.get("messageAccepted") is False
                )
            )
            if code in {"session_usage_limited", "ACCOUNT_QUOTA"} and proven_unexecuted:
                item.update(state="waiting_recovery", requiresRecovery=True, error=None)
            elif item["state"] == "dispatching" and isinstance(detail, dict) and (
                (code == "not_dispatched" and detail.get("resultUnknown") is False)
                or (detail.get("created") is False and detail.get("messageAccepted") is False)
            ):
                item.update(state="failed", error="设备确认未派发，请检查模型、项目目录和运行实例")
            elif item["state"] in {"dispatching", "succeeded"}:
                reason = {
                    "connector_offline": "设备连接中断",
                    "invalid_runtime_binding": "设备返回的会话标识不一致",
                    "invalid_connector_result": "设备回执无效",
                    "codex_invalid_selection": "Codex 模型或权限配置无效",
                    "codex_thread_start_failed": "Codex 未返回会话标识",
                }.get(code, "未收到可靠的执行回执")
                item.update(state="outcome_unknown", error=f"执行结果待核查（{reason}，不会自动重发）")
            elif isinstance(error, (KeyError, ValueError)):
                item.update(state="failed", error=str(error)[:500])
            else:
                item.update(state="waiting_runtime", error=str(error)[:500])
            await self.store.save_scheduled_occurrence(item, self.clock(), delay=30)
            if item["state"] == "outcome_unknown" or (item["state"] == "failed" and proven_unexecuted):
                await self.marker(item, item["error"])
        return True


async def run_scheduled_jobs(factory):
    while True:
        try:
            await factory().step()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - isolate worker errors and keep durable records
            from loguru import logger

            logger.exception("scheduled job worker failed")
        await asyncio.sleep(1)
