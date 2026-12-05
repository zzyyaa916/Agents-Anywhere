import re
import shlex
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator


class McpConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,63}$")
    connectorId: str
    runtimeId: str | None = None
    commandText: str | None = Field(default=None, max_length=8000, exclude=True)
    command: list[str] | None = Field(default=None, min_length=1, max_length=40)
    url: str | None = Field(default=None, max_length=2048)
    env: dict[str, str] = Field(default_factory=dict, max_length=50)
    headers: dict[str, str] = Field(default_factory=dict, max_length=50)

    @model_validator(mode="after")
    def valid(self):
        if self.commandText is not None:
            if self.command is not None:
                raise ValueError("Choose command or commandText")
            self.command = shlex.split(self.commandText)
            if not 1 <= len(self.command) <= 40:
                raise ValueError("Invalid command arguments")
        if bool(self.command) == bool(self.url):
            raise ValueError("Choose a stdio command or HTTP URL")
        if self.command and any(not value or "\x00" in value for value in self.command):
            raise ValueError("Invalid command")
        if any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key) for key in self.env):
            raise ValueError("Invalid environment key")
        if self.url:
            parsed = urlsplit(self.url)
            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.fragment
            ):
                raise ValueError(
                    "MCP HTTP service must use HTTPS without embedded credentials"
                )
        if any("\r" in k + v or "\n" in k + v for k, v in self.headers.items()):
            raise ValueError("Invalid header")
        return self


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sessionId: str
    content: str = Field(min_length=1, max_length=16000)
    operationId: str = Field(pattern=r"^[a-zA-Z0-9-]{8,80}$")


class Approval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reviewer: dict
    tests: list[dict] = Field(min_length=1, max_length=20)
