"""Validation and wire models for the SkillsMP discovery API."""

from __future__ import annotations

import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SEARCH_TTL_SECONDS = 600
BOARD_TTL_SECONDS = 24 * 3600
MAX_LIMIT = 50
DEFAULT_LIMIT = 20
QUOTA_MESSAGE = "今日查询额度已用完"


class SkillsMpError(Exception):
    def __init__(
        self,
        code: str,
        status: int,
        message: str | None = None,
        retry_after: float | None = None,
    ):
        super().__init__(message or code)
        self.code, self.status = code, status
        self.message, self.retry_after = message, retry_after


class SkillSearchParams(BaseModel):
    model_config = ConfigDict(extra="forbid")
    q: str | None = Field(default=None, min_length=1, max_length=200)
    creator: str | None = Field(
        default=None, pattern=r"^[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,37}[a-zA-Z0-9])?$"
    )
    page: int = Field(default=1, ge=1)
    limit: int = Field(default=DEFAULT_LIMIT, ge=1, le=MAX_LIMIT)
    sortBy: Literal["stars", "recent"] = "stars"
    category: str | None = Field(default=None, max_length=64)
    occupation: str | None = Field(default=None, max_length=64)
    language: str | None = Field(default=None, max_length=8)

    @model_validator(mode="after")
    def keyword(self):
        if not self.q and not self.creator:
            raise ValueError("Supply q or creator")
        if self.q is not None and not any(ch.isalnum() for ch in self.q):
            raise ValueError("Query must contain a letter or number")
        return self

    def request_params(self) -> dict[str, str | int]:
        params: dict[str, str | int] = {
            "page": self.page,
            "limit": self.limit,
            "sortBy": self.sortBy,
        }
        for name in ("q", "creator", "category", "occupation", "language"):
            value = getattr(self, name)
            if value:
                params[name] = value.strip()
        return params


class SkillSearchItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    name: str
    author: str | None = None
    description: str | None = None
    contentLanguage: str | None = None
    githubUrl: str | None = None
    skillUrl: str | None = None
    stars: int = 0
    updatedAt: int | None = None


class SkillSearchPage(BaseModel):
    model_config = ConfigDict(extra="allow")
    page: int = 1
    limit: int = DEFAULT_LIMIT
    total: int = 0
    totalPages: int = 0
    hasNext: bool = False
    hasPrev: bool = False


def cache_key(kind: str, params: dict) -> str:
    canonical = json.dumps(
        params, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    return f"skillsmp:{kind}:{digest}"


def board_params(category: str | None, language: str | None, limit: int) -> dict:
    """A category board still needs a keyword: the API requires q or creator.

    The construction order asks for a category leaderboard, so the category slug
    doubles as the keyword. Recorded in the PR as an API constraint, not a design
    choice.
    """
    keyword = category or "agent skill"
    return {
        "q": keyword,
        "page": 1,
        "limit": limit,
        "sortBy": "stars",
        **({"category": category} if category else {}),
        **({"language": language} if language else {}),
    }
