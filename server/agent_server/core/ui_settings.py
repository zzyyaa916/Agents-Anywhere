import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool


class AiPreferencesPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    autoConsumeResetCredit: StrictBool | None = None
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


def auto_reset_due(reading, now):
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
    return any(
        w.get("kind") == "weekly"
        and type(w.get("remainingPercent")) in {int, float}
        and w["remainingPercent"] == 0
        and isinstance(w.get("resetsAt"), (int, float))
        and not isinstance(w["resetsAt"], bool)
        and w["resetsAt"] / 1000 - now >= 3 * 86400
        for w in reading.get("windows", [])
    )
