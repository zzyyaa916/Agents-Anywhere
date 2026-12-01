import asyncio
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_task_groups import api as api  # noqa: PLC0414
from test_task_groups import create
from test_task_groups import setup as task_setup_fixture

from agent_server.core.models import TimelineItemIn
from agent_server.core.review_loop import Enable, Report
from agent_server.core.review_loop import TestCommand as ReviewTestCommand
from agent_server.services.review.loop import ReviewLoopService

task_setup = task_setup_fixture


@pytest.fixture(autouse=True)
def polling(monkeypatch):
    monkeypatch.setenv("AGENT_SERVER_REVIEW_POLLING", "0")


class Points:
    def __init__(self, root):
        self.root, self.points = root, {}

    async def create_for_round(
        self, session_id, operation_id, round, *, user_id, name=None
    ):
        self.points.setdefault(
            round,
            {
                "id": f"cp-{round}",
                "source": "review",
                "reviewRound": round,
                "files": {
                    str(p.relative_to(self.root)): p.read_bytes()
                    for p in self.root.rglob("*")
                    if p.is_file() and ".git" not in p.relative_to(self.root).parts
                },
            },
        )
        return self.points[round]

    async def list_for_round(self, session_id, round=None, *, user_id):
        return [
            point for key, point in self.points.items() if round is None or key == round
        ]

    async def get_for_round(self, session_id, round, *, user_id):
        return self.points[round]

    async def restore_for_round(self, session_id, round, operation_id, *, user_id):
        for name, data in self.points[round]["files"].items():
            (self.root / name).write_bytes(data)
        return self.points[round]


class AI:
    def __init__(self, s):
        (
            self.s,
            self.calls,
            self.review_count,
            self.always_changes,
            self.reject,
            self.bad_report,
        ) = s, [], 0, False, False, False

    async def item(self, sid, identifier, type, role, content):
        await self.s.store.upsert_timeline_item(
            session_id=sid,
            item=TimelineItemIn(
                id=identifier,
                sessionId=sid,
                type=type,
                role=role,
                status="done",
                content=content,
                source={"runtime": "claude" if role == "assistant" else "platform"},
                orderSeq=0,
                contentHash=identifier,
            ),
            append=True,
        )

    async def create_and_start_session(self, payload, *, user_id, reserved_session_id):
        self.calls.append(("reviewer", reserved_session_id, payload.content))
        session = await self.s.store.create_session(
            connector_id=payload.connectorId,
            project_id=payload.projectId,
            user_id=user_id,
            runtime=payload.runtime,
            runtime_id=payload.runtimeId,
            external_session_id="native-" + reserved_session_id,
            cwd=payload.cwd,
            title=payload.title,
            takeover=True,
            session_id=reserved_session_id,
        )
        self.review_count += 1
        command = ReviewTestCommand(
            command="printf reviewed", timeoutSeconds=5
        ).invocation()
        result = await asyncio.to_thread(
            subprocess.run,
            command,
            check=False,
            shell=True,
            cwd=payload.cwd,
            capture_output=True,
            text=True,
            timeout=12,
        )
        await self.item(
            session.id,
            "test-" + session.id,
            "tool",
            "tool",
            {
                "kind": "command",
                "command": command,
                "exitCode": result.returncode,
                "output": result.stdout,
            },
        )
        issues = (
            [
                {
                    "id": "one",
                    "file": "file.txt",
                    "line": 1,
                    "evidence": "base",
                    "reproduce": "read file.txt line 1",
                    "summary": "needs improvement",
                }
            ]
            if self.review_count == 1 or self.always_changes
            else []
        )
        report = {
            "verdict": "changes" if issues else "pass",
            "score": {"correctness": 3, "safety": 3, "tests": 3, "maintainability": 4},
            "tests": [{"command": command}],
            "issues": issues,
        }
        if self.bad_report:
            report["issues"][0].pop("evidence")
        await self.item(
            session.id,
            "report-" + session.id,
            "message",
            "assistant",
            {"text": "```aa-review\n" + json.dumps(report) + "\n```"},
        )
        return {"session": session}

    async def send_message(self, sid, payload, *, user_id, automation=False):
        self.calls.append(
            ("author" if sid == self.s.sid else "reviewer", sid, payload.content)
        )
        if sid == self.s.sid and "aa-response" in payload.content:
            response = {
                "responses": [
                    {
                        "id": "one",
                        "decision": "reject" if self.reject else "accept",
                        "evidence": "alternate verified design" if self.reject else "",
                    }
                ],
                "summary": "consensus produced; disputes separate",
            }
            await self.item(
                sid,
                "response-" + str(len(self.calls)),
                "message",
                "assistant",
                {"text": "```aa-response\n" + json.dumps(response) + "\n```"},
            )
        return SimpleNamespace(ok=True)


