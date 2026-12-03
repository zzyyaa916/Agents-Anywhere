import asyncio
import json
from uuid import uuid4

from agent_server.core.committee import cost_summary, mentions, prompt, summary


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
            members.append(
                {**row, "connectorId": connector, "activity": selected.activity}
            )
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
            {"operationId": "creation-" + state["id"]},
            targets=mentions(payload.topic, members)
            or [m["runtimeId"] for m in members if m["activity"] != "silent"],
        )
        await self.store.create_committee(state)
        return state

    def authorize(self, state, text, operation, targets=None):
        state["group"] += 1
        state.update(
            round=1, status="running", summary=None, delivery=None, nextMentions=[]
        )
        explicit = mentions(text, state["members"])
        state["explicitGroup"] = bool(explicit)
        state["queue"] = (
            targets
            if targets is not None
            else explicit
            or [m["runtimeId"] for m in state["members"] if m["activity"] == "active"]
        )
        state["messages"].append(
            {
                "sender": "user",
                "mentions": targets if targets is not None else explicit,
                "content": text,
                "group": state["group"],
                "round": 0,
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
                targets = list(state["nextMentions"])
                if targets or not state["explicitGroup"]:
                    targets += [
                        m["runtimeId"]
                        for m in state["members"]
                        if m["activity"] == "active"
                    ]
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
            result = await self.rpc.request(
                member["connectorId"],
                "committee.turn",
                {
                    "runtimeId": identifier,
                    "runtime": member["runtime"],
                    "prompt": prompt(state, member),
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
                }
            )
            state["usageLinks"][-1].update(
                state="completed", usage=result.get("usage", {})
            )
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
