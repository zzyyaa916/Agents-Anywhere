from pydantic import BaseModel, Field


class Memory(BaseModel):
    total: int = Field(ge=0)
    used: int = Field(ge=0)
    percent: float = Field(ge=0, le=100, allow_inf_nan=False)


class Disk(Memory):
    free: int = Field(ge=0)


class DeviceSystem(BaseModel):
    sampledAt: str
    connectorVersion: str | None = Field(default=None, max_length=128)
    hostname: str | None = Field(default=None, max_length=255)
    os: str | None = Field(default=None, max_length=128)
    architecture: str | None = Field(default=None, max_length=128)
    cpuCount: int | None = Field(default=None, ge=1, le=65536)
    cpuPercent: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    memory: Memory | None = None
    disk: Disk | None = None
