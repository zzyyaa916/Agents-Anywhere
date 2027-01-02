import asyncio
import json

import pytest
from test_task_groups import api as api_fixture
from test_task_groups import setup as task_setup_fixture

from agent_server.core.committee import Create, Message
from agent_server.deps import get_group_service
from agent_server.services.committee import CommitteeService
from agent_server.services.groups import GroupLinkService

api = api_fixture
task_setup = task_setup_fixture


class CommitteeRpc:
    def __init__(self, worktrees_rpc):
        self.worktrees = worktrees_rpc
        self.calls = []

    async def request(self, connector, method, params, **kwargs):
        if method == "committee.members":
            return {
                "members": [
                    {
                        "runtimeId": name,
                        "runtime": name,
                        "name": name,
                        "available": True,
                    }
                    for name in ("codex", "claude", "dsh")
                ]
            }
        if method == "committee.turn":
            self.calls.append(params)
            return {
                "content": json.dumps(
                    {
                        "content": params["runtimeId"] + " view",
                        "mentions": [],
                        "agreements": ["shared conclusion"],
                        "disagreements": [],
                    }
                ),
                "usage": {"input_tokens": 2, "output_tokens": 1},
            }
        return await self.worktrees.request(connector, method, params, **kwargs)


@pytest.fixture(autouse=True)
def no_worker(monkeypatch):
    monkeypatch.setenv("AGENT_SERVER_COMMITTEES", "0")


@pytest.fixture
def setup(task_setup):
    s = task_setup
    s.connector = asyncio.run(
        s.store.get_project(s.request["projectId"], user_id=s.user_id)
    ).connectorId
    s.committee_rpc = CommitteeRpc(s.rpc)
    s.committees = CommitteeService(s.store, s.committee_rpc)
    s.groups = GroupLinkService(s.store, s.committee_rpc, s.runs)
    s.client.app.dependency_overrides[get_group_service] = lambda: s.groups
    from agent_server.api import committee as committee_api

    s.client.app.dependency_overrides[committee_api.service] = lambda: s.committees
    return s


def create_task_group(s):
    response = s.client.post("/api/v2/task-groups", headers=s.headers, json=s.request)
    assert response.status_code == 200, response.text
    return response.json()


def create_committee(s, project_id):
    return asyncio.run(
        s.committees.create(
            Create(
                connectorId=s.connector,
                projectId=project_id,
                topic="@all Plan the release",
                members=[
                    {"runtimeId": "codex", "activity": "active"},
                    {"runtimeId": "claude", "activity": "active"},
                ],
            ),
            s.user_id,
        )
    )


def test_task_group_creates_and_links_a_committee_once(setup):
    s = setup
    s.request["candidates"] = [
        {"runtime": runtime, "runtimeId": runtime}
        for runtime in ("codex", "claude", "dsh")
    ]
    task_group = create_task_group(s)
    first = asyncio.run(s.groups.ensure_committee(task_group["id"], user_id=s.user_id))
    again = asyncio.run(s.groups.ensure_committee(task_group["id"], user_id=s.user_id))

    assert first["id"] == again["id"]
    assert first["projectId"] == task_group["projectId"]
    link = asyncio.run(
        s.store.get_group_link_by_task_group(task_group["id"], user_id=s.user_id)
    )
    assert link["committee_id"] == first["id"]

    resolved = asyncio.run(
        s.groups.resolve("g:" + first["id"], user_id=s.user_id)
    )
    assert resolved["committeeId"] == first["id"]
    assert resolved["taskGroupId"] == task_group["id"]

    listed = asyncio.run(s.groups.list_groups(s.user_id))
    matching = [row for row in listed if row["taskGroupId"] == task_group["id"]]
    assert len(matching) == 1
    assert matching[0]["committeeId"] == first["id"]
    assert matching[0]["lastActivityAt"]


