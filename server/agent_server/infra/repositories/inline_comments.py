from __future__ import annotations

import json

from sqlalchemy import cast, select, text, update
from sqlalchemy.dialects.postgresql import JSONB, insert

from agent_server.core.inline_comments import feedback_digest, feedback_id
from agent_server.infra.db.engine import read_connection
from agent_server.infra.db.schema import (
    inline_comment_batches,
    sessions,
    timeline_items,
)


class InlineCommentRepositoryMixin:
    async def list_inline_batches(self, session_id):
        async with read_connection(self._engine) as conn:
            rows = (
                (
                    await conn.execute(
                        select(inline_comment_batches.c.payload)
                        .where(inline_comment_batches.c.session_id == session_id)
                        .order_by(inline_comment_batches.c.id)
                    )
                )
                .scalars()
                .all()
            )
        return [json.loads(row) for row in rows]

    async def put_inline_batch(self, session_id, request, batch):
        async with self._engine.begin() as conn:
            # Serialize first inserts too: comment IDs may not be reused across operations.
            await conn.execute(
                select(sessions.c.id)
                .where(sessions.c.id == session_id)
                .with_for_update()
            )
            rows = (
                (
                    await conn.execute(
                        select(inline_comment_batches).where(
                            inline_comment_batches.c.session_id == session_id
                        )
                    )
                )
                .mappings()
                .all()
            )
            for row in rows:
                previous = json.loads(row["payload"])
                if previous["operationId"] == request["operationId"]:
                    if json.loads(row["request_json"]) != request:
                        raise ValueError(
                            "Operation identity already used for different comments"
                        )
                    return previous
                if {c["id"] for c in previous["comments"]} & {
                    c["id"] for c in request["comments"]
                }:
                    raise ValueError(
                        "Comment already belongs to another batch; retry the original operation"
                    )
            await conn.execute(
                insert(inline_comment_batches).values(
                    id=feedback_id(session_id, request["operationId"]),
                    session_id=session_id,
                    request_json=json.dumps(request),
                    payload=json.dumps(batch),
                )
            )
        return batch

    async def mark_inline_responded(self, session_id, operation_id, response):
        identifier = feedback_id(session_id, operation_id)
        async with self._engine.begin() as conn:
            raw = await conn.scalar(
                select(inline_comment_batches.c.payload)
                .where(
                    inline_comment_batches.c.id == identifier,
                    inline_comment_batches.c.session_id == session_id,
                )
                .with_for_update()
            )
            saved = json.loads(raw)
            saved.setdefault("terminalResponseItemId", response)
            saved["comments"] = [{**c, "expired": False} for c in saved["comments"]]
            await conn.execute(
                update(inline_comment_batches)
                .where(
                    inline_comment_batches.c.id == identifier,
                )
                .values(payload=json.dumps(saved))
            )
            return saved

    async def inline_receipt(self, session_id, batch):
        if batch.get("terminalResponseItemId"):
            return "sent", batch["terminalResponseItemId"]
        identifier = feedback_id(session_id, batch["operationId"])
        async with read_connection(self._engine) as conn:
            if not await conn.scalar(text("SELECT to_regclass('review_feedback')")):
                return "unavailable", None
            row = (
                (
                    await conn.execute(
                        text(
                            "SELECT digest,status FROM review_feedback WHERE id=:id AND session_id=:session"
                        ),
                        {"id": identifier, "session": session_id},
                    )
                )
                .mappings()
                .first()
            )
            if row is None:
                return "prepared", None
            if row["digest"] != feedback_digest(batch["feedback"]["content"]):
                raise ValueError("Feedback receipt content mismatch")
            response = None
            if row["status"] == "sent":
                payload = cast(timeline_items.c.payload_json, JSONB)
                echo = await conn.scalar(
                    select(timeline_items.c.order_seq)
                    .where(
                        timeline_items.c.session_id == session_id,
                        timeline_items.c.role == "user",
                        payload["source"]["clientMessageId"].astext == identifier,
                    )
                    .order_by(timeline_items.c.order_seq)
                    .limit(1)
                )
                if echo is not None:
                    following = (
                        (
                            await conn.execute(
                                select(
                                    timeline_items.c.id,
                                    timeline_items.c.role,
                                    timeline_items.c.status,
                                )
                                .where(
                                    timeline_items.c.session_id == session_id,
                                    timeline_items.c.order_seq > echo,
                                    timeline_items.c.type == "message",
                                    timeline_items.c.role.in_(["user", "assistant"]),
                                )
                                .order_by(timeline_items.c.order_seq)
                                .limit(1)
                            )
                        )
                        .mappings()
                        .first()
                    )
                    if (
                        following
                        and following["role"] == "assistant"
                        and following["status"] == "done"
                    ):
                        response = following["id"]
            return row["status"], response

    async def inline_base(self, session, user_id):
        from agent_server.infra.db.schema import task_groups
        from agent_server.infra.repositories.projects import _clean_workspace_path

        async with read_connection(self._engine) as conn:
            rows = (
                (
                    await conn.execute(
                        select(task_groups.c.state_json).where(
                            task_groups.c.user_id == user_id,
                            task_groups.c.project_id == session.projectId,
                            cast(task_groups.c.state_json, JSONB)[
                                "candidates"
                            ].contains([{"sessionId": session.id}]),
                        )
                    )
                )
                .scalars()
                .all()
            )
        for value in rows:
            state = json.loads(value)
            for slot, candidate in enumerate(state.get("candidates", [])):
                if candidate.get("sessionId") == session.id:
                    if (
                        slot >= len(state.get("paths", []))
                        or _clean_workspace_path(state["paths"][slot], None)[1]
                        != _clean_workspace_path(session.cwd, None)[1]
                    ):
                        raise ValueError("Candidate workspace identity mismatch")
                    return state.get("base")
        return None
