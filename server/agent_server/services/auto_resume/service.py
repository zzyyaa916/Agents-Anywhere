from __future__ import annotations

import asyncio
import hashlib
import json
import time
from datetime import UTC, datetime

from agent_server.core.auto_resume import ACTIVE, RESUME_POLICIES, wait_seconds
from agent_server.core.models import MessageCreateRequest, TimelineItemIn


class AutoResumeService:
    def __init__(
        self,
        store,
        rpc,
        runs,
        usage,
        confirm,
        *,
        available,
        worker_running=True,
        publish=None,
        clock=time.time,
        balance=None,
        confirm_balance=None,
    ):
        self.store, self.rpc, self.runs, self.usage, self.confirm = (
            store,
            rpc,
            runs,
            usage,
            confirm,
        )
        self.available, self.publish, self.clock = available, publish, clock
        self.balance, self.confirm_balance = balance, confirm_balance
        self.worker_running = worker_running

    async def view(self, session_id, *, user_id):
        session = await self.store.get_session(session_id, user_id=user_id)
        data = await self.store.auto_resume_view(session_id)
        reason = None
        policy = RESUME_POLICIES.get(session.runtime)
        if not self.worker_running:
            reason = "服务端自动续跑任务未运行"
        elif not policy:
            reason = "此 AI 尚未接入可靠的额度恢复检测"
        elif policy.kind == "balance" and (self.balance is None or self.confirm_balance is None):
            reason = "DSH 余额恢复未接通"
        elif policy.kind == "quota" and not self.available:
            reason = "服务端恢复确认尚未就绪，自动续跑不可用"
        elif session.archived or not session.takeover or not session.externalSessionId:
            reason = "会话尚不可续跑：需接管且保留原生会话标识"
        return {**data, "available": reason is None, "reason": reason}

    async def marker(self, event, state, payload):
        labels = {
            "waiting": "工作因限额中断，等待服务端确认恢复后自动续跑。",
            "sending": "限额恢复后自动续跑",
            "sent": "限额恢复后自动续跑：已投递。",
            "unknown": "自动续跑投递结果未知，已停手，不会自动重发，请核查原会话。",
            "capped": "连续自动续跑已达 3 次，再次限额；已停止，请用户处理。",
            "expired": "已超过等待时限，自动续跑已停止。",
            "unsupported": "当前 AI 的恢复检测未接通，不会自动续跑。",
            "cancelled": "自动续跑已取消。",
        }
        if payload.get("runtime") == "codex":
            labels["waiting"] = "已因额度耗尽暂停。原账号恢复或在本设备切换到有额度的 Codex 账号后，将在原会话继续。"
            labels["expired"] = "等待额度恢复超过 8 天，自动续跑已停止。"
        if payload.get("runtime") == "claude":
            labels["waiting"] = "Claude Code 额度耗尽，等待原账号额度恢复后继续本会话。"
            labels["expired"] = "等待额度恢复超过 8 天，自动续跑已停止。"
        if payload.get("type") == "balance":
            labels["unsupported"] = "DSH 余额不足已记录；余额恢复检测未接通，不会自动续跑。"
            labels["expired"] = "等待恢复超过 24 小时，自动续跑已停止。"
            labels["waiting"] = "工作因余额不足中断，等待官方余额恢复确认。"
            labels["sending"] = "余额恢复后自动续跑"
            labels["sent"] = "余额恢复后自动续跑：已投递。"
        if state == "waiting" and not self.available and payload["runtime"] != "dsh":
            labels["waiting"] = "已记录限额中断；恢复确认依赖未集成，自动续跑不可用。"
        content = {
            "kind": "notice",
            "code": "auto_resume",
            "text": labels[state],
            "interruptionId": event["id"],
            "state": state,
            "attempt": payload.get("attempt", 0),
            "queueId": payload.get("queueId"),
            "severity": "warning"
            if state in {"unknown", "capped", "expired"}
            else "info",
        }
        item = TimelineItemIn(
            id=f"auto-resume-{event['id']}-{state}",
            sessionId=event["session_id"],
            type="system",
            role="system",
            status="done",
            content=content,
            source={"runtime": "platform", "itemType": "auto_resume"},
            orderSeq=0,
            contentHash=hashlib.sha256(
                json.dumps(content, sort_keys=True).encode()
            ).hexdigest(),
        )
        written = await self.store.upsert_timeline_item(
            session_id=event["session_id"], item=item, append=True
        )
        if self.publish:
            await self.publish(
                event["session_id"],
                {
                    "sessionId": event["session_id"],
                    "nextSeq": written.item.updatedSeq,
                    "item": written.item.model_dump(mode="json"),
                },
            )

    async def codex_resume_account(self, session, quota):
        try:
            cutoff = datetime.fromisoformat(quota["interruptedAt"])
            if cutoff.tzinfo is None:
                return None
            sample = await self.usage.codex_resume_usage(session)
            now = datetime.fromtimestamp(self.clock(), UTC)
            if (sample.runtime != "codex" or not sample.account_key or sample.stale
                    or sample.error_code or not sample.fetched_at
                    or sample.fetched_at <= cutoff
                    or not -30 <= (now - sample.fetched_at).total_seconds() <= 120):
                return None
            windows = sample.windows
            present = {w.kind for w in windows if not w.model_scope}
            required = set(quota.get("windows") or ()) if quota.get("accountKey") == sample.account_key else set()
            if not present.intersection({"five_hour", "weekly"}) or not required.issubset(present):
                return None
            if not all(w.remaining_percent > 0 and w.resets_at and w.resets_at > now for w in windows):
                return None
            return sample.account_key
        except Exception:  # Offline, legacy or malformed probes must not authorize a paid request.
            return None

    async def claude_recovery(self, session, quota, user_id):
        if not quota or not quota.get("accountKey"):
            return None
        try:
            cutoff = datetime.fromisoformat(quota["interruptedAt"])
        except (ValueError, TypeError, KeyError):
            return None
        if cutoff.tzinfo is None:
            return None
        try:
            await self.usage.manual_refresh(user_id)
            result = await self.usage.snapshot(user_id)
        except Exception:  # noqa: BLE001 - optional usage reads cannot become guessed positive quota
            return None
        now = datetime.fromtimestamp(self.clock(), UTC)
        for snapshot in result.snapshots:
            bound = any(
                b.connector_id == session.connectorId
                and b.runtime_id == session.runtimeId
                for b in snapshot.bindings
            )
            if not bound or snapshot.runtime != "claude_code":
                continue
            if snapshot.account_key != quota["accountKey"]:
                return False
            if snapshot.stale or not snapshot.fetched_at or snapshot.fetched_at <= cutoff:
                continue
            # A newer live zero overrides an earlier reset deadline. Expired
            # cached windows are neither proof of recovery nor a new veto.
            fresh = [w for w in snapshot.windows if w.received_at and w.received_at > cutoff
                     and w.resets_at and w.resets_at.tzinfo and w.resets_at > now]
            if any(w.remaining_percent <= 0 and w.received_at and w.received_at > cutoff
                   and (not w.resets_at or w.resets_at > now) for w in snapshot.windows):
                return False
            present = {w.kind for w in fresh}
            required = {"seven_day" if kind == "weekly" else kind for kind in quota.get("windows") or []}
            if not (required or {"five_hour"}).issubset(present):
                continue
            return True
        return None

    async def user_intervened(self, event, session):
        cursor = event["payload"]["cursor"]
        # Complete snapshots may replay older user messages. Only newer sequence facts count.
        while True:
            items, more = await self.store.list_timeline_since(
                session_id=session.id, after_seq=cursor, limit=500
            )
            for item in items:
                if (
                    item.type == "message"
                    and item.role == "user"
                    and not (
                        event["payload"].get("originalMessageId")
                        and item.source.clientMessageId
                        == event["payload"]["originalMessageId"]
                    )
                ):
                    return True
                cursor = max(cursor, item.updatedSeq)
            if not more or not items:
                return False

    async def step(self, identifier):
        event = await self.store.claim_auto_resume(identifier, self.clock(), 60)
        if not event:
            return
        payload = event["payload"]
        try:
            state = event["state"]
            if state == "sending":
                await self.marker(event, "unknown", payload)
                await self.store.finish_auto_resume(
                    identifier,
                    "unknown",
                    reason="server restarted after durable dispatch intent",
                )
                return
            if state not in ACTIVE:
                await self.marker(event, state, payload)
                await self.store.finish_auto_resume(identifier)
                return
            session = await self.store.get_session(event["session_id"])
            user_id = await self.store.get_session_user_id(session.id)
            if (
                session.archived
                or not session.takeover
                or session.connectorId != payload.get("connectorId", session.connectorId)
                or session.runtime != payload["runtime"]
                or session.runtimeId != payload["runtimeId"]
                or session.projectId != payload.get("projectId")
                or session.cwd != payload.get("cwd")
                or not session.externalSessionId
                or session.externalSessionId != payload["externalSessionId"]
            ):
                await self.store.cancel_auto_resume(session.id)
                return
            if await self.user_intervened(event, session):
                await self.store.cancel_auto_resume(session.id)
                return
            policy = RESUME_POLICIES.get(session.runtime)
            if not policy or payload.get("type") != policy.kind:
                await self.marker(event, "unsupported", payload)
                await self.store.finish_auto_resume(identifier, "unsupported")
                return
            if self.clock() - payload["createdAt"] >= wait_seconds(session.runtime):
                await self.marker(event, "expired", payload)
                await self.store.finish_auto_resume(identifier, "expired")
                return
            if not payload.get("notified"):
                await self.marker(event, "waiting", payload)
                await self.store.finish_auto_resume(
                    identifier, release=False, notified=True
                )
            if policy.kind == "balance":
                if self.balance is None or self.confirm_balance is None:
                    await self.marker(event, "unsupported", payload)
                    await self.store.finish_auto_resume(identifier, "unsupported")
                    return
                if not await self.rpc.is_online(
                    session.connectorId
                ) or await self.store.get_active_run(session.id):
                    return
                value = await self.balance.get(
                    session.connectorId,
                    session.runtimeId,
                    user_id=user_id,
                    force=True,
                    session_id=session.id,
                    external_session_id=session.externalSessionId,
                )
                if value.get("status") not in {
                    "available",
                    "insufficient",
                } or not value.get("accountKey"):
                    return
                previous = payload.get("balanceAccountKey")
                if previous and previous != value["accountKey"]:
                    await self.store.cancel_auto_resume(session.id)
                    return
                if not previous:
                    await self.store.finish_auto_resume(
                        identifier, release=False, balanceAccountKey=value["accountKey"]
                    )
                if value["status"] != "available" or not await self.confirm_balance(
                    session
                ):
                    return
                await self.dispatch(event, session, user_id)
                return
            if not self.available:
                return
            if not await self.rpc.is_online(session.connectorId):
                return
            quota = session.quotaLimit
            original = payload.get("quota")
            if (
                not quota
                or not original
                or quota.get("interruptedAt") != original.get("interruptedAt")
                or quota.get("episode") != original.get("episode")
            ):
                await self.store.cancel_auto_resume(session.id)
                return
            if quota.get("state") in {"stopped", "resumed"}:
                await self.store.cancel_auto_resume(session.id)
                return
            if await self.store.get_active_run(session.id):
                return
            account = None
            if quota.get("externalSessionId") != session.externalSessionId:
                return
            if policy.proof == "codex_login":
                account = await self.codex_resume_account(session, quota)
                if not account:
                    return
            elif policy.proof == "claude_usage":
                credit = await self.claude_recovery(session, quota, user_id)
                if credit is False or (credit is not True and quota.get("state") != "ready"):
                    return
            elif not callable(policy.proof) or await policy.proof(self.rpc, session, quota) is not True:
                return
            if await self.runs._read_runtime_status(session, resume_probe=True) not in {"idle", "error"}:
                return
            if not await self.confirm(session, quota):
                return
            await self.dispatch(event, session, user_id, resume_account=account)
        except KeyError:
            return  # Session deletion cascades its pending work.
        except Exception as error:  # noqa: BLE001 - persist optional recovery errors and keep bounded retries
            await self.store.finish_auto_resume(identifier, error=type(error).__name__)
        finally:
            registered = RESUME_POLICIES.get(payload["runtime"])
            await self.store.release_auto_resume(
                identifier, registered.poll_seconds if registered else 300, self.clock()
            )

    async def dispatch(self, event, session, user_id, *, resume_account=None):
        identifier = event["id"]
        # Ownership and a fresh user generation are checked under the session row lock.
        selected = await self.store.authorize_auto_resume(
            identifier, expected_generation=event["payload"]["generation"],
        )
        if selected is None:
            return
        await self.marker(event, "sending", selected)
        try:
            result = await self.runs.send_message(
                session.id,
                MessageCreateRequest(**selected["message"]),
                user_id=user_id,
                automation=True,
                lifecycle_source="autoResume",
                **({"resume_account": resume_account} if resume_account else {}),
            )
            if not result.ok:
                raise RuntimeError("runtime did not confirm continuation")
        except Exception:  # noqa: BLE001 - never replay an uncertain paid delivery
            await self.marker(event, "unknown", selected)
            await self.store.finish_auto_resume(identifier, "unknown")
            return
        await self.marker(event, "sent", selected)
        await self.store.finish_auto_resume(identifier, "sent")


async def run_auto_resumes(factory):
    from loguru import logger

    while True:
        try:
            service = factory()
            for identifier in await service.store.due_auto_resumes(service.clock()):
                await service.step(identifier)
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001 - one sweep failure must not kill the worker
            logger.warning("Auto resume sweep failed: {}", type(error).__name__)
        await asyncio.sleep(15)
