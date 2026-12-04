from pydantic import BaseModel, ConfigDict, Field

from agent_server.core.models import RuntimeName


class ForwardMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    projectId: str = Field(min_length=1)
    targetSessionId: str | None = Field(default=None, min_length=1)
    runtime: RuntimeName = "codex"
    runtimeId: str | None = Field(default=None, min_length=1)
    content: str = Field(min_length=1, max_length=128000)
    note: str = Field(default="", max_length=8000)
    operationId: str = Field(pattern=r"^[A-Za-z0-9_-]{8,128}$")
