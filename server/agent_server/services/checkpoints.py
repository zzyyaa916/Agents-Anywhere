from __future__ import annotations

import hashlib
import json
from typing import Annotated, Any, Protocol

from pydantic import Field, TypeAdapter

from agent_server.core.checkpoints import (
    CheckpointCreate,
    CheckpointFork,
    CheckpointOperation,
)
from agent_server.core.models import MessageCreateRequest, TimelineItemIn
from agent_server.core.task_groups import TaskGroupHandoff
from agent_server.services.task_groups import TaskGroupService

MAX_CONTEXT = 256 * 1024
REVIEW_ROUND = TypeAdapter(Annotated[int, Field(strict=True, ge=1)])


class Repository(Protocol):
    async def get_session(self, session_id: str, *, user_id: str) -> Any: ...
    async def get_project(self, project_id: str, *, user_id: str) -> Any: ...
    async def get_active_run(self, session_id: str) -> dict | None: ...
    async def list_timeline_since(
        self, *, session_id: str, after_seq: int, limit: int
    ) -> Any: ...
    async def upsert_timeline_item(
        self, *, session_id: str, item: Any, append: bool
    ) -> Any: ...


class CheckpointService:
    def __init__(self, store, rpc, sessions, publish=None):
        self.store, self.rpc, self.sessions, self.publish = (
            store,
            rpc,
            sessions,
            publish,
        )

    async def session(self, session_id, user_id, *, idle=False):
        session = await self.store.get_session(session_id, user_id=user_id)
        if (
            not session.projectId
            or not session.cwd
            or session.archived
            or not session.takeover
        ):
            raise ValueError("会话没有可写项目工作区")
        await self.store.get_project(session.projectId, user_id=user_id)
        if idle and (
            session.status != "idle" or await self.store.get_active_run(session_id)
        ):
            raise ValueError("请等待本轮结束并在会话空闲后操作检查点")
        return session

    async def request(self, session, action, **params):
        return await self.rpc.request(
            session.connectorId,
            "checkpoint." + action,
            {
                "sessionId": session.id,
                "runtime": session.runtime,
                "runtimeId": session.runtimeId,
                "externalSessionId": session.externalSessionId,
                "root": session.cwd,
                **params,
            },
            timeout=180,
        )

    async def context(self, session_id):
        items, after = [], 0
        while True:
            page, more = await self.store.list_timeline_since(
                session_id=session_id, after_seq=after, limit=500
            )
            items.extend(page)
            if not more or not page:
                break
            next_seq = max(item.updatedSeq for item in page)
            if next_seq <= after:
                raise ValueError("无法冻结会话时间线，请刷新后重试")
            after = next_seq
        items.sort(key=lambda item: (item.orderSeq, item.id))
        messages, attachments = [], []
        for item in items:
            if (
                item.type == "message"
                and item.role in {"user", "assistant"}
                and isinstance(item.content, dict)
            ):
                text = item.content.get("text")
                if isinstance(text, str):
                    messages.append(f"[{item.role}] {text}")
                attachments.extend(item.content.get("attachments", []))
        text = "\n\n".join(messages)
        if len(text.encode()) > MAX_CONTEXT:
            raise ValueError("检查点对话上下文超过 256 KiB，未存档；不会静默截断")
        last = max(items, key=lambda item: (item.orderSeq, item.id)) if items else None
        position = (
            {
                "itemId": last.id,
                "orderSeq": last.orderSeq,
                "updatedSeq": last.updatedSeq,
            }
            if last
            else None
        )
        return text, position, attachments

    async def marker(self, session_id, identifier, text, **metadata):
        content = {"kind": "notice", "code": "checkpoint", "text": text, **metadata}
        marker = TimelineItemIn(
            id=identifier,
            sessionId=session_id,
            type="system",
            status="done",
            role="system",
            content=content,
            source={"runtime": "platform", "itemType": "checkpoint"},
            orderSeq=0,
            revision=1,
            contentHash="sha256:"
            + hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest(),
        )
        written = await self.store.upsert_timeline_item(
            session_id=session_id, item=marker, append=True
        )
        if self.publish:
            await self.publish(
                session_id,
                {
                    "sessionId": session_id,
                    "nextSeq": written.item.updatedSeq,
                    "item": written.item.model_dump(mode="json"),
                },
            )

    async def list(self, session_id, *, user_id):
        session = await self.session(session_id, user_id)
        return await self.request(session, "list")

    async def create(self, session_id, payload: CheckpointCreate, *, user_id):
        return await self._create(
            session_id,
            payload,
            user_id=user_id,
            source="manual",
            review_round=None,
            loop_id=None,
        )

    async def _create(
        self, session_id, payload, *, user_id, source, review_round, loop_id
    ):
        session = await self.session(session_id, user_id, idle=True)
        context, position, attachments = await self.context(session_id)
        result = await self.request(
            session,
            "create",
            **payload.model_dump(),
            source=source,
            reviewRound=review_round,
            loopId=loop_id,
            context=context,
            position=position,
            attachments=attachments,
        )
        await self.marker(
            session_id,
            "checkpoint_created_" + result["id"],
            "已创建检查点 " + result["name"],
            checkpointId=result["id"],
            position=result["position"],
        )
        return result

    @staticmethod
    def loop_id(value):
        import re

        if not isinstance(value, str) or not re.fullmatch(
            r"[A-Za-z0-9_-]{1,160}", value
        ):
            raise ValueError("invalid review loop identity")
        return value

    async def begin_review(self, session_id, loop_id, *, user_id):
        session = await self.session(session_id, user_id)
        return await self.request(session, "begin_review", loopId=self.loop_id(loop_id))

    async def preflight_for_round(
        self, session_id, operation_id, round, *, loop_id, user_id
    ):
        session = await self.session(session_id, user_id, idle=True)
        await self.context(session_id)
        operation = CheckpointOperation(operationId=operation_id)
        return await self.request(
            session,
            "preflight",
            operationId=operation.operationId,
            loopId=self.loop_id(loop_id),
            reviewRound=REVIEW_ROUND.validate_python(round),
        )

    async def create_for_round(
        self, session_id, operation_id, round, *, loop_id, user_id, name=None
    ):
        return await self._create(
            session_id,
            CheckpointCreate(operationId=operation_id, name=name),
            user_id=user_id,
            source="review",
            review_round=REVIEW_ROUND.validate_python(round),
            loop_id=self.loop_id(loop_id),
        )

    async def list_for_round(self, session_id, round=None, *, loop_id, user_id):
        loop_id = self.loop_id(loop_id)
        if round is not None:
            round = REVIEW_ROUND.validate_python(round)
        points = (await self.list(session_id, user_id=user_id))["checkpoints"]
        return sorted(
            [
                point
                for point in points
                if point.get("source") == "review"
                and point.get("loopId") == loop_id
                and (round is None or point.get("reviewRound") == round)
            ],
            key=lambda point: (point["reviewRound"], point["createdAt"], point["id"]),
        )

    async def get_for_round(self, session_id, round, *, loop_id, user_id):
        round = REVIEW_ROUND.validate_python(round)
        points = await self.list_for_round(
            session_id, round, loop_id=loop_id, user_id=user_id
        )
        if len(points) != 1:
            raise ValueError("审核轮次检查点不存在或不唯一")
        return points[0]

    async def restore_for_round(
        self, session_id, round, operation_id, *, loop_id, user_id
    ):
        operation = CheckpointOperation(operationId=operation_id)
        point = await self.get_for_round(
            session_id, round, loop_id=loop_id, user_id=user_id
        )
        return await self.restore(
            session_id,
            point["id"],
            "review-restore-"
            + hashlib.sha256(f"{loop_id}:{operation.operationId}".encode()).hexdigest(),
            user_id=user_id,
        )

    async def rename(self, session_id, checkpoint_id, name, *, user_id):
        session = await self.session(session_id, user_id)
        return await self.request(
            session, "rename", checkpointId=checkpoint_id, name=name
        )

    async def delete(self, session_id, checkpoint_id, *, user_id):
        session = await self.session(session_id, user_id, idle=True)
        return await self.request(session, "delete", checkpointId=checkpoint_id)

    async def restore(self, session_id, checkpoint_id, operation_id, *, user_id):
        session = await self.session(session_id, user_id)
        existing = (await self.request(session, "operation", operationId=operation_id))[
            "operation"
        ]
        if existing:
            if (
                existing["checkpointId"] != checkpoint_id
                or existing["status"] != "restored"
            ):
                raise ValueError("回退操作标识不一致或曾中断，请人工核查；不会重复恢复")
            result = existing
        else:
            session = await self.session(session_id, user_id, idle=True)
            result = await self.request(
                session, "restore", checkpointId=checkpoint_id, operationId=operation_id
            )
        marker_id = (
            "checkpoint_restore_"
            + hashlib.sha256(operation_id.encode()).hexdigest()[:40]
        )
        await self.marker(
            session_id,
            marker_id,
            "已回退到检查点 " + result["name"],
            checkpointId=checkpoint_id,
            restoredAt=result["restoredAt"],
            conversationUnchanged=True,
        )
        claim = await self.request(
            session, "notification.claim", operationId=operation_id
        )
        if claim["claimed"]:
            status = "unknown"
            try:
                response = await self.sessions.send_message(
                    session_id,
                    MessageCreateRequest(
                        content=f"[AA 系统提示] 工作区文件已回退到检查点「{result['name']}」。对话历史没有回退或删除。此次仅告知文件状态，请勿自动修改文件；等待用户下一条指令。",
                        clientMessageId=marker_id + "_notice",
                    ),
                    user_id=user_id,
                )
                status = "delivered" if response.ok else "failed"
            except Exception:  # noqa: BLE001 - do not replay a possibly paid notification turn
                status = "unknown"
            result = await self.request(
                session, "notification.finish", operationId=operation_id, status=status
            )
        else:
            result = claim
            result.pop("claimed", None)
        delivered = result["notificationStatus"] == "delivered"
        return {
            **result,
            "status": "complete" if delivered else "partial",
            "message": "文件已回退，对话保留；AI 系统提示已发送"
            if delivered
            else "文件已回退，对话保留；AI 提示尚未确认送达，请核查原会话，勿重复投递",
        }

    async def fork(
        self, session_id, checkpoint_id, payload: CheckpointFork, *, user_id
    ):
        session = await self.session(session_id, user_id, idle=True)
        frozen = await self.request(session, "get", checkpointId=checkpoint_id)
        groups = TaskGroupService(self.store, self.rpc, self.sessions)
        request = TaskGroupHandoff(
            operationId=payload.operationId,
            slot=0,
            mode="continue",
            target=payload.target,
            instructions=f"从检查点「{frozen['name']}」的文件与该点之前的对话上下文继续。原会话和之后的消息没有回退；你有独立的新会话和工作区。",
        )
        result = await groups.handoff_session(
            session_id, request, user_id=user_id, checkpoint=frozen
        )
        return await groups.start(result["id"], 0, user_id=user_id)