def test_committee_creates_and_links_a_real_task_group(setup):
    s = setup
    committee = create_committee(s, s.request["projectId"])
    task_group = asyncio.run(
        s.groups.ensure_task_group(committee["id"], user_id=s.user_id)
    )
    assert task_group["projectId"] == committee["projectId"]
    assert len(task_group["paths"]) == 2
    link = asyncio.run(
        s.store.get_group_link_by_committee(committee["id"], user_id=s.user_id)
    )
    assert link["task_group_id"] == task_group["id"]


def test_single_candidate_task_group_reports_precise_link_blocker(setup):
    s = setup
    s.request["candidates"] = s.request["candidates"][:1]
    task_group = create_task_group(s)
    with pytest.raises(ValueError, match="至少需要 2 个成员"):
        asyncio.run(s.groups.ensure_committee(task_group["id"], user_id=s.user_id))


def test_committee_without_project_reports_precise_work_blocker(setup):
    s = setup
    committee = asyncio.run(
        s.committees.create(
            Create(
                connectorId=s.connector,
                topic="@all Freestanding discussion",
                members=[{"runtimeId": "codex"}, {"runtimeId": "claude"}],
            ),
            s.user_id,
        )
    )
    with pytest.raises(ValueError, match="没有关联项目"):
        asyncio.run(s.groups.ensure_task_group(committee["id"], user_id=s.user_id))


def test_committee_attachment_upload_message_and_type_rejection(setup):
    s = setup
    committee = create_committee(s, s.request["projectId"])
    files = [("files", ("notes.txt", b"hello discussion", "text/plain"))]
    upload = s.client.post(
        f"/api/v2/committees/{committee['id']}/attachments",
        headers=s.headers,
        files=files,
    )
    assert upload.status_code == 200, upload.text
    saved = upload.json()["attachments"][0]
    assert saved["name"] == "notes.txt" and saved["size"] == 16

    rejected = s.client.post(
        f"/api/v2/committees/{committee['id']}/attachments",
        headers=s.headers,
        files=[("files", ("payload.exe", b"MZ", "application/x-msdownload"))],
    )
    assert rejected.status_code == 415

    asyncio.run(s.committees.conclude(committee["id"], s.user_id))
    updated = asyncio.run(
        s.committees.message(
            committee["id"],
            Message(
                operationId="attachment-message-001",
                content="",
                attachments=[{"fileId": saved["fileId"]}],
            ),
            s.user_id,
        )
    )
    message = updated["messages"][-1]
    assert message["createdAt"].endswith("Z")
    assert message["attachments"][0]["fileId"] == saved["fileId"]
    assert message["attachments"][0]["name"] == "notes.txt"


def test_conclude_finishes_a_running_committee_and_is_idempotent(setup):
    s = setup
    committee = create_committee(s, s.request["projectId"])
    url = f"/api/v2/committees/{committee['id']}/conclude"
    first = s.client.post(url, headers=s.headers)
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["status"] == "finished"
    assert body["summary"]["text"]
    second = s.client.post(url, headers=s.headers)
    assert second.status_code == 200
    assert second.json()["summary"] == body["summary"]
    assert s.client.post(url).status_code == 401


def test_candidate_test_results_are_recorded_or_rejected(setup):
    s = setup
    task_group = create_task_group(s)
    started = asyncio.run(s.svc.start(task_group["id"], 0, user_id=s.user_id))
    url = f"/api/v2/task-groups/{task_group['id']}/candidates/0/tests"
    response = s.client.put(
        url,
        headers=s.headers,
        json={"status": "failed", "summary": "1 failed", "counts": {"failed": 1}},
    )
    assert response.status_code == 200, response.text
    assert response.json()["candidates"][0]["tests"]["status"] == "failed"

    pending = s.client.put(
        f"/api/v2/task-groups/{task_group['id']}/candidates/1/tests",
        headers=s.headers,
        json={"status": "passed"},
    )
    assert pending.status_code == 409
    invalid = s.client.put(
        url,
        headers=s.headers,
        json={"status": "passed", "counts": {"failed": -1}},
    )
    assert invalid.status_code == 422
    assert started["candidates"][0]["phase"] == "sent"