@pytest.fixture
def setup(task_setup, monkeypatch):
    s = task_setup
    public = Path(tempfile.mkdtemp(prefix="aa-review-source-", dir="/var/tmp"))
    s.repo = public / "repo"
    s.repo.mkdir()
    from connector.local import worktrees

    for args in [
        ("init",),
        ("config", "user.name", "Test"),
        ("config", "user.email", "test@localhost"),
    ]:
        worktrees.git(s.repo, *args)
    (s.repo / "file.txt").write_text("base\n")
    worktrees.git(s.repo, "add", ".")
    worktrees.git(s.repo, "commit", "-m", "base")
    s.rpc.repo = s.repo
    row = create(s)
    row = asyncio.run(s.svc.start(row["id"], 0, user_id=s.user_id))
    s.sid = row["candidates"][0]["sessionId"]
    s.root = Path(row["paths"][0])
    s.ai = AI(s)
    s.points = Points(s.root)
    if os.environ.get("AA_REVIEW_REAL_CHECKPOINTS") == "1":
        from agent_server.services.checkpoints import CheckpointService

        monkeypatch.setenv("AGENT_CONNECTOR_DATA_DIR", str(public / "connector-data"))
        s.points = CheckpointService(s.store, s.rpc, s.ai)
    s.rpc_calls = []
    from connector.local import review_loop

    monkeypatch.setattr(review_loop, "account", lambda runtime: "65534")

    async def request(connector, method, params, **kwargs):
        s.rpc_calls.append((method, params))
        if method.startswith("checkpoint."):
            from connector.local import checkpoints

            return await asyncio.to_thread(
                checkpoints.dispatch, method.split(".", 1)[1], params
            )
        if method.startswith("review."):
            return await asyncio.to_thread(
                review_loop.dispatch, method.split(".")[1], params
            )
        if method == "history.cleanup.prepare":
            return {"receipt": "test"}
        if method.startswith("history.cleanup."):
            return {"complete": True}
        raise AssertionError(method)

    async def runtimes(*args, **kwargs):
        return [
            {
                "runtimeType": runtime,
                "runtimeId": runtime,
                "available": True,
                "name": runtime,
            }
            for runtime in ["codex", "claude", "dsh"]
        ]

    monkeypatch.setattr(s.store, "list_device_runtimes", runtimes)
    s.rpc.request = request
    s.loop = ReviewLoopService(s.store, s.rpc, s.ai, s.points)
    s.client.app.state.review_factory = lambda: s.loop
    yield s
    owned = {
        (params["loopId"], params["round"])
        for method, params in s.rpc_calls
        if method == "review.prepare"
    }
    for identifier, round in owned:
        asyncio.run(
            request("", "review.cleanup", {"loopId": identifier, "round": round})
        )
    shutil.rmtree(public)


def enabled(s, **values):
    return asyncio.run(
        s.loop.enable(
            s.sid,
            Enable(
                operationId="review-enable-001",
                tests=[ReviewTestCommand(command="printf reviewed", timeoutSeconds=5)],
                **values,
            ),
            user_id=s.user_id,
        )
    )


def step(s, row, count=1):
    for _ in range(count):
        asyncio.run(s.loop.step(row["id"], user_id=s.user_id))
    return asyncio.run(s.store.get_review_loop(row["id"], user_id=s.user_id))


def test_full_cycle_changes_then_pass_checkpoints_usage_and_never_merge(setup):
    s = setup
    row = step(s, enabled(s), 5)
    assert row.get("outcome") == "pass", (
        row.get("error"),
        row["stage"],
        row["state"],
        row.get("pauseReason"),
    )
    assert not row["enabled"] and len(row["history"]) == 2
    assert row["history"][0]["consensus"] and row["history"][1]["consensus"]
    assert [
        point["reviewRound"]
        for point in asyncio.run(s.points.list_for_round(s.sid, user_id=s.user_id))
    ] == [1, 2]
    (s.root / "file.txt").write_text("after")
    asyncio.run(
        s.points.restore_for_round(s.sid, 1, "test-rollback", user_id=s.user_id)
    )
    assert (s.root / "file.txt").read_text() == "base\n"
    assert len(row["usageLinks"]) == 3 and all(
        link["reviewerSessionId"] for link in row["usageLinks"]
    )
    assert not any("merge" in method for method, _ in s.rpc_calls)
    assert (
        asyncio.run(s.store.get_session(s.sid, user_id=s.user_id)).reviewState
        == "pending_review"
    )


