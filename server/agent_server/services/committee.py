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

    async def create(self, payload, user_id):
        if payload.projectId:
            project = await self.store.get_project(payload.projectId, user_id=user_id)
            if project.connectorId != payload.connectorId:
                raise ValueError("Discussion project and device must match")
        if "maxRounds" not in payload.model_fields_set and hasattr(self.store, "ai_preferences"):
            payload.maxRounds = (await self.store.ai_preferences(user_id))["committeeMaxRounds"]
        members = []
        for selected in payload.members:
            connector = selected.connectorId or payload.connectorId
            available = await self.members(connector, user_id)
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
                    "所选成员不存在、未运行或未配置可用的无工具模型连接；仅原生 OAuth 成员暂不可参加委员会，请配置模型连接后重试。"
                )
            members.append({**row, **selected.model_dump(), "connectorId": connector})
            await self.validate_selection(members[-1])
        state = payload.model_dump() | {
            "id": uuid4().hex,
            "userId": user_id,
            "members": members,
            "messages": [],
            "group": 0,
            "round": 0,
            "status": "finished",
            "usageLinks": [],
            "operations": [],
        }
        self.authorize(
            state,
            payload.topic,
            {"operationId": "creation-" + state["id"], "skills": payload.skills},
        )
        await self.store.create_committee(state)
        return state

    async def validate_selection(self, member):
        if member.get("model") is None and member.get("effort") is None:
            return
        result = await self.rpc.request(
            member["connectorId"],
            "runtime.modelCatalog",
            {"runtimeId": member["runtimeId"], "runtime": member["runtime"]},
            timeout=30,
        )
        models = result["catalog"]["models"]
        model = next(
            (
                m
                for m in models
                if (
                    m["id"] == member["model"]
                    if member.get("model")
                    else m.get("default")
                )
            ),
            None,
        )
        if model is None or model.get("metadata", {}).get("enabled") is False:
            raise ValueError("所选模型不在成员当前可用列表中")
        if member.get("effort") and not any(
            e["id"] == member["effort"]
            and e.get("metadata", {}).get("enabled") is not False
            for e in model.get("reasoningItems", [])
        ):
            raise ValueError("所选思考强度不适用于当前模型")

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

    def authorize(self, state, text, operation):
        state["group"] += 1
        state.update(
            round=1, status="running", summary=None, delivery=None, nextMentions=[]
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
            }
        )
        state["operations"].append(operation["operationId"])

    async def message(self, identifier, payload, user_id):
        state = await self.store.claim_committee(identifier, user_id)
        if state is None:
            raise ValueError("委员会不可访问或正在处理，请稍后重试")
        try:
            if payload.operationId in state["operations"]:
                return state
            if state["status"] == "running":
                raise ValueError("当前轮次组尚未结束，请结束后再授权新轮次组")
            self.authorize(state, payload.content, payload.model_dump())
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
                    "mentions": tagged,
                    "content": content,
                    "group": state["group"],
                    "round": state["round"],
                    "agreements": statements("agreements"),
                    "disagreements": statements("disagreements"),
                    "skills": state.get("currentSkills", []),
                }
            )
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
