"""The board's four columns are read-only projections of business state."""
import pytest

from agent_server.services.task_board import automatic_column


@pytest.mark.parametrize('state,expected', [
    ('preparing', 'todo'), ('ready', 'todo'), ('pending', 'todo'), ('waiting', 'todo'),
    ('running', 'doing'), ('stopping', 'doing'), ('waiting_approval', 'doing'),
    ('error', 'review'), ('limited', 'doing'), ('blocked', 'doing'), ('merging', 'doing'),
    ('pending_review', 'review'), ('reviewing', 'review'), ('needs_changes', 'review'),
    ('decision_required', 'review'), ('conflict', 'review'), ('merge_blocked', 'review'),
    ('merged', 'done'), ('idle', 'todo'), ('future-state', 'todo'), ('', 'todo'), (None, 'todo'),
])
def test_automatic_state_maps_without_a_manual_phase_payload(state, expected):
    assert automatic_column(state) == expected


def test_error_only_stays_in_progress_with_real_recovery():
    assert automatic_column('error', recovering=True) == 'doing'
    assert automatic_column('error', recovering=False, review_passed=True) == 'review'
