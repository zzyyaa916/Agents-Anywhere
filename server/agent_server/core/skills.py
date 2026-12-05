"""Parse installation text, never execute it or follow installation prompts."""

import re
import shlex
from typing import Annotated
from urllib.parse import unquote, urlsplit

from pydantic import BaseModel, ConfigDict, Field, StrictBool

NAME_PATTERN = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}"
SkillName = Annotated[str, Field(pattern=r"^" + NAME_PATTERN + r"$")]
NAME = re.compile(r"^" + NAME_PATTERN + r"$")
REPO_PART = re.compile(r"^[A-Za-z0-9_.-]+$")


class ResolveSkill(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=16000)


class SkillTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")
    connectorId: str = Field(min_length=1)
    runtimeId: str = Field(min_length=1)


class SkillInstall(SkillTarget):
    source: str = Field(min_length=1, max_length=4096)
    skill: str | None = Field(default=None, pattern=r"^" + NAME_PATTERN + r"$")
    ref: str | None = Field(default=None, min_length=1, max_length=256)
    directory: str | None = Field(default=None, min_length=1, max_length=4096)


class SkillDefault(SkillTarget):
    isDefault: StrictBool


class SessionSkillSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    disabledSkills: list[SkillName] = Field(max_length=100)


def source_candidate(source, skill=None):
    ref, directory = None, None
    if source.startswith("https://"):
        url = urlsplit(source)
        if (
            url.hostname != "github.com"
            or url.netloc != "github.com"
            or url.query
            or url.fragment
        ):
            return None
        parts = [unquote(p) for p in url.path.strip("/").split("/")]
        if len(parts) < 2 or not all(
            REPO_PART.fullmatch(p) and p not in {".", ".."} for p in parts[:2]
        ):
            return None
        owner, repo = parts[:2]
        repo = repo.removesuffix(".git")
        if not repo:
            return None
        if len(parts) > 2:
            if (
                len(parts) < 4
                or parts[2] != "tree"
                or any(
                    not p or p in {".", ".."} or "\\" in p or "/" in p
                    for p in parts[3:]
                )
            ):
                return None
            ref, directory = parts[3], "/".join(parts[4:]) or None
            if skill is None and directory:
                skill = parts[-1]
    else:
        match = re.fullmatch(
            r"([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)(?:@(" + NAME_PATTERN + r"))?", source
        )
        if not match:
            return None
        owner, repo, named = match.groups()
        if (
            owner in {".", ".."}
            or repo in {".", ".."}
            or (named and skill and named != skill)
        ):
            return None
        skill = skill or named
    if skill is not None and not NAME.fullmatch(skill):
        return None
    return {
        "name": skill or repo,
        "source": f"https://github.com/{owner}/{repo}",
        "skill": skill,
        "ref": ref,
        "directory": directory,
    }


def resolve_skill(text):
    value = text.strip()
    original = {"originalText": text}
    prompt = re.fullmatch(
        r"Follow (https://[^\s]+/prompt\.md) to install Agent Skills from (https://github\.com/[^\s]+?)\.?",
        value,
    )
    if prompt:
        candidate = source_candidate(prompt[2])
    elif value.startswith("npx "):
        try:
            tokens = shlex.split(value)
        except ValueError:
            tokens = []
        if len(tokens) == 4 and tokens[:3] == ["npx", "skills", "add"]:
            candidate = source_candidate(tokens[3])
        elif (
            len(tokens) == 6
            and tokens[:3] == ["npx", "skills", "add"]
            and tokens[4] == "--skill"
        ):
            candidate = source_candidate(tokens[3], tokens[5])
        else:
            candidate = None
    else:
        candidate = source_candidate(value)
    if candidate:
        return {"kind": "one", "candidates": [candidate], **original}
    if len(value) <= 200 and re.fullmatch(r"[\w-]+", value) and any(c.isalnum() for c in value):
        return {"kind": "search", "candidates": [], **original}
    return {"kind": "none", "candidates": [], **original}
