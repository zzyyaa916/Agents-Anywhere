import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator


class AiPreferencesPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    autoConsumeResetCredit: StrictBool | None = None
    autoResetWeeklyRemainingPercent: int | None = Field(default=None, strict=True, ge=0, le=10)
    autoResetMinHoursUntilWeeklyReset: int | None = Field(default=None, strict=True, ge=0, le=120)

    @model_validator(mode="after")
    def valid_explicit_values(self):
        for key in ("autoConsumeResetCredit", "autoResetWeeklyRemainingPercent", "autoResetMinHoursUntilWeeklyReset"):
            if key in self.model_fields_set and getattr(self, key) is None:
                raise ValueError(f"{key} cannot be null")
        return self

    autoResume: StrictBool | None = None
    defaultRuntime: str | None = Field(default=None, min_length=1, max_length=128)
    enterMode: Literal["queue", "steer"] | None = None
    committeeMaxRounds: Literal[5, 10, 20] | None = None
    reviewLoopDefault: StrictBool | None = None


class ConsumeCredit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    accountKey: str = Field(pattern=r"^[a-f0-9]{64}$")
    creditId: str = Field(pattern=r"^[A-Za-z0-9_.:-]{1,256}$")
    idempotencyKey: str = Field(pattern=r"^[A-Za-z0-9_.:-]{8,128}$")


class CreditOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outcome: Literal[
        "reset",
        "nothing_to_reset",
        "already_used",
        "no_credit",
        "unavailable",
        "result_unknown",
    ]


def auto_reset_due(reading, now, weekly_threshold=1, min_hours=48):
    def finite(value):
        return type(value) in {int, float} and math.isfinite(value)

    freshness = reading.get("freshness")
    if freshness is not None:
        received = freshness.get("receivedAt") if isinstance(freshness, dict) else None
        age = freshness.get("sampleAgeSeconds") if isinstance(freshness, dict) else None
        if (not finite(received) or not finite(age) or age < 0
                or not finite(now) or now < received or age + (now - received) > 120):
            return False
    else:
        # Legacy device wall clocks cannot prove the age of a retransmitted cache.
        return False
    if (type(weekly_threshold) is not int or not 0 <= weekly_threshold <= 10
            or type(min_hours) is not int or not 0 <= min_hours <= 120):
        return False
    for window in reading.get("windows", []):
        remaining = window.get("remainingPercent")
        if window.get("kind") != "weekly" or not finite(remaining) or not 0 <= remaining <= weekly_threshold:
            continue
        # Provider reset_at is an absolute epoch, never derived from the device clock.
        reset = window.get("resetsAt")
        if window.get("resetTimeSource") != "provider" or not finite(reset) or reset <= now * 1000:
            continue
        if reset >= now * 1000 + min_hours * 3600000:
            return True
    return False
