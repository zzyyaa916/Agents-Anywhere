from __future__ import annotations

import hashlib
import json
from typing import Any, Protocol

from agent_server.core.inline_comments import Prepare, feedback_id, render
from agent_server.core.models import TimelineItemIn
from agent_server.core.utc import utc_now


class Repository(Protocol):
    async def get_session(self, session_id, *, user_id): ...
    async def get_project(self, project_id, *, user_id): ...
    async def inline_base(self, session, user_id): ...
    async def list_inline_batches(self, session_id): ...
    async def put_inline_batch(self, session_id, request, batch): ...
    async def inline_receipt(self, session_id, batch): ...
    async def mark_inline_responded(self, session_id, operation_id, response): ...
    async def upsert_timeline_item(self, **kwargs): ...


class Rpc(Protocol):
    async def request(self, connector_id, method, params, *, timeout): ...


class InlineCommentService:
    def __init__(
        self, store: Repository, rpc: Rpc, delivery_available: bool, publish=None
    ):
        self.store, self.rpc, self.delivery_available = store, rpc, delivery_available
        self.publish = publish

    async def owned(self, session_id, user_id, *, writable=False):
        session = await self.store.get_session(session_id, user_id=user_id)
        if not session.projectId or not session.cwd:
            raise ValueError("会话没有项目工作目录")
        await self.store.get_project(session.projectId, user_id=user_id)
        if writable and (session.archived or not session.takeover):
            raise ValueError("会话不可写")
        return session

    async def inspect(self, session, base=None):
        if base == "conversation":
            return {
                "available": False,
                "reason": "会话模式没有 Git diff",
                "base": None,
                "files": [],
            }
        return await self.rpc.request(
            session.connectorId,
            "inline.diff",
            {"root": session.cwd, "base": base},
            timeout=180,
        )

    async def validate(self, session, comments, cache=None):
        if cache is None:
            cache = {}
        result = []
        for comment in comments:
            anchor = comment["anchor"]
            base = anchor["base"]
            if base not in cache:
                diff = await self.inspect(session, base)
                cache[base] = [line for file in diff["files"] for line in file["lines"]]
            result.append({**comment, "expired": anchor not in cache[base]})
        return result

    async def prepare(self, session_id, payload: Prepare, *, user_id):
        session = await self.owned(session_id, user_id, writable=True)
        if not self.delivery_available:
            raise ValueError(
                "dependency_unavailable: 需先集成审核闭环 review-feedback 入口"
            )
        request = payload.model_dump(mode="json")
        for batch in await self.store.list_inline_batches(session_id):
            if batch["operationId"] == payload.operationId:
                # The repository compares the original request, never regenerate frozen content.
                batch = await self.store.put_inline_batch(session_id, request, batch)
                return {"batch": batch, "feedback": batch["feedback"]}
        comments = await self.validate(session, request["comments"])
        content = render(comments)
        if len(content) > 32000:
            raise ValueError("评论批次超过回送上限，请减少条数或正文长度")
        feedback = {
            "operationId": payload.operationId,
            "source": "inline",
            "content": content,
        }
        batch = {
            "operationId": payload.operationId,
            "createdAt": utc_now(),
            "comments": comments,
            "feedback": feedback,
        }
        batch = await self.store.put_inline_batch(session_id, request, batch)
        return {"batch": batch, "feedback": batch["feedback"]}

    async def view(self, session_id, *, user_id):
        session = await self.owned(session_id, user_id)
        batches = await self.store.list_inline_batches(session_id)
        try:
            diff = await self.inspect(
                session, await self.store.inline_base(session, user_id)
            )
            inspection_error = None
        except (RuntimeError, OSError, ValueError, TimeoutError) as error:
            # Keep the saved feedback readable when the device is offline. No send on unknown anchors.
            inspection_error = str(error)
            diff = {
                "available": False,
                "reason": inspection_error,
                "base": None,
                "files": [],
            }
        cache = {}
        if inspection_error is None and diff["base"]:
            cache[diff["base"]] = [
                line for file in diff["files"] for line in file["lines"]
            ]
        output = []
        for batch in batches:
            receipt, response = await self.store.inline_receipt(session_id, batch)
            if response and not batch.get("terminalResponseItemId"):
                batch = await self.store.mark_inline_responded(
                    session_id, batch["operationId"], response
                )
                response = batch["terminalResponseItemId"]
            comments = batch["comments"]
            if not response and inspection_error is None:
                try:
                    comments = await self.validate(session, comments, cache)
                except (RuntimeError, OSError, ValueError, TimeoutError):
                    comments = [{**comment, "expired": True} for comment in comments]
            status = "responded" if response else "pending"
            value = {
                **batch,
                "comments": comments,
                "receipt": receipt,
                "status": status,
                "responseItemId": response,
            }
            output.append(value)
            if receipt == "sent":
                text = render(comments, responded=bool(response)) + (
                    f"\n已回应：{response}" if response else "\n待处理"
                )
                content: dict[str, Any] = {
                    "text": text,
                    "kind": "inline_comments",
                    "comments": comments,
                    "operationId": batch["operationId"],
                    "responseItemId": response,
                }
                written = await self.store.upsert_timeline_item(
                    session_id=session_id,
                    append=True,
                    item=TimelineItemIn(
                        id="inline-" + feedback_id(session_id, batch["operationId"]),
                        sessionId=session_id,
                        type="system",
                        role="system",
                        status="done",
                        orderSeq=0,
                        source={"runtime": "platform", "event": "inline_comments"},
                        content=content,
                        contentHash=hashlib.sha256(
                            json.dumps(content, sort_keys=True).encode()
                        ).hexdigest(),
                    ),
                )
                if written.changed and self.publish:
                    await self.publish(
                        session_id,
                        {
                            "sessionId": session_id,
                            "nextSeq": written.item.updatedSeq,
                            "item": written.item.model_dump(mode="json"),
                        },
                    )
        writable = not session.archived and session.takeover
        return {
            "available": diff["available"] and writable,
            "deliveryAvailable": self.delivery_available and writable,
            "reason": diff["reason"] if writable else "会话不可写",
            "diff": diff,
            "batches": output,
        }
