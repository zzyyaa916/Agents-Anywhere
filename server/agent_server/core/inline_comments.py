from __future__ import annotations

import hashlib
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Anchor(Strict):
    path: str = Field(min_length=1, max_length=1000)
    side: Literal["old", "new"]
    line: int = Field(ge=1, strict=True)
    originalLine: str = Field(max_length=16000)
    fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    base: str = Field(pattern=r"^(?:[a-f0-9]{40}|[a-f0-9]{64})$")

    @model_validator(mode="after")
    def valid(self):
        from pathlib import PurePosixPath

        path = PurePosixPath(self.path)
        if (
            path.is_absolute()
            or ".." in path.parts
            or "\\" in self.path
            or ".git" in path.parts
        ):
            raise ValueError("Invalid relative diff path")
        if hashlib.sha256(self.originalLine.encode()).hexdigest() != self.fingerprint:
            raise ValueError("Invalid line fingerprint")
        return self


class Comment(Strict):
    id: str = Field(pattern=r"^[A-Za-z0-9-]{8,80}$")
    anchor: Anchor
    body: str = Field(min_length=1, max_length=2000)


class Prepare(Strict):
    operationId: str = Field(pattern=r"^[A-Za-z0-9-]{8,80}$")
    comments: list[Comment] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def unique(self):
        if len({comment.id for comment in self.comments}) != len(self.comments):
            raise ValueError("Duplicate comment identity")
        return self


def feedback_id(session_id: str, operation_id: str) -> str:
    return (
        "feedback-"
        + hashlib.sha256((session_id + operation_id).encode()).hexdigest()[:40]
    )


def feedback_digest(content: str) -> str:
    return hashlib.sha256(
        ("[AA REVIEW feedback / inline]\n" + content).encode()
    ).hexdigest()


def render(comments: list[dict], *, responded=False) -> str:
    return "行内修改意见（是否采纳请逐条回应；不要求自动合并）\n" + "\n\n".join(
        f"[{comment['id']}] {comment['anchor']['path']}:{comment['anchor']['line']} "
        f"({comment['anchor']['side']}, base={comment['anchor']['base']}, "
        f"sha256={comment['anchor']['fingerprint']}) "
        f"{'已回应' if responded else ('已过期，请结合原文判断，不要套到当前行' if comment['expired'] else '待处理')}\n"
        f"原行内容是 {comment['anchor']['originalLine']!r}\n意见：{comment['body']}"
        for comment in comments
    )
