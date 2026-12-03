from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ProjectGitSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    enabled: bool


class ProjectGitPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    purpose: Literal["baseline", "accepted"]


class ProjectGitArchive(ProjectGitPreview):
    token: str = Field(pattern=r"^[a-f0-9]{64}$")
