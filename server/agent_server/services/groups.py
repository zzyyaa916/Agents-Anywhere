from __future__ import annotations

import asyncio
import hashlib
from typing import Any

from agent_server.core.committee import Create
from agent_server.core.task_groups import CandidateTarget, TaskGroupCreate
from agent_server.services.committee import CommitteeService
from agent_server.services.task_groups import TaskGroupService


class GroupLinkService:
    """Resolve and lazily create the two faces of one logical group."""

    def __init__(self, store, rpc, sessions):
        self.store = store
        self.committees = CommitteeService(store, rpc)
        self.tasks = TaskGroupService(store, rpc, sessions)

    async def list_groups(self, user_id: str) -> list[dict[str, Any]]:
        committee_rows, task_rows, links, deleted = await asyncio.gather(
            self.store.list_committees(user_id),
            self.store.board_task_groups(user_id=user_id),
            self.store.list_group_links(user_id=user_id),
            self.store.deleted_faces(user_id),
        )
        committees = {row["id"]: row for row in committee_rows}
        task_groups = {row["id"]: row for row in task_rows}
        entries: list[dict[str, Any]] = []
        linked_committees: set[str] = set()
        linked_tasks: set[str] = set()
        for link in links:
            committee = committees.get(link["committee_id"])
            task_group = task_groups.get(link["task_group_id"])
            if committee is None or task_group is None:
                continue
            linked_committees.add(committee["id"])
            linked_tasks.add(task_group["id"])
            entries.append(self._entry(committee, task_group, key=f"g:{committee['id']}"))
        for identifier, committee in committees.items():
            if identifier not in linked_committees:
                entries.append(self._entry(committee, None, key=f"c:{identifier}"))
        for identifier, task_group in task_groups.items():
            if identifier not in linked_tasks:
                entries.append(self._entry(None, task_group, key=f"t:{identifier}"))
        return [entry for entry in entries if not self._faces(entry) & deleted]

    @staticmethod
    def _faces(entry):
        return {
            prefix + entry[field]
            for prefix, field in (("c:", "committeeId"), ("t:", "taskGroupId"))
            if entry[field]
        }

    async def delete_group(self, identifier: str, *, user_id: str):
        entry = await self.resolve(identifier, user_id=user_id)
        await self.store.mark_group_deleted(user_id, self._faces(entry))
        return {"deleted": True}

    @staticmethod
    def _activity(committee: dict | None, task_group: dict | None) -> str | None:
        values = []
        if committee:
            values.extend(
                message.get("createdAt") for message in committee.get("messages", [])
            )
            values.extend((committee.get("lastActivityAt"), committee.get("createdAt")))
        if task_group:
            values.extend((task_group.get("lastActivityAt"), task_group.get("createdAt")))
        stamps = [value for value in values if isinstance(value, str) and value]
        return max(stamps) if stamps else None

    def _entry(self, committee, task_group, *, key) -> dict[str, Any]:
        return {
            "key": key,
            "committeeId": committee["id"] if committee else None,
            "taskGroupId": task_group["id"] if task_group else None,
            "projectId": (committee or {}).get("projectId")
            or (task_group or {}).get("projectId"),
            "name": (committee or {}).get("topic")
            or (task_group or {}).get("request", {}).get("content", ""),
            "lastActivityAt": self._activity(committee, task_group),
            "committee": committee,
            "taskGroup": task_group,
        }

    async def resolve(self, identifier: str, *, user_id: str) -> dict[str, Any]:
        kind, _, raw = identifier.partition(":")
        if kind not in {"g", "c", "t"} or not raw:
            kind, raw = "", identifier
        committee = None
        task_group = None
        if kind in {"", "g", "c"}:
            try:
                committee = await self.store.get_committee(raw, user_id)
            except KeyError:
                committee = None
        if kind in {"", "t"} or (kind in {"g", "c"} and committee is None):
            try:
                task_group = await self.store.get_task_group(raw, user_id=user_id)
            except KeyError:
                task_group = None
        if committee is None and task_group is None:
            raise KeyError(identifier)
        if committee is not None and task_group is None:
            link = await self.store.get_group_link_by_committee(
                committee["id"], user_id=user_id
            )
            if link:
                try:
                    task_group = await self.store.get_task_group(
                        link["task_group_id"], user_id=user_id
                    )
                except KeyError:
                    task_group = None
        if task_group is not None and committee is None:
            link = await self.store.get_group_link_by_task_group(
                task_group["id"], user_id=user_id
            )
            if link:
                try:
                    committee = await self.store.get_committee(
                        link["committee_id"], user_id
                    )
                except KeyError:
                    committee = None
        key = (
            f"g:{committee['id']}"
            if committee and task_group
            else f"c:{committee['id']}"
            if committee
            else f"t:{task_group['id']}"
        )
        entry = self._entry(committee, task_group, key=key)
        if self._faces(entry) & await self.store.deleted_faces(user_id):
            raise KeyError(identifier)
        return entry

    async def ensure_committee(self, task_group_id: str, *, user_id: str) -> dict:
        task_group = await self.store.get_task_group(task_group_id, user_id=user_id)
        link = await self.store.get_group_link_by_task_group(
            task_group_id, user_id=user_id
        )
        if link:
            try:
                return await self.store.get_committee(link["committee_id"], user_id)
            except KeyError:
                pass
        request = task_group["request"]
        candidates = request.get("candidates", [])
        if len(candidates) < 2:
            raise ValueError(
                "这个任务组只有 1 个 AI，无法创建讨论组；讨论至少需要 2 个成员。"
            )
        if len(candidates) > 3:
            raise ValueError("这个任务组超过 3 个 AI，无法创建讨论组。")
        project = await self.store.get_project(
            task_group["projectId"], user_id=user_id
        )
        topic = (request.get("content") or "").strip()
        if not topic:
            raise ValueError("这个任务组没有可用的任务描述，无法创建讨论组。")
        members = []
        for candidate in candidates:
            selections = candidate.get("selections") or {}
            member: dict[str, Any] = {"runtimeId": candidate["runtimeId"]}
            if selections.get("model"):
                member["model"] = selections["model"]
            if selections.get("effort"):
                member["effort"] = selections["effort"]
            members.append(member)
        payload = Create(
            connectorId=project.connectorId,
            projectId=project.id,
            topic=topic[:8000],
            members=members,
        )
        committee_id = "cmt_" + hashlib.sha256(
            f"{user_id}:tg:{task_group_id}".encode()
        ).hexdigest()[:32]
        committee = await self.committees.create(
            payload, user_id, identifier=committee_id
        )
        await self.store.link_group(
            user_id=user_id,
            committee_id=committee["id"],
            task_group_id=task_group_id,
        )
        return committee

    async def ensure_task_group(self, committee_id: str, *, user_id: str) -> dict:
        committee = await self.store.get_committee(committee_id, user_id)
        link = await self.store.get_group_link_by_committee(
            committee_id, user_id=user_id
        )
        if link:
            try:
                return await self.store.get_task_group(
                    link["task_group_id"], user_id=user_id
                )
            except KeyError:
                pass
        project_id = committee.get("projectId")
        if not project_id:
            raise ValueError(
                "这个讨论没有关联项目，无法创建 worktree；请把讨论建在项目里后重试。"
            )
        project = await self.store.get_project(project_id, user_id=user_id)
        members = committee.get("members", [])
        if not members:
            raise ValueError("这个讨论没有成员，无法创建任务组。")
        candidates = []
        for member in members[:3]:
            selections = await self.committees.validate_selection(
                {"connectorId": project.connectorId, **member}
            )
            if (member.get("model") or member.get("effort")) and not selections:
                raise ValueError("设备没有返回可用于启动任务的模型标识，请刷新模型后重试。")
            candidates.append(
                CandidateTarget(
                    runtime=member["runtime"],
                    runtimeId=member["runtimeId"],
                    selections=selections,
                )
            )
        summary_text = (committee.get("summary") or {}).get("text") or ""
        content = summary_text.strip() or (committee.get("topic") or "").strip()
        if not content:
            raise ValueError("这个讨论没有可用于工作的内容。")
        payload = TaskGroupCreate(
            operationId="committee-" + committee_id,
            projectId=project.id,
            content=content[:32000],
            candidates=candidates,
        )
        task_group = await self.tasks.create(payload, user_id=user_id)
        await self.store.link_group(
            user_id=user_id,
            committee_id=committee_id,
            task_group_id=task_group["id"],
        )
        return await self.tasks.get(task_group["id"], user_id=user_id)

    async def link_existing(
        self, *, user_id: str, committee_id: str, task_group_id: str
    ) -> dict:
        await self.store.get_committee(committee_id, user_id)
        await self.store.get_task_group(task_group_id, user_id=user_id)
        return await self.store.link_group(
            user_id=user_id,
            committee_id=committee_id,
            task_group_id=task_group_id,
        )
