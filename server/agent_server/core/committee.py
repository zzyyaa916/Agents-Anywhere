import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from agent_server.core.models import AttachmentRef
from agent_server.core.skills import SkillName


class Member(BaseModel):
    model_config = ConfigDict(extra="forbid")
    connectorId: str | None = None
    runtimeId: str = Field(min_length=1, max_length=128)
    activity: Literal["silent", "mentioned", "active"] = "mentioned"
    speakMode: Literal["silent", "mention_only", "active"] | None = None
    model: str | None = Field(default=None, min_length=1, max_length=256)
    effort: str | None = Field(default=None, min_length=1, max_length=64)

    @model_validator(mode="after")
    def speaking(self):
        if self.speakMode is not None:
            activity = (
                "mentioned" if self.speakMode == "mention_only" else self.speakMode
            )
            if "activity" in self.model_fields_set and self.activity != activity:
                raise ValueError("Conflicting speaking modes")
            self.activity = activity
        self.speakMode = (
            "mention_only" if self.activity == "mentioned" else self.activity
        )
        return self


class MemberPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    speakMode: Literal["silent", "mention_only", "active"] | None = None
    model: str | None = Field(default=None, min_length=1, max_length=256)
    effort: str | None = Field(default=None, min_length=1, max_length=64)

    @model_validator(mode="after")
    def valid(self):
        if not self.model_fields_set or (
            "speakMode" in self.model_fields_set and self.speakMode is None
        ):
            raise ValueError(
                "A non-null speaking mode or model configuration is required"
            )
        return self


def speaking_mode(member):
    return (
        member.get("speakMode")
        or {
            "mentioned": "mention_only",
            "active": "active",
            "silent": "silent",
        }[member["activity"]]
    )


def eligible_members(members, explicit):
    return [
        m["runtimeId"]
        for m in members
        if speaking_mode(m) != "silent"
        and (m["runtimeId"] in explicit if explicit else speaking_mode(m) == "active")
    ]


class Create(BaseModel):
    model_config = ConfigDict(extra="forbid")
    connectorId: str
    projectId: str | None = None
    skills: list[SkillName] = Field(default_factory=list, max_length=20)
    topic: str = Field(min_length=1, max_length=8000)
    members: list[Member] = Field(min_length=2, max_length=3)
    maxRounds: int = Field(default=2, ge=1, le=20)

    @model_validator(mode="after")
    def valid(self):
        if not self.topic.strip() or len({m.runtimeId for m in self.members}) != len(
            self.members
        ):
            raise ValueError("A topic and distinct runtime instances are required")
        return self


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operationId: str = Field(pattern=r"^[a-zA-Z0-9-]{8,80}$")
    content: str = Field(default="", max_length=8000)
    skills: list[SkillName] = Field(default_factory=list, max_length=20)
    attachments: list[AttachmentRef] = Field(default_factory=list, max_length=10)
    # Committee members are tool-less; these two fields change the real prompt
    # for the bounded round group. They are stored on the user message so a
    # reload keeps showing the mode the user chose.
    planMode: bool = False
    goal: str | None = Field(default=None, max_length=8000)

    @model_validator(mode="after")
    def has_payload(self):
        if not self.content.strip() and not self.attachments:
            raise ValueError("A message or at least one attachment is required")
        self.goal = (self.goal or "").strip() or None
        return self


def mentions(text, members):
    if re.search(r"@all\b", text, re.IGNORECASE):
        return [m["runtimeId"] for m in members]
    return [
        m["runtimeId"]
        for m in members
        if any(
            re.search(r"@" + re.escape(name) + r"(?![\w.-])", text, re.IGNORECASE)
            for name in {m["runtimeId"], m["name"]}
        )
    ]


