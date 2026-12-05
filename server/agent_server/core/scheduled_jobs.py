from datetime import UTC, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Schedule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["once", "daily", "weekly", "interval"]
    timezone: str = "Asia/Shanghai"
    startsAt: datetime
    intervalSeconds: int | None = Field(default=None, ge=1)
    weekday: int | None = Field(default=None, ge=0, le=6)

    @model_validator(mode="after")
    def valid(self):
        try:
            ZoneInfo(self.timezone)
        except ZoneInfoNotFoundError as error:
            raise ValueError("Unknown IANA timezone") from error
        if self.startsAt.tzinfo is None:
            raise ValueError("startsAt requires an explicit UTC offset")
        if self.kind == "interval" and self.intervalSeconds is None:
            raise ValueError("intervalSeconds is required")
        if self.kind == "weekly" and self.weekday is None:
            raise ValueError("weekday is required")
        return self

    def next_after(self, previous: datetime | None) -> datetime | None:
        start = self.startsAt.astimezone(UTC)
        if previous is None:
            if self.kind != "weekly":
                return start
            local = start.astimezone(ZoneInfo(self.timezone))
            date = local.date() + timedelta(days=(self.weekday - local.weekday()) % 7)
            return self._local_time(date)
        if previous.tzinfo is None:
            raise ValueError("previous requires an explicit UTC offset")
        if self.kind == "once":
            return None
        if self.kind == "interval":
            return previous.astimezone(UTC) + timedelta(seconds=self.intervalSeconds)
        local = previous.astimezone(ZoneInfo(self.timezone))
        return self._local_time(
            local.date() + timedelta(days=7 if self.kind == "weekly" else 1)
        )

    def latest_due(self, due, now):
        if self.kind == "once":
            return due
        if self.kind == "interval":
            steps = int((now - due).total_seconds() // self.intervalSeconds)
            return due + timedelta(seconds=steps * self.intervalSeconds)
        local = now.astimezone(ZoneInfo(self.timezone))
        date = local.date()
        period = 7 if self.kind == "weekly" else 1
        if self.kind == "weekly":
            date -= timedelta(days=(local.weekday() - self.weekday) % 7)
        latest = self._local_time(date)
        if latest > now:
            latest = self._local_time(date - timedelta(days=period))
        return max(due, latest)

    def _local_time(self, date):
        zone = ZoneInfo(self.timezone)
        clock = self.startsAt.astimezone(zone).time().replace(tzinfo=None)
        candidate = datetime.combine(date, clock, zone).replace(fold=0)
        # Round-trip a missing local time forward through the DST gap.
        return candidate.astimezone(UTC)


def missed_action(scheduled_at: datetime, now: datetime) -> Literal["run", "skip"]:
    return "run" if now - scheduled_at <= timedelta(hours=1) else "skip"


class JobCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Optional human label. Older jobs have no name and fall back to content.
    name: str | None = Field(default=None, max_length=120)
    sessionId: str | None = None
    projectId: str | None = None
    runtimeId: str | None = None
    selections: dict[str, str | None] = Field(default_factory=dict, max_length=16)
    content: str = Field(min_length=1, max_length=32000)
    schedule: Schedule

    @model_validator(mode="after")
    def target(self):
        if self.name is not None:
            self.name = self.name.strip() or None
        if not self.content.strip():
            raise ValueError("Instruction cannot be blank")
        if (self.sessionId and (self.projectId or self.runtimeId)) or bool(
            self.sessionId
        ) == bool(self.projectId and self.runtimeId):
            raise ValueError("Choose an existing session or project and runtime")
        return self


class JobUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool
