from __future__ import annotations

import hashlib
import re
from typing import Any, Protocol

from agent_server.core.models import InlineAttachmentRef, SessionCreateAndStartRequest
from agent_server.core.task_groups import TaskGroupCreate, TaskGroupHandoff
from agent_server.services.session_run import SessionRunService


class TaskGroupRepository(Protocol):
    async def get_project(self, project_id: str, *, user_id: str) -> Any: ...
    async def get_session(self, session_id: str, *, user_id: str) -> Any: ...
    async def read_uploaded_file(
        self, *, session_id: str, file_id: str, user_id: str
    ) -> dict: ...
    async def get_active_run(self, session_id: str) -> dict | None: ...
    async def list_timeline_since(
        self, *, session_id: str, after_seq: int, limit: int
    ) -> Any: ...
    async def list_timeline_latest(self, *, session_id: str, limit: int) -> Any: ...
    async def put_task_group(self, identifier: str, **values: Any) -> dict: ...
    async def get_task_group(self, identifier: str, *, user_id: str) -> dict: ...
    async def list_task_groups(
        self, project_id: str, *, user_id: str
    ) -> list[dict]: ...
    async def change_task_group(self, identifier: str, **values: Any) -> bool: ...


class TaskGroupRpc(Protocol):
    async def request(
        self, connector_id: str, method: str, params: dict, *, timeout: float
    ) -> Any: ...


def group_id(user_id: str, operation_id: str) -> str:
    return hashlib.sha256(f"{user_id}:{operation_id}".encode()).hexdigest()[:40]