def test_deleted_group_hides_both_aliases_without_erasing_history(setup):
    s = setup
    s.request["candidates"] = [
        {"runtime": runtime, "runtimeId": runtime} for runtime in ("codex", "claude")
    ]
    task = create_task_group(s)
    committee = asyncio.run(s.groups.ensure_committee(task["id"], user_id=s.user_id))
    keys = ["t:" + task["id"], "c:" + committee["id"], "g:" + committee["id"]]
    path = "/api/v2/groups/"
    with pytest.raises(KeyError):
        asyncio.run(s.groups.delete_group(keys[0], user_id="unrelated"))
    response = s.client.delete(path + keys[0], headers=s.headers)
    assert response.status_code == 200, response.text
    for key in keys:
        assert s.client.get(path + key, headers=s.headers).status_code == 404
    assert not any(row["key"] in keys for row in asyncio.run(s.groups.list_groups(s.user_id)))
    board = s.client.get("/api/v2/task-groups/board", headers=s.headers)
    assert board.status_code == 200, board.text
    assert all(
        card["id"] != task["id"]
        for column in board.json()["columns"] for card in column["cards"]
    )
    assert asyncio.run(s.store.get_task_group(task["id"], user_id=s.user_id))
    assert asyncio.run(s.store.get_committee(committee["id"], s.user_id))


def test_delete_work_only_group_needs_no_committee(setup):
    s = setup
    task = create_task_group(s)
    key = "t:" + task["id"]
    assert any(row["key"] == key for row in asyncio.run(s.groups.list_groups(s.user_id)))
    response = s.client.delete("/api/v2/groups/" + key, headers=s.headers)
    assert response.status_code == 200, response.text
    assert not any(row["key"] == key for row in asyncio.run(s.groups.list_groups(s.user_id)))
    board = s.client.get("/api/v2/task-groups/board", headers=s.headers)
    assert board.status_code == 200, board.text
    assert all(
        card["id"] != task["id"]
        for column in board.json()["columns"] for card in column["cards"]
    )
    assert asyncio.run(s.store.get_task_group(task["id"], user_id=s.user_id))


def test_group_faces_translate_reasoning_selection_both_ways(setup, monkeypatch):
    s = setup
    request = s.committee_rpc.request

    async def catalog(connector, method, params, **kwargs):
        if method == "runtime.modelCatalog":
            return {"catalog": {"models": [{
                "id": "example", "selectionId": "select-default",
                "reasoningItems": [{"id": "high", "selectionId": "select-high"}],
            }]}}
        return await request(connector, method, params, **kwargs)

    monkeypatch.setattr(s.committee_rpc, "request", catalog)
    s.request["candidates"] = [
        {"runtime": "codex", "runtimeId": "codex", "selections": {"model": "select-high"}},
        {"runtime": "claude", "runtimeId": "claude"},
    ]
    task = create_task_group(s)
    discussion = asyncio.run(s.groups.ensure_committee(task["id"], user_id=s.user_id))
    first = discussion["members"][0]
    assert (first["model"], first["effort"]) == ("example", "high")

    discussion = asyncio.run(s.committees.create(Create(
        connectorId=s.connector, projectId=s.request["projectId"], topic="Plan",
        members=[
            {"runtimeId": "codex", "model": "example", "effort": "high"},
            {"runtimeId": "claude", "model": "example"},
        ],
    ), s.user_id))
    task = asyncio.run(s.groups.ensure_task_group(discussion["id"], user_id=s.user_id))
    assert [t["selections"] for t in task["request"]["candidates"]] == [
        {"model": "select-high"}, {"model": "select-default"},
    ]
