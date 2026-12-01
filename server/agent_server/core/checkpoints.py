from pydantic import BaseModel, ConfigDict, Field, model_validator

from agent_server.core.task_groups import CandidateTarget


class CheckpointCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operationId: str = Field(pattern=r"^[A-Za-z0-9-]{8,80}$")
    name: str | None = Field(default=None, min_length=1, max_length=120)

    @model_validator(mode="before")
    @classmethod
    def ignore_server_fields(cls, value):
        if isinstance(value, dict):
            return {
                key: item
                for key, item in value.items()
                if key not in {"source", "reviewRound", "loopId"}
            }
        return value


class CheckpointRename(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)


class CheckpointOperation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operationId: str = Field(pattern=r"^[A-Za-z0-9-]{8,80}$")


class CheckpointFork(CheckpointOperation):
    target: CandidateTarget
