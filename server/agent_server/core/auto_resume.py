from __future__ import annotations

import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

MAX_WAIT_SECONDS = 24 * 3600
POLL_SECONDS = {"codex": 60, "claude": 300, "dsh": 300}
ACTIVE = {"waiting", "claimed"}


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    enabled: bool


class Queued(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,160}$")
    content: str = Field(max_length=32000)
    attachments: list[dict[str, str]] = Field(default_factory=list, max_length=10)

    def message(self):
        from agent_server.core.models import MessageCreateRequest

        return MessageCreateRequest(
            content=self.content, attachments=self.attachments, clientMessageId=self.id
        )


class QueueSync(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    origin: str = Field(pattern=r"^[A-Za-z0-9_-]{8,80}$")
    revision: int = Field(ge=0)
    items: list[Queued] = Field(max_length=100)


def fingerprint(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def interruption(
    runtime: str, metadata: dict, error: dict | None
) -> Literal["quota", "balance"] | None:
    if runtime in {"codex", "claude"} and metadata.get("quotaLimited") is True:
        return "quota"
    if (
        runtime == "dsh"
        and isinstance(error, dict)
        and error.get("code") == "ACCOUNT_QUOTA"
    ):
        return "balance"
    return None
