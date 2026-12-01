from pydantic import BaseModel, ConfigDict, Field

from agent_server.core.task_groups import CandidateTarget


class CheckpointCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operationId: str = Field(pattern=r"^[A-Za-z0-9-]{8,80}$")
    name: str | None = Field(default=None, min_length=1, max_length=120)
    reviewRound: int | None = Field(default=None, ge=1, le=10)


class CheckpointRename(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)


class CheckpointOperation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operationId: str = Field(pattern=r"^[A-Za-z0-9-]{8,80}$")


class CheckpointFork(CheckpointOperation):
    target: CandidateTarget
