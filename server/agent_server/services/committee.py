import asyncio
import json
from uuid import uuid4

from agent_server.core.committee import (
    cost_summary,
    eligible_members,
    mentions,
    prompt,
    speaking_mode,
    summary,
)
from agent_server.core.utc import utc_now


class CommitteeService:
    def __init__(self, store, rpc):
        self.store, self.rpc = store, rpc

    async def members(self, connector, user_id):
        owned = await self.store.get_connector(connector)
        if owned.userId != user_id:
            raise KeyError(connector)
        return (await self.rpc.request(connector, "committee.members", {}, timeout=30))[
            "members"
        ]

    async def create(self, payload, user_id, *, identifier: str | None = None):
        if payload.projectId:
            project = await self.store.get_project(payload.projectId, user_id=user_id)
            if project.connectorId != payload.connectorId:
                raise ValueError("Discussion project and device must match")
        if "maxRounds" not in payload.model_fields_set and hasattr(self.store, "ai_preferences"):
            payload.maxRounds = (await self.store.ai_preferences(user_id))["committeeMaxRounds"]
        members = []
        by_device = {}
        for selected in payload.members:
            connector = selected.connectorId or payload.connectorId
            if connector not in by_device:
                by_device[connector] = await self.members(connector, user_id)
            available = by_device[connector]
            row = next(
                (
                    r
                    for r in available
                    if r["runtimeId"] == selected.runtimeId and r["available"]
                ),
                None,
            )
            if row is None:
                raise ValueError(
                    "所选成员未运行或不支持无工具讨论，请更新设备连接器并检查模型连接。"
                )
            members.append({**row, **selected.model_dump(), "connectorId": connector})
            await self.validate_selection(members[-1])
        state = payload.model_dump() | {
            "id": identifier or uuid4().hex,
            "userId": user_id,
            "members": members,
            "messages": [],
            "group": 0,
            "round": 0,
            "status": "finished",
            "usageLinks": [],
            "operations": [],
        }
        created_at = utc_now()
        state["createdAt"] = created_at
        state["lastActivityAt"] = created_at
        self.authorize(
            state,
            payload.topic,
            {"operationId": "creation-" + state["id"], "skills": payload.skills},
        )
        return await self.store.create_committee(state)

    async def validate_selection(self, member):
        """Normalize task selection IDs to discussion IDs and return the launch selection."""
        if member.get("model") is None and member.get("effort") is None:
            return {}
        result = await self.rpc.request(
            member["connectorId"],
            "runtime.modelCatalog",
            {"runtimeId": member["runtimeId"], "runtime": member["runtime"]},
            timeout=30,
        )
        models = result["catalog"]["models"]
        requested, effort = member.get("model"), member.get("effort")
        # A reasoning selection identifies both its parent model and its effort.
        matches = []
        for model in models:
            levels = model.get("reasoningItems", [])
            if requested and requested not in (model["id"], model.get("selectionId")):
                for level in levels:
                    if requested == level.get("selectionId"):
                        matches.append((model, level))
            elif requested or model.get("default"):
                matches.append((model, None))
        if len(matches) != 1:
            raise ValueError("所选模型不在成员当前可用列表中")
        model, level = matches[0]
        if model.get("metadata", {}).get("enabled") is False:
            raise ValueError("所选模型不在成员当前可用列表中")
        if effort and level is None:
            level = next((item for item in model.get("reasoningItems", [])
                          if item["id"] == effort), None)
        if (effort and (not level or level["id"] != effort)) or (
            level and level.get("metadata", {}).get("enabled") is False
        ):
            raise ValueError("所选思考强度不适用于当前模型")
        if requested:
            member["model"] = model["id"]
        if level:
            member["effort"] = level["id"]
        selection = (level or model).get("selectionId")
        return {"model": selection} if selection else {}

    async def configure_member(self, identifier, runtime_id, payload, user_id):
        state = await self.store.get_committee(identifier, user_id)
        member = next((m for m in state["members"] if m["runtimeId"] == runtime_id), None)
        if member is None:
            raise KeyError(runtime_id)
        updated = member | payload.model_dump(exclude_unset=True)
        updated["activity"] = "mentioned" if speaking_mode(updated) == "mention_only" else speaking_mode(updated)
        if payload.model_fields_set & {"model", "effort"}:
            await self.validate_selection(updated)
        return await self.store.patch_committee_member(identifier, runtime_id, user_id, updated, member)

    def authorize(self, state, text, operation, attachments=None):
        state["group"] += 1
        created_at = utc_now()
        plan_mode = bool(operation.get("planMode"))
        goal = (operation.get("goal") or "").strip() or None
        state.update(
            round=1,
            status="running",
            summary=None,
            delivery=None,
            nextMentions=[],
            planMode=plan_mode,
            goal=goal,
            lastActivityAt=created_at,
        )
        explicit = mentions(text, state["members"])
        state["explicitGroup"] = bool(explicit)
        state["explicitTargets"] = explicit
        state["currentSkills"] = operation.get("skills", [])
        state["queue"] = eligible_members(state["members"], explicit)
        state["messages"].append(
            {
                "sender": "user",
                "mentions": explicit,
                "content": text,
                "group": state["group"],
                "round": 0,
                "skills": state["currentSkills"],
                "attachments": attachments or [],
                "planMode": plan_mode,
                "goal": goal,
                "createdAt": created_at,
            }
        )
        state["operations"].append(operation["operationId"])

    async def _message_attachments(self, state, payload, user_id):
        attachments = []
        for reference in payload.attachments:
            saved = await self.store.get_committee_attachment(
                committee_id=state["id"], file_id=reference.fileId, user_id=user_id
            )
            attachments.append(
                {
                    "fileId": saved["file_id"],
                    "name": saved["name"],
                    "size": saved["size"],
                    "sha256": saved["sha256"],
                    "mediaType": saved["media_type"],
                    "createdAt": saved["created_at"],
                }
            )
        return attachments

    async def message(self, identifier, payload, user_id):
        state = await self.store.claim_committee(identifier, user_id)
        if state is None:
            raise ValueError("委员会不可访问或正在处理，请稍后重试")
        try:
            if payload.operationId in state["operations"]:
                return state
            if state["status"] == "running":
                raise ValueError("当前轮次组尚未结束，请结束后再授权新轮次组")
            attachments = await self._message_attachments(state, payload, user_id)
            self.authorize(
                state, payload.content, payload.model_dump(), attachments=attachments
            )
            return state
        finally:
            state["costSummary"] = cost_summary(state)
            await self.store.save_committee(state)

    async def conclude(self, identifier, user_id):
        state = await self.store.get_committee(identifier, user_id)
        if state["status"] == "finished" and state.get("summary"):
            return state
        claimed = await self.store.claim_committee(identifier, user_id)
        if claimed is None:
            raise ValueError("委员会正在处理本轮发言，请稍后重试结束")
        state = claimed
        try:
            state.update(
                status="finished",
                summary=summary(state),
                endedAt=utc_now(),
                lastActivityAt=utc_now(),
                delivery=None,
                queue=[],
                nextMentions=[],
            )
            return state
        finally:
            state["costSummary"] = cost_summary(state)
            await self.store.save_committee(state)

    async def step(self, identifier):
        state = await self.store.claim_committee(identifier)
        if state is None:
            return
        try:
            if state["status"] != "running":
                return
            if state.get("delivery") == "dispatching":
                state.update(status="result_unknown", summary=summary(state))
                if state["usageLinks"]:
                    state["usageLinks"][-1]["state"] = "result_unknown"
                return
            if not state["queue"]:
                targets = eligible_members(
                    state["members"], state.get("explicitTargets", [])
                )
                if state["explicitGroup"]:
                    targets = [m for m in targets if m in state["nextMentions"]]
                if hasattr(self.store, "ai_preferences"):
                    threshold = (await self.store.ai_preferences(state["userId"]))["committeeMaxRounds"]
                    if state["round"] >= threshold and targets:
                        state.update(status="decision_required", summary=summary(state))
                        return
                if state["round"] >= state["maxRounds"] or not targets:
                    state.update(status="finished", summary=summary(state))
                    return
                state.update(
                    round=state["round"] + 1,
                    queue=list(dict.fromkeys(targets)),
                    nextMentions=[],
                )
            identifier = state["queue"][0]
            member = next(m for m in state["members"] if m["runtimeId"] == identifier)
            if identifier not in eligible_members(
                state["members"], state.get("explicitTargets", [])
            ):
                state["queue"].pop(0)
                return
            state["usageLinks"].append(
                {
                    "committeeId": state["id"],
                    "group": state["group"],
                    "round": state["round"],
                    "runtimeId": identifier,
                    "role": "member",
                    "state": "dispatching",
                    "usage": None,
                    "cost": None,
                }
            )
            state["delivery"] = "dispatching"
            await self.store.save_committee(state, release=False)
            if identifier not in eligible_members(state["members"], state.get("explicitTargets", [])):
                state["usageLinks"].pop()
                state["queue"].pop(0)
                state["delivery"] = None
                return
            result = await self.rpc.request(
                member["connectorId"],
                "committee.turn",
                {
                    "runtimeId": identifier,
                    "runtime": member["runtime"],
                    "prompt": prompt(state, member),
                    "model": member.get("model"),
                    "effort": member.get("effort"),
                    "skills": state.get("currentSkills", []),
                },
                timeout=130,
            )
            raw = result["content"]
            try:
                speech = json.loads(raw)
            except ValueError:
                speech = {"content": raw}
            content = speech.get("content")
            if (
                not isinstance(content, str)
                or not content.strip()
                or len(content) > 32000
            ):
                raise ValueError("Invalid committee speech")
            if state.get("currentSkills"):
                content = "按 " + "、".join("/" + name for name in state["currentSkills"]) + " 处理：\n" + content
            tagged = mentions(content, state["members"])
            reported = speech.get("mentions", [])
            if isinstance(reported, list):
                tagged += [
                    m
                    for m in reported
                    if isinstance(m, str)
                    and m in {r["runtimeId"] for r in state["members"]}
                ]
            tagged = list(dict.fromkeys(tagged))

            def statements(key):
                value = speech.get(key, [])
                return (
                    [s[:2000] for s in value[:20] if isinstance(s, str)]
                    if isinstance(value, list)
                    else []
                )

            state["messages"].append(
                {
                    "sender": identifier,
                    "senderName": member.get("name") or identifier,
                    "senderRuntime": member.get("runtime") or identifier,
                    "mentions": tagged,
                    "content": content,
                    "group": state["group"],
                    "round": state["round"],
                    "agreements": statements("agreements"),
                    "disagreements": statements("disagreements"),
                    "skills": state.get("currentSkills", []),
                    "createdAt": utc_now(),
                }
            )
            state["lastActivityAt"] = state["messages"][-1]["createdAt"]
            state["usageLinks"][-1].update(
                state="completed", usage=result.get("usage", {})
            )
            if state.get("currentSkills"):
                await self.store.record_committee_skill_usage(state, member)
            state["queue"].pop(0)
            state["nextMentions"] += tagged
            state["delivery"] = None
        except Exception as error:  # noqa: BLE001 -- retain uncertain paid calls for user inspection
            if state.get("delivery") == "dispatching" and state["usageLinks"]:
                state["usageLinks"][-1]["state"] = "result_unknown"
            state.update(
                status="result_unknown",
                error=type(error).__name__,
                summary=summary(state),
            )
        finally:
            state["costSummary"] = cost_summary(state)
            await self.store.save_committee(state)


async def run_committees(factory):
    while True:
        try:
            svc = factory()
            for identifier in await svc.store.committee_ids():
                await svc.step(identifier)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 -- one failed committee must not stop the worker
            from loguru import logger

            logger.exception("committee worker failed")
        await asyncio.sleep(1)