def test_pairing_rejects_same_ai_family(setup):
    with pytest.raises(ValueError, match="different AI"):
        enabled(setup, reviewer={"runtime": "codex", "runtimeId": "codex"})


def test_report_without_evidence_is_not_adopted(setup):
    s = setup
    s.ai.bad_report = True
    row = step(s, enabled(s), 2)
    assert (
        row["error"].startswith("report_rejected")
        and row["history"] == []
        and row["state"] == "reviewing"
    )


def test_round_limit_disputes_and_consensus_not_blocked(setup):
    s = setup
    s.ai.always_changes = True
    s.ai.reject = True
    row = step(s, enabled(s, maxRounds=1), 3)
    assert row["state"] == "decision_required" and row["pauseReason"] == "rounds"
    assert (
        row["history"][0]["disputes"]
        and row["history"][0]["summary"]
        and 1 in s.points.points
    )


def test_total_fuse_user_interjection_resets_and_continues(setup):
    s = setup
    s.ai.bad_report = True
    row = step(s, enabled(s, maxExchanges=1), 3)
    assert row["pauseReason"] == "exchanges" and row["exchanges"] == 1, row
    asyncio.run(s.store.note_review_user(s.sid))
    s.ai.bad_report = False
    row = step(s, row)
    assert row["enabled"] and row["state"] == "reviewing" and row["exchanges"] == 1, row


def test_public_entry_feedback_and_owner_checks(setup):
    s = setup
    response = s.client.post(
        f"/api/v2/sessions/{s.sid}/review-loop",
        headers=s.headers,
        json={
            "operationId": "review-api-001",
            "tests": [{"command": "printf reviewed", "timeoutSeconds": 5}],
        },
    )
    assert response.status_code == 200, response.text
    status = s.client.get(f"/api/v2/sessions/{s.sid}/review-loop", headers=s.headers)
    assert status.status_code == 200 and all(
        item["runtime"] != "codex" for item in status.json()["reviewers"]
    )
    response = s.client.post(
        f"/api/v2/sessions/{s.sid}/review-feedback",
        headers=s.headers,
        json={
            "operationId": "inline-test-001",
            "source": "inline",
            "content": "file.txt:1 please fix",
        },
    )
    assert response.status_code == 200 and s.ai.calls[-1][1] == s.sid
    with pytest.raises(KeyError):
        asyncio.run(s.loop.get(s.sid, user_id="other"))


def test_report_requires_real_native_test_receipts(setup):
    s = setup
    row = step(s, enabled(s))
    report = Report(
        verdict="pass",
        score={"correctness": 3, "safety": 3, "tests": 3, "maintainability": 4},
        tests=[{"itemId": "invented"}],
        issues=[],
    )
    with pytest.raises(ValueError, match="native tool"):
        asyncio.run(s.loop.verify_tests(row, report))


def test_disputed_response_does_not_block_consensus_marker_and_next_review(setup):
    s = setup
    s.ai.reject = True
    row = step(s, enabled(s), 5)
    assert row["outcome"] == "pass" and row["history"][0]["disputes"]
    items = asyncio.run(s.loop.items(s.sid))
    assert any(
        item.type == "system" and item.content.get("code") == "review_consensus"
        for item in items
    )


def test_feedback_retry_does_not_duplicate_author_turn(setup):
    from agent_server.core.review_loop import Feedback

    s = setup
    payload = Feedback(
        operationId="ci-feedback-001", source="ci", content="tests failed"
    )
    for _ in range(2):
        assert (
            asyncio.run(s.loop.feedback(s.sid, payload, user_id=s.user_id))["status"]
            == "sent"
        )
    assert len(s.ai.calls) == 1


