from agent_server.core.models import SessionPatchRequest


def test_session_patch_request_accepts_a_project_move():
    payload = SessionPatchRequest(projectId="proj_target")
    assert payload.projectId == "proj_target"
    assert payload.title is None
    assert payload.pinned is None
    assert payload.archived is None


def test_session_patch_request_keeps_project_id_optional():
    assert SessionPatchRequest(title="Renamed").projectId is None
    assert SessionPatchRequest(pinned=True).projectId is None
