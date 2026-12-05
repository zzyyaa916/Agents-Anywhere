from __future__ import annotations

import json
import re
import shlex
from pathlib import PurePosixPath
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from agent_server.core.task_groups import CandidateTarget


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class TestCommand(Strict):
    command: str = Field(min_length=1, max_length=2000)
    timeoutSeconds: int = Field(ge=1, le=600)

    @model_validator(mode="after")
    def executable(self):
        if not self.command.strip() or "\x00" in self.command:
            raise ValueError("a nonempty test command is required")
        return self

    def invocation(self):
        return f"timeout -k 5s {self.timeoutSeconds}s sh -c {shlex.quote(self.command)}"


class Enable(Strict):
    operationId: str = Field(pattern=r"^[A-Za-z0-9-]{8,80}$")
    authorization: Literal["button"] | None = None
    reviewer: CandidateTarget | None = None
    maxRounds: int = Field(default=3, ge=1, le=10)
    maxExchanges: int = Field(default=10, ge=1, le=20)
    tests: list[TestCommand] = Field(max_length=20)


class Feedback(Strict):
    operationId: str = Field(pattern=r"^[A-Za-z0-9-]{8,80}$")
    source: Literal["ai", "ci", "inline"]
    content: str = Field(min_length=1, max_length=32000)
    loopId: str | None = None


class Control(Strict):
    operationId: str = Field(pattern=r"^[A-Za-z0-9-]{8,80}$")
    action: Literal["stop", "resume", "upgrade", "decide", "replace", "confirm_tests"]
    reviewer: CandidateTarget | None = None
    tests: list[TestCommand] = Field(default_factory=list, max_length=20)
    decision: str = Field(default="", max_length=8000)


class Issue(Strict):
    id: str = Field(min_length=1, max_length=80)
    file: str = Field(min_length=1, max_length=500)
    line: int = Field(ge=1)
    evidence: str = Field(min_length=1, max_length=8000)
    reproduce: str = Field(min_length=1, max_length=8000)
    summary: str = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def safe(self):
        path = PurePosixPath(self.file)
        if (
            path.is_absolute()
            or ".." in path.parts
            or "\\" in self.file
            or ":" in self.file
            or any(part == ".git" for part in path.parts)
        ):
            raise ValueError("issue path must be a safe relative file")
        if not all(
            value.strip() for value in [self.evidence, self.reproduce, self.summary]
        ):
            raise ValueError("evidence and reproduction are required")
        return self


class Score(Strict):
    correctness: int = Field(ge=0, le=4)
    safety: int = Field(ge=0, le=4)
    tests: int = Field(ge=0, le=4)
    maintainability: int = Field(ge=0, le=4)


class TestEvidence(Strict):
    itemId: str | None = Field(default=None, min_length=1, max_length=200)
    command: str | None = Field(default=None, min_length=1, max_length=2400)


class Report(Strict):
    verdict: Literal["pass", "changes"]
    score: Score
    tests: list[TestEvidence] = Field(min_length=1, max_length=20)
    issues: list[Issue] = Field(max_length=100)

    @model_validator(mode="after")
    def valid(self):
        if len(json.dumps(self.model_dump(), ensure_ascii=False)) > 16000:
            raise ValueError("review report must fit 16000 characters")
        if len({issue.id for issue in self.issues}) != len(self.issues):
            raise ValueError("duplicate issue ids")
        values = list(self.score.model_dump().values())
        if self.verdict == "pass" and (
            self.issues or min(values) < 3 or sum(values) < 13
        ):
            raise ValueError("PASS does not satisfy the fixed rubric")
        return self


class Response(Strict):
    id: str
    decision: Literal["accept", "reject", "partial"]
    evidence: str = Field(default="", max_length=8000)

    @model_validator(mode="after")
    def valid(self):
        if self.decision != "accept" and not self.evidence.strip():
            raise ValueError("reject/partial require evidence")
        return self


class AuthorResponse(Strict):
    responses: list[Response] = Field(max_length=100)
    summary: str = Field(min_length=1, max_length=8000)


def extract(text, tag, model):
    blocks = re.findall(r"```" + re.escape(tag) + r"\s*\n(.*?)```", text, re.DOTALL)
    if len(blocks) != 1:
        raise ValueError(f"exactly one {tag} JSON block is required")
    return model.model_validate(json.loads(blocks[0]))


def review_instruction(text):
    for pattern, mode in ((r"(?:转发给|转给)", "forward_review"), ("给", "review")):
        match = re.search(pattern + r"\s*([^，。；：:！？\n]{1,80}?)\s*审核", text)
        if match:
            return mode, match.group(1).strip()
    return None