def test_control_cannot_bypass_fuse_or_select_same_family(setup):
    from agent_server.core.review_loop import Control

    s = setup
    s.ai.always_changes = True
    step(s, enabled(s, maxRounds=1), 3)
    with pytest.raises(ValueError, match="stronger reviewer"):
        asyncio.run(
            s.loop.control(
                s.sid,
                Control(operationId="resume-loop-001", action="resume"),
                user_id=s.user_id,
            )
        )
    with pytest.raises(ValueError, match="different AI"):
        asyncio.run(
            s.loop.control(
                s.sid,
                Control(
                    operationId="upgrade-loop-001",
                    action="upgrade",
                    reviewer={
                        "runtime": "codex",
                        "runtimeId": "codex",
                        "selections": {"model": "strong"},
                    },
                    modelRank=2,
                ),
                user_id=s.user_id,
            )
        )
    resumed = asyncio.run(
        s.loop.control(
            s.sid,
            Control(
                operationId="decide-loop-001",
                action="decide",
                decision="accept alternative",
            ),
            user_id=s.user_id,
        )
    )
    assert resumed["enabled"] and resumed["exchanges"] == 0


def test_unknown_delivery_is_not_replayed_on_restart(setup):
    s = setup
    row = enabled(s)
    row["current"] = {"delivery": "dispatching"}
    asyncio.run(s.store.save_review_loop(row))
    row = step(s, row, 2)
    assert row["pauseReason"] == "delivery_unknown" and not s.ai.calls


def test_enable_retry_does_not_overwrite_inflight_state(setup):
    s = setup
    row = enabled(s)
    row["current"] = {"delivery": "dispatching"}
    asyncio.run(s.store.save_review_loop(row))
    repeated = enabled(s)
    assert repeated["current"]["delivery"] == "dispatching"
    assert not s.ai.calls


def test_active_review_blocks_source_deletion_until_cleanup(setup):
    from agent_server.core.history_deletion import HistoryDeletionConflict
    from agent_server.core.review_loop import Control

    s = setup
    step(s, enabled(s))
    with pytest.raises(HistoryDeletionConflict) as error:
        asyncio.run(
            s.store.history_deletion_target(s.sid, user_id=s.user_id, project=False)
        )
    assert error.value.detail["code"] == "review_loop_active"
    asyncio.run(
        s.loop.control(
            s.sid,
            Control(operationId="stop-loop-001", action="stop"),
            user_id=s.user_id,
        )
    )
    assert asyncio.run(
        s.store.history_deletion_target(s.sid, user_id=s.user_id, project=False)
    )[1] == [s.sid]


def test_partial_acceptance_appears_in_consensus_and_disputes(setup):
    from agent_server.core.review_loop import AuthorResponse

    s = setup
    row = step(s, enabled(s), 2)
    response = AuthorResponse(
        responses=[
            {"id": "one", "decision": "partial", "evidence": "only subset reproduced"}
        ],
        summary="partial consensus",
    )
    asyncio.run(s.loop.finish(row, row["current"]["report"], response))
    saved = asyncio.run(s.store.get_review_loop(row["id"], user_id=s.user_id))
    assert saved["history"][0]["consensus"] and saved["history"][0]["disputes"]


def test_missing_checkpoint_dependency_fails_before_paid_start(setup, monkeypatch):
    import builtins

    original = builtins.__import__

    def missing(name, *args, **kwargs):
        if name == "agent_server.services.checkpoints":
            raise ImportError("not integrated")
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", missing)
    s = setup
    service = ReviewLoopService(s.store, s.rpc, s.ai)
    with pytest.raises(ValueError, match="dependency_unavailable"):
        asyncio.run(
            service.enable(
                s.sid,
                Enable(
                    operationId="review-missing-001",
                    tests=[{"command": "printf reviewed", "timeoutSeconds": 5}],
                ),
                user_id=s.user_id,
            )
        )
    assert not s.ai.calls


def test_native_user_interjection_without_api_hook_resets_budget(setup):
    s = setup
    s.ai.bad_report = True
    row = step(s, enabled(s, maxExchanges=1), 3)
    assert row["pauseReason"] == "exchanges"
    asyncio.run(
        s.ai.item(
            s.sid,
            "native-user",
            "message",
            "user",
            {"text": "continue with corrected evidence"},
        )
    )
    s.ai.bad_report = False
    row = step(s, row)
    assert row["enabled"] and row["exchanges"] == 1


def test_pass_is_notice_only_and_does_not_restart_author(setup):
    s = setup
    row = step(s, enabled(s), 5)
    assert row["outcome"] == "pass"
    assert len([call for call in s.ai.calls if call[0] == "author"]) == 1
    assert any(
        item.content.get("code") == "review_feedback" and "PASS" in item.content["text"]
        for item in asyncio.run(s.loop.items(s.sid))
    )


@pytest.mark.parametrize("command", [" ", "\x00"])
def test_review_requires_executable_test_command(command):
    with pytest.raises(ValueError, match="nonempty test command"):
        ReviewTestCommand(command=command, timeoutSeconds=10)
