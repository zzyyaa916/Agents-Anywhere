import pytest
from pydantic import ValidationError

from agent_server.core.task_groups import TaskGroupBoardPhase


def test_board_phase_accepts_only_the_four_design_columns():
    for phase in ("todo", "doing", "review", "done"):
        assert TaskGroupBoardPhase(phase=phase).phase == phase
    with pytest.raises(ValidationError):
        TaskGroupBoardPhase(phase="running")
    with pytest.raises(ValidationError):
        TaskGroupBoardPhase(phase="todo", extra=True)
