from __future__ import annotations

import hashlib
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from agent_server.core.skills import SkillName

MAX_WAIT_SECONDS = 24 * 3600
ACTIVE = {"waiting", "claimed"}

# Registered by server code, never selected by a client or inferred from error text.
# An additional provider verifies current quota on the original native thread.
QuotaVerifier = Callable[[Any, Any, dict], Awaitable[bool]]


@dataclass(frozen=True)
class ResumePolicy:
    proof: Literal["codex_login", "claude_usage", "dsh_balance"] | QuotaVerifier
    poll_seconds: int = 300
    max_wait: int = 8 * MAX_WAIT_SECONDS

    @property
    def kind(self) -> Literal["quota", "balance"]:
        return "balance" if self.proof == "dsh_balance" else "quota"


RESUME_POLICIES = {
    "codex": ResumePolicy("codex_login", poll_seconds=60),
    "claude": ResumePolicy("claude_usage"),
    "dsh": ResumePolicy("dsh_balance", max_wait=MAX_WAIT_SECONDS),
}


def wait_seconds(runtime):
    policy = RESUME_POLICIES.get(runtime)
    return policy.max_wait if policy else 0


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    enabled: bool


class Queued(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,160}$")
    content: str = Field(max_length=32000)
    skills: list[SkillName] = Field(default_factory=list, max_length=20)
    attachments: list[dict[str, str]] = Field(default_factory=list, max_length=10)

    def message(self):
        from agent_server.core.models import MessageCreateRequest

        return MessageCreateRequest(
            content=self.content, skills=self.skills, attachments=self.attachments, clientMessageId=self.id
        )


class QueueSync(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    origin: str = Field(pattern=r"^[A-Za-z0-9_-]{8,80}$")
    revision: int = Field(ge=0)
    items: list[Queued] = Field(max_length=100)


def fingerprint(value):
    def normalize(item):
        if isinstance(item, dict):
            return {k: normalize(v) for k, v in item.items() if not (k == "skills" and v == [])}
        if isinstance(item, (list, tuple)):
            return [normalize(v) for v in item]
        return item

    return hashlib.sha256(
        json.dumps(normalize(value), sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def interruption(
    runtime: str, metadata: dict, error: dict | None
) -> Literal["quota", "balance"] | None:
    policy = RESUME_POLICIES.get(runtime)
    if not policy:
        return None
    if policy.kind == "quota" and metadata.get("quotaLimited") is True:
        return "quota"
    if (
        policy.kind == "balance"
        and isinstance(error, dict)
        and error.get("code") == "ACCOUNT_QUOTA"
    ):
        return "balance"
    return None