def prompt(state, member):
    import json

    records = [
        {
            key: message[key]
            for key in ("sender", "mentions", "content", "group", "round")
            if key in message
        }
        for message in state["messages"]
    ]
    instruction = (
        "你是委员会成员 "
        + member["name"]
        + "（"
        + member["runtimeId"]
        + "）。只议事，不能调用工具。"
        "仅依据以下带署名委员会记录发言，不推测任何成员的其他会话。"
        '输出 JSON {"content":"观点","mentions":[],"agreements":[],"disagreements":[]}。mentions 使用成员 runtimeId。'
    )
    if state.get("planMode"):
        instruction += (
            "本轮用户选择了计划模式：给出可执行的分步计划、依赖与风险，"
            "不要声称已经执行、修改文件或调用工具。"
        )
    if state.get("goal"):
        instruction += "本轮用户目标：" + state["goal"] + "。"
    return instruction + "\n" + json.dumps(
        {
            "topic": state["topic"],
            "planMode": bool(state.get("planMode")),
            "goal": state.get("goal"),
            "members": [
                {k: m[k] for k in ("runtimeId", "runtime", "name", "activity")}
                for m in state["members"]
            ],
            "records": records,
        },
        ensure_ascii=False,
    )


def summary(state):
    rows = [m for m in state["messages"] if m["sender"] != "user"]
    views = {
        m["runtimeId"]: next(
            (r["content"] for r in reversed(rows) if r["sender"] == m["runtimeId"]),
            "尚未发言",
        )
        for m in state["members"]
    }
    declared = [
        set(
            next(
                (
                    r.get("agreements", [])
                    for r in reversed(rows)
                    if r["sender"] == m["runtimeId"]
                ),
                [],
            )
        )
        for m in state["members"]
    ]
    common = sorted(set.intersection(*declared)) if declared else []
    differences = [
        {"sender": m["sender"], "content": d}
        for m in rows
        for d in m.get("disagreements", [])
    ]
    return {
        "views": [
            {
                "sender": m["runtimeId"],
                "name": m["name"],
                "content": views[m["runtimeId"]],
            }
            for m in state["members"]
        ],
        "consensus": common,
        "disagreements": differences,
        "text": "各方观点\n"
        + "\n".join(m["name"] + "：" + views[m["runtimeId"]] for m in state["members"])
        + "\n共识\n"
        + ("\n".join(common) or "尚未形成全体确认的共识")
        + "\n分歧\n"
        + (
            "\n".join(d["sender"] + "：" + d["content"] for d in differences)
            or "未明确提出分歧，保留各方观点供用户判断"
        ),
    }


def cost_summary(state):
    rows = []
    for member in state["members"]:
        units = [
            u for u in state["usageLinks"] if u["runtimeId"] == member["runtimeId"]
        ]
        totals = {"inputTokens": 0, "outputTokens": 0}
        unknown = 0
        for unit in units:
            usage = unit.get("usage") or {}
            input_count = usage.get(
                "inputTokens", usage.get("input_tokens", usage.get("prompt_tokens"))
            )
            output_count = usage.get(
                "outputTokens",
                usage.get("output_tokens", usage.get("completion_tokens")),
            )
            if not all(
                isinstance(v, int) and not isinstance(v, bool) and v >= 0
                for v in (input_count, output_count)
            ):
                unknown += 1
                continue
            # Anthropic's cache read/write fields are separate from input_tokens.
            if (
                "cache_read_input_tokens" in usage
                or "cache_creation_input_tokens" in usage
            ):
                input_count += sum(
                    v
                    for v in (
                        usage.get("cache_read_input_tokens", 0),
                        usage.get("cache_creation_input_tokens", 0),
                    )
                    if isinstance(v, int) and v >= 0
                )
            totals["inputTokens"] += input_count
            totals["outputTokens"] += output_count
        rows.append(
            {
                "runtimeId": member["runtimeId"],
                "units": len(units),
                "unknownUnits": unknown,
                "knownTokens": totals,
                "inputTokens": None if unknown else totals["inputTokens"],
                "outputTokens": None if unknown else totals["outputTokens"],
                "cost": None,
            }
        )
    return {
        "committeeId": state["id"],
        "byMember": rows,
        "cost": None,
        "priceSource": "cost-stats dependency",
    }