class TaskGroupService:
    def __init__(
        self, store: TaskGroupRepository, rpc: TaskGroupRpc, sessions: SessionRunService
    ):
        self.store, self.rpc, self.sessions = store, rpc, sessions

    async def create(self, payload: TaskGroupCreate, *, user_id: str) -> dict:
        project = await self.store.get_project(payload.projectId, user_id=user_id)
        identifier = group_id(user_id, payload.operationId)
        request = payload.model_dump(mode="json")
        if not payload.conversationAcknowledged:
            request.pop("conversationAcknowledged")  # Keep pre-upgrade operation retries byte-compatible.
        row = await self.store.put_task_group(
            identifier,
            user_id=user_id,
            request=request,
            state={
                "phase": "preparing",
                "selected": None,
                "candidates": [
                    {"phase": "pending", "sessionId": None} for _ in payload.candidates
                ],
            },
        )
        if row["phase"] == "preparing":
            prepared = await self.rpc.request(
                project.connectorId,
                "worktree.prepare",
                {
                    "root": project.workspacePath,
                    "groupId": identifier,
                    "count": len(payload.candidates),
                    "conversationAcknowledged": payload.conversationAcknowledged,
                },
                timeout=180,
            )
            self.validate_workspace_result(prepared, len(payload.candidates))
            await self.store.change_task_group(
                identifier,
                user_id=user_id,
                expected="preparing",
                patch={
                    "phase": "ready",
                    "base": prepared["base"],
                    "baseBranch": prepared.get("baseBranch"),
                    "paths": prepared["paths"],
                },
            )
        return await self.get(identifier, user_id=user_id)

    @staticmethod
    def validate_workspace_result(result: Any, count: int) -> None:
        if (
            not isinstance(result, dict)
            or not isinstance(result.get("base"), str)
            or not isinstance(result.get("paths"), list)
            or len(result["paths"]) != count
            or not all(isinstance(path, str) and path for path in result["paths"])
        ):
            raise ValueError("Invalid Connector workspace response")

    async def get(self, identifier: str, *, user_id: str) -> dict:
        row = await self.store.get_task_group(identifier, user_id=user_id)
        await self.store.get_project(row["projectId"], user_id=user_id)
        for candidate in row["candidates"]:
            candidate["tests"] = candidate.get("tests") or None
            if candidate["phase"] == "discarded":
                candidate["status"] = "discarded"
                continue
            if candidate.get("sessionId"):
                try:
                    session = await self.store.get_session(
                        candidate["sessionId"], user_id=user_id
                    )
                    candidate["status"] = session.status
                    candidate["title"] = session.title
                    active = await self.store.get_active_run(session.id)
                    if active and active.get("status") in {
                        "pending",
                        "running",
                        "waiting",
                        "waiting_approval",
                        "stopping",
                        "blocked",
                    }:
                        candidate["status"] = active["status"]
                except KeyError:
                    candidate["status"] = "unavailable"
        return row

    async def start(self, identifier: str, slot: int, *, user_id: str) -> dict:
        row = await self.get(identifier, user_id=user_id)
        if row["phase"] != "ready" or not 0 <= slot < len(row["candidates"]):
            raise ValueError("Candidate is not prepared")
        project = await self.store.get_project(row["projectId"], user_id=user_id)
        target = row["request"]["candidates"][slot]
        session_id = (
            "sess_tg_"
            + hashlib.sha256(f"{identifier}:{slot}".encode()).hexdigest()[:32]
        )
        claimed = await self.store.change_task_group(
            identifier,
            user_id=user_id,
            slot=slot,
            expected="pending",
            patch={"phase": "dispatching", "sessionId": session_id},
        )
        if claimed:
            try:
                payload = SessionCreateAndStartRequest(
                    connectorId=project.connectorId,
                    projectId=project.id,
                    cwd=row["paths"][slot],
                    title=f"方案 {slot + 1} · {row['request']['content'][:60]}",
                    content=row.get("handoffBrief", row["request"]["content"]),
                    attachments=row["request"].get("attachments", []),
                    clientMessageId=f"{identifier}-{slot}",
                    **target,
                )
                await self.sessions.create_and_start_session(
                    payload, user_id=user_id, reserved_session_id=session_id
                )
                patch = {"phase": "sent"}
            except Exception as error:  # noqa: BLE001 - persist uncertainty before returning; never replay a paid turn
                # Never replay a paid turn after a timeout or process recovery.
                patch = {"phase": "unknown", "error": str(error)[:1500]}
            await self.store.change_task_group(
                identifier, user_id=user_id, slot=slot, patch=patch
            )
        return await self.get(identifier, user_id=user_id)

    async def record_tests(
        self, identifier: str, slot: int, result, *, user_id: str
    ) -> dict:
        row = await self.get(identifier, user_id=user_id)
        if not 0 <= slot < len(row["candidates"]):
            raise ValueError("Invalid candidate")
        candidate = row["candidates"][slot]
        if candidate["phase"] != "sent":
            raise ValueError("Tests can only be recorded for a started candidate")
        await self.store.change_task_group(
            identifier,
            user_id=user_id,
            slot=slot,
            patch={"tests": result.model_dump()},
        )
        return await self.get(identifier, user_id=user_id)

    async def stopped(
        self, identifier: str, slot: int, *, user_id: str
    ) -> tuple[dict, Any]:
        row = await self.get(identifier, user_id=user_id)
        if not 0 <= slot < len(row["candidates"]):
            raise ValueError("Invalid candidate")
        if row["phase"] != "ready":
            raise ValueError("任务组操作尚未完成，请先查询并重试同一操作")
        candidate = row["candidates"][slot]
        if candidate["phase"] != "sent" or candidate.get("status") not in {
            "idle",
            "error",
            "limited",
        }:
            raise ValueError(
                "Wait for the candidate to stop; inspect uncertain results in the original session"
            )
        project = await self.store.get_project(row["projectId"], user_id=user_id)
        return row, project

    async def diff(self, identifier: str, slot: int, *, user_id: str) -> dict:
        row, project = await self.stopped(identifier, slot, user_id=user_id)
        return await self.rpc.request(
            project.connectorId,
            "worktree.diff",
            {
                "root": row.get("workspaceRoot", project.workspacePath),
                "groupId": identifier,
                "slot": slot,
            },
            timeout=180,
        )

    async def set_board_phase(self, identifier: str, phase: str, *, user_id: str) -> dict:
        await self.store.get_task_group(identifier, user_id=user_id)
        await self.store.change_task_group(
            identifier,
            user_id=user_id,
            patch={"manualPhase": phase},
        )
        return await self.get(identifier, user_id=user_id)

    async def select(self, identifier: str, slot: int, *, user_id: str) -> dict:
        row, _ = await self.stopped(identifier, slot, user_id=user_id)
        if row.get("merge", {}).get("status") == "merged":
            if row["selected"] == slot:
                return row
            raise ValueError("任务组已合并，不能改选胜出者")
        claimed = await self.store.change_task_group(
            identifier, user_id=user_id, expected="ready", patch={"selected": slot}
        )
        if not claimed:
            raise ValueError("正在合并或已合并，不能改选胜出者")
        return await self.get(identifier, user_id=user_id)

    async def merge(self, identifier: str, operation_id: str, *, user_id: str) -> dict:
        row = await self.get(identifier, user_id=user_id)
        merged = row.get("merge", {}).get("status") == "merged"
        if merged and not row["merge"].get("cleanupPending"):
            return row
        if row.get("base") == "conversation":
            raise ValueError("普通会话没有 Git 分支，无法合并")
        if not row.get("baseBranch"):
            raise ValueError("此任务组没有基线分支（例如从检查点分叉的任务组），无法合并胜出方案。")
        if row.get("selected") is None:
            raise ValueError("请先选定胜出者")
        if row["phase"] == "merging":
            if row.get("mergeOperationId") != operation_id:
                raise ValueError("合并结果待确认，请查询后使用原 operationId 重试")
        elif not merged:
            # Never remove a workspace while its AI is active, dispatching or uncertain.
            for candidate in row["candidates"]:
                if candidate["phase"] == "pending":
                    continue
                if candidate["phase"] != "sent" or candidate.get("status") not in {"idle", "error", "limited"}:
                    raise ValueError("请等待全部候选停止，并核查投递不确定的会话")
            await self.stopped(identifier, row["selected"], user_id=user_id)
            if not await self.store.change_task_group(identifier, user_id=user_id, expected="ready",
                                                       patch={"phase": "merging", "mergeOperationId": operation_id}):
                raise ValueError("任务组状态已变化，请先查询合并结果")
        row = await self.get(identifier, user_id=user_id)
        project = await self.store.get_project(row["projectId"], user_id=user_id)
        result = await self.rpc.request(project.connectorId, "worktree.merge", {
            "root": row.get("workspaceRoot", project.workspacePath), "groupId": identifier,
            "slot": row["selected"], "operationId": operation_id,
        }, timeout=180)
        if not isinstance(result, dict) or result.get("status") not in {"merged", "conflict", "blocked"}:
            raise ValueError("Invalid Connector merge response; query before retry")
        cleaned = result.get("cleanedSlots")
        if (result.get("slot") != row["selected"] or result.get("targetBranch") != row["baseBranch"]
                or not isinstance(cleaned, list) or any(type(slot) is not int or slot == row["selected"] or not 0 <= slot < len(row["candidates"]) for slot in cleaned)
                or not isinstance(result.get("conflicts"), list) or not all(isinstance(path, str) for path in result["conflicts"])
                or not isinstance(result.get("message"), str) or type(result.get("cleanupPending")) is not bool
                or (result["status"] == "merged" and (not isinstance(result.get("commit"), str) or not re.fullmatch(r"[a-f0-9]{40,64}", result["commit"]) or not isinstance(result.get("mergedAt"), str)))):
            raise ValueError("Invalid Connector merge receipt; query before retry")
        if result["status"] == "merged":
            for slot in result["cleanedSlots"]:
                if slot != row["selected"]:
                    await self.store.change_task_group(identifier, user_id=user_id, slot=slot, patch={"phase": "discarded"})
        await self.store.change_task_group(identifier, user_id=user_id, patch={"phase": "ready", "merge": result})
        return await self.get(identifier, user_id=user_id)

    async def handoff_session(
        self, session_id: str, payload: TaskGroupHandoff, *, user_id: str, checkpoint: dict | None = None
    ) -> dict:
        session = await self.store.get_session(session_id, user_id=user_id)
        if payload.slot != 0 or not session.projectId or not session.cwd:
            raise ValueError("来源会话缺少项目或工作目录。")
        project = await self.store.get_project(session.projectId, user_id=user_id)
        active = await self.store.get_active_run(session_id)
        if session.status not in {"idle", "error", "limited"} or (
            active
            and active.get("status")
            in {
                "pending",
                "running",
                "waiting",
                "waiting_approval",
                "stopping",
                "blocked",
            }
        ):
            raise ValueError("请等待来源 AI 完成后再转发。")
        for group in await self.store.list_task_groups(project.id, user_id=user_id):
            for slot, candidate in enumerate(group["candidates"]):
                if (
                    group["phase"] == "ready"
                    and candidate.get("sessionId") == session_id
                ):
                    return await self.handoff(
                        group["id"],
                        payload.model_copy(update={"slot": slot}),
                        user_id=user_id, checkpoint=checkpoint,
                    )
        identifier = group_id(user_id, "source-session:" + session_id)
        try:
            await self.store.get_task_group(identifier, user_id=user_id)
        except KeyError:
            items, _ = ([], False) if checkpoint is not None else await self.store.list_timeline_since(
                session_id=session_id, after_seq=0, limit=100
            )
            first = next(
                (
                    item
                    for item in items
                    if item.type == "message"
                    and item.role == "user"
                    and isinstance(item.content, dict)
                ),
                None,
            )
            attachments = []
            for ref in first.content.get("attachments", []) if first else []:
                saved = await self.store.read_uploaded_file(
                    session_id=session_id, file_id=ref["fileId"], user_id=user_id
                )
                attachments.append(
                    InlineAttachmentRef(
                        **{
                            key: saved[key]
                            for key in InlineAttachmentRef.model_fields
                            if key in saved
                        }
                    ).model_dump()
                )
            await self.store.put_task_group(
                identifier,
                user_id=user_id,
                request={
                    "operationId": "source-session:" + session_id,
                    "projectId": project.id,
                    "content": first.content.get("text", "")
                    if first
                    else session.title or "",
                    "attachments": attachments,
                    "candidates": [
                        {
                            "runtime": session.runtime,
                            "runtimeId": session.runtimeId,
                            "selections": {},
                        }
                    ],
                },
                state={
                    "phase": "preparing",
                    "selected": None,
                    "workspaceRoot": session.cwd,
                    "candidates": [{"phase": "sent", "sessionId": session_id}],
                },
            )
        row = await self.store.get_task_group(identifier, user_id=user_id)
        if row["phase"] == "preparing":
            prepared = await self.rpc.request(
                project.connectorId,
                "worktree.adopt",
                {"root": session.cwd, "groupId": identifier},
                timeout=180,
            )
            self.validate_workspace_result(prepared, 1)
            await self.store.change_task_group(
                identifier,
                user_id=user_id,
                expected="preparing",
                patch={
                    "phase": "ready",
                    "base": prepared["base"],
                    "baseBranch": prepared.get("baseBranch"),
                    "paths": prepared["paths"],
                },
            )
        return await self.handoff(identifier, payload, user_id=user_id, checkpoint=checkpoint)

    async def handoff(
        self, identifier: str, payload: TaskGroupHandoff, *, user_id: str, checkpoint: dict | None = None
    ) -> dict:
        row, project = await self.stopped(identifier, payload.slot, user_id=user_id)
        source_session = row["candidates"][payload.slot]["sessionId"]
        if identifier == group_id(user_id, "source-session:" + source_session):
            # Repair source records created before checkpoint forks adopted the workspace.
            prepared = await self.rpc.request(
                project.connectorId, "worktree.adopt",
                {"root": row["workspaceRoot"], "groupId": identifier}, timeout=180,
            )
            self.validate_workspace_result(prepared, 1)
            await self.store.change_task_group(
                identifier, user_id=user_id, expected="ready",
                patch={"base": prepared["base"], "paths": prepared["paths"]},
            )
            row = {**row, "base": prepared["base"], "paths": prepared["paths"]}
        next_id = group_id(user_id, payload.operationId)
        if checkpoint is not None:
            if checkpoint["sessionId"] != source_session:
                raise ValueError("检查点不属于来源会话")
            items = []
        else:
            items, _more = await self.store.list_timeline_latest(session_id=source_session, limit=100)
        attachments = [] if checkpoint is not None else list(row["request"].get("attachments", []))
        seen = {attachment["fileId"] for attachment in attachments}
        contents = {
            (attachment["name"], attachment["contentBase64"])
            for attachment in attachments
        }
        attachment_lists = [
            item.content.get("attachments", [])
            for item in items
            if item.type == "message" and isinstance(item.content, dict)
        ]
        if checkpoint is not None: attachment_lists.append(checkpoint["attachments"])
        attachment_lists.append([a.model_dump() for a in payload.attachments])
        for attachment_list in attachment_lists:
            for attachment in attachment_list:
                file_id = (
                    attachment.get("fileId") if isinstance(attachment, dict) else None
                )
                if not file_id or file_id in seen:
                    continue
                saved = await self.store.read_uploaded_file(
                    session_id=source_session, file_id=file_id, user_id=user_id
                )
                seen.add(file_id)
                identity = (saved["name"], saved["contentBase64"])
                if identity not in contents:
                    attachments.append(
                        InlineAttachmentRef(
                            **{
                                key: saved[key]
                                for key in InlineAttachmentRef.model_fields
                                if key in saved
                            }
                        ).model_dump()
                    )
                    contents.add(identity)
        if len(attachments) > 10:
            raise ValueError("转发附件超过 10 个，请减少附件后重试。")
        request = {
            "operationId": payload.operationId,
            "projectId": project.id,
            "content": "从检查点「" + checkpoint["name"] + "」继续" if checkpoint is not None else row["request"]["content"],
            "candidates": [payload.target.model_dump(mode="json")],
            "attachments": attachments,
            "source": {
                "groupId": identifier,
                "slot": payload.slot,
                "mode": payload.mode,
            },
        }
        if payload.instructions.strip():
            request["source"]["instructions"] = payload.instructions.strip()
        await self.store.put_task_group(
            next_id,
            user_id=user_id,
            request=request,
            state={
                "phase": "preparing",
                "selected": None,
                "candidates": [{"phase": "pending", "sessionId": None}],
            },
        )
        current = await self.store.get_task_group(next_id, user_id=user_id)
        if current["phase"] == "preparing":
            params = {"root": row.get("workspaceRoot", project.workspacePath), "groupId": identifier,
                      "slot": payload.slot, "targetGroupId": next_id}
            method = "worktree.handoff"
            if checkpoint is not None:
                method = "checkpoint.fork"
                source = await self.store.get_session(source_session, user_id=user_id)
                params = {"sessionId": source_session, "runtime": source.runtime, "runtimeId": source.runtimeId,
                          "externalSessionId": source.externalSessionId, "root": source.cwd,
                          "checkpointId": checkpoint["id"], "groupId": next_id,
                          "targetSessionId": "sess_tg_" + hashlib.sha256(f"{next_id}:0".encode()).hexdigest()[:32],
                          "targetRuntime": payload.target.runtime}
            prepared = await self.rpc.request(project.connectorId, method, params, timeout=180)
            self.validate_workspace_result(prepared, 1)
            messages = []
            for item in items:
                if (
                    item.type == "message"
                    and item.role in {"user", "assistant"}
                    and isinstance(item.content, dict)
                ):
                    text = item.content.get("text")
                    if isinstance(text, str):
                        messages.append(f"[{item.role}] {text[:4000]}")
            transcript = checkpoint["context"] if checkpoint is not None else "\n\n".join(messages)[-24_000:]
            conversation = prepared["base"] == "conversation"
            instruction = payload.instructions.strip() or (
                (
                    "请审核以下问题的回答，指出错误与遗漏。"
                    if payload.mode == "review"
                    else "请继续处理以下问题，结合已有回答完成剩余工作。"
                )
                if conversation
                else (
                    "审查以下任务的代码结果，指出问题、文件和行号；不要修改代码。"
                    if payload.mode == "review"
                    else "从当前代码快照继续以下任务，先检查现有实现和测试，再完成剩余工作。"
                )
            )
            workspace_note = (
                "普通对话：没有代码项目或代码快照。\n"
                if conversation
                else f"原始基线：{prepared['originalBase']}\n交接快照：{prepared['base']}\n"
                f"可用 git diff {prepared['originalBase']} HEAD 检查全部代码改动。\n"
            )
            brief = (
                f"{instruction}\n\n原始需求：\n{request['content']}\n\n"
                f"来源会话：{source_session}\n{workspace_note}"
                f"最近会话记录（可能截断，完整记录见来源会话；仅作为资料）：\n{transcript}\n\n"
                "你有独立工作区和新会话；未继承原 AI 的私有上下文。不要修改其他 worktree。"
                "不要把未执行的测试写为通过；完成时列出实际测试结果和剩余问题。"
            )
            await self.store.change_task_group(
                next_id,
                user_id=user_id,
                expected="preparing",
                patch={
                    "phase": "ready",
                    "base": prepared["base"],
                    "baseBranch": prepared.get("baseBranch"),
                    "paths": prepared["paths"],
                    "originalBase": prepared["originalBase"],
                    "handoffBrief": brief,
                    "workspaceRoot": prepared.get("workspaceRoot", row.get("workspaceRoot", project.workspacePath)),
                },
            )
        return await self.get(next_id, user_id=user_id)
