from typing import Literal

ReviewState = Literal[
    "pending_review", "reviewing", "needs_changes", "decision_required"
]
STATES = {
    "pending_review": "待审",
    "reviewing": "审中",
    "needs_changes": "待改",
    "decision_required": "熔断待拍板",
}
