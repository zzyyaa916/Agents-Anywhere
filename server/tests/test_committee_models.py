import pytest
from pydantic import ValidationError

from agent_server.core.committee import Message, prompt
from agent_server.core.task_groups import TaskGroupTestResult
from agent_server.services.committee import CommitteeService
from agent_server.services.attachments import (
    UnsupportedAttachmentType,
    committee_media_type,
)
from agent_server.services.groups import GroupLinkService


def test_committee_message_accepts_attachment_only_and_rejects_empty():
    message = Message(
        operationId="attachment-only-001",
        content="",
        attachments=[{"fileId": "file_notes"}],
    )
    assert message.content == "" and message.attachments[0].fileId == "file_notes"
    with pytest.raises(ValidationError):
        Message(operationId="attachment-only-002", content="   ")


def test_committee_message_plan_and_goal_default_empty_and_trim():
    plain = Message(operationId="plan-default-001", content="hello")
    assert plain.planMode is False
    assert plain.goal is None
    chosen = Message(
        operationId="plan-mode-001",
        content="hello",
        planMode=True,
        goal="  ship the board fix  ",
    )
    assert chosen.planMode is True
    assert chosen.goal == "ship the board fix"


def test_committee_prompt_injects_plan_and_goal_only_when_set():
    state = {
        "topic": "Board fix",
        "members": [
            {"runtimeId": "codex", "runtime": "codex", "name": "Codex", "activity": "mention_only"}
        ],
        "messages": [],
        "planMode": True,
        "goal": "ship the board fix",
    }
    member = state["members"][0]
    text = prompt(state, member)
    assert "本轮用户选择了计划模式" in text
    assert "本轮用户目标：ship the board fix。" in text
    assert '"planMode": true' in text
    assert '"goal": "ship the board fix"' in text

    state.update(planMode=False, goal=None)
    plain = prompt(state, member)
    assert "本轮用户选择了计划模式" not in plain
    assert "本轮用户目标" not in plain
    assert '"planMode": false' in plain
    assert '"goal": null' in plain


def test_committee_authorize_persists_and_prompts_plan_and_goal():
    service = CommitteeService(None, None)
    state = {
        "topic": "Board fix",
        "members": [
            {
                "runtimeId": "codex",
                "runtime": "codex",
                "name": "Codex",
                "activity": "active",
                "speakMode": "active",
            }
        ],
        "messages": [],
        "group": 0,
        "round": 0,
        "currentSkills": [],
        "operations": [],
    }
    service.authorize(
        state,
        "请先出计划",
        {"operationId": "service-plan-001", "planMode": True, "goal": "ship the board fix", "skills": []},
    )
    stored = state["messages"][-1]
    assert stored["planMode"] is True
    assert stored["goal"] == "ship the board fix"
    text = prompt(state, state["members"][0])
    assert "本轮用户选择了计划模式" in text
    assert "本轮用户目标：ship the board fix。" in text
    assert '"planMode": true' in text
    assert '"goal": "ship the board fix"' in text


def test_committee_attachment_type_policy_allows_docs_and_images_only():
    assert committee_media_type("photo.png", "image/png") == "image/png"
    assert committee_media_type("report.pdf", "") == "application/pdf"
    assert (
        committee_media_type("notes.txt", "application/octet-stream")
        == "text/plain"
    )
    for name, media_type in (
        ("page.html", "text/html"),
        ("icon.svg", "image/svg+xml"),
        ("payload.exe", "application/x-msdownload"),
        ("unknown.bin", ""),
    ):
        with pytest.raises(UnsupportedAttachmentType):
            committee_media_type(name, media_type)


def test_task_group_test_result_is_explicit_and_validated():
    result = TaskGroupTestResult(
        status="failed", summary="1 test failed", counts={"failed": 1, "passed": 8}
    )
    assert result.status == "failed" and result.counts["passed"] == 8
    assert TaskGroupTestResult(status="not_run").summary is None
    with pytest.raises(ValidationError):
        TaskGroupTestResult(status="maybe")
    with pytest.raises(ValidationError):
        TaskGroupTestResult(status="passed", counts={"failed": -1})


def test_group_entry_uses_the_latest_real_timestamp_and_stable_key():
    service = GroupLinkService(None, None, None)
    committee = {
        "id": "cmt",
        "topic": "Discuss",
        "projectId": "p",
        "createdAt": "2026-12-01T00:00:00Z",
        "messages": [
            {"createdAt": "2026-12-01T00:00:00Z"},
            {"createdAt": "2026-12-02T00:00:00Z"},
        ],
    }
    task_group = {
        "id": "tg",
        "projectId": "p",
        "createdAt": "2026-11-30T00:00:00Z",
        "lastActivityAt": "2026-12-03T00:00:00Z",
        "request": {"content": "Work"},
    }
    entry = service._entry(committee, task_group, key="g:cmt")
    assert entry["key"] == "g:cmt"
    assert entry["committeeId"] == "cmt" and entry["taskGroupId"] == "tg"
    assert entry["lastActivityAt"] == "2026-12-03T00:00:00Z"
    committee_only = service._entry(committee, None, key="c:cmt")
    assert committee_only["taskGroupId"] is None
    assert committee_only["lastActivityAt"] == "2026-12-02T00:00:00Z"
