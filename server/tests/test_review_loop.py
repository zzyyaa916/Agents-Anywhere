import asyncio
import json
import os
import shutil
import subprocess
import sys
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
        self.root, self.points, self.baselines = root, {}, {}

    async def begin_review(self, session_id, loop_id, *, user_id):
        from connector.local import worktrees as wt

        self.baselines.setdefault(loop_id, wt.snapshot(self.root))

    async def preflight_for_round(
        self, session_id, operation_id, round, *, loop_id, user_id
    ):
        self.baseline({"loopId": loop_id, "reviewRound": round})
        return {"ready": True}

    def baseline(self, params):
        from connector.local import worktrees as wt

        loop, round = params["loopId"], params["reviewRound"]
        common = Path(
            wt.git(self.root, "rev-parse", "--git-common-dir").decode().strip()
        )
        if not common.is_absolute():
            common = (self.root / common).resolve()
        return common, self.baselines[loop] if round == 1 else self.points[
            (loop, round - 1)
        ]["commit"]

    async def create_for_round(
        self, session_id, operation_id, round, *, loop_id, user_id, name=None
    ):
        from connector.local import worktrees as wt

        key = (loop_id, round)
        self.points.setdefault(
            key,
            {
                "id": f"cp-{loop_id}-{round}",
                "source": "review",
                "reviewRound": round,
                "loopId": loop_id,
                "commit": wt.snapshot(self.root),
                "files": {
                    str(p.relative_to(self.root)): p.read_bytes()
                    for p in self.root.rglob("*")
                    if p.is_file() and ".git" not in p.relative_to(self.root).parts
                },
            },
        )
        return self.points[key]

    async def list_for_round(self, session_id, round=None, *, loop_id, user_id):
        return [
            p
            for (loop, n), p in self.points.items()
            if loop == loop_id and (round is None or n == round)
        ]

    async def get_for_round(self, session_id, round, *, loop_id, user_id):
        return self.points[(loop_id, round)]

    async def restore_for_round(
        self, session_id, round, operation_id, *, loop_id, user_id
    ):
        for name, data in self.points[(loop_id, round)]["files"].items():
            (self.root / name).write_bytes(data)
        return self.points[(loop_id, round)]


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
    if isinstance(s.points, Points):
        monkeypatch.setitem(
            sys.modules,
            "connector.local.checkpoints",
            SimpleNamespace(review_baseline=s.points.baseline),
        )
    s.rpc_calls = []
    from connector.local import review_loop

    monkeypatch.setattr(review_loop, "account", lambda runtime: "65534")

    async def request(connector, method, params, **kwargs):
        s.rpc_calls.append((method, params))
        if method.startswith("checkpoint."):
            from unittest.mock import AsyncMock

            from connector.server.runtime_rpc import RuntimeRpcHandler

            session = await s.store.get_session(params["sessionId"])
            handler = object.__new__(RuntimeRpcHandler)
            handler._resolve_agent_runtime = lambda _: SimpleNamespace(
                get_session_state=AsyncMock(
                    return_value=SimpleNamespace(status=session.status)
                )
            )
            assert handler.supports(method)
            return await handler.dispatch(method, params)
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
                authorization="button",
                **({"reviewer": {"runtime": "claude", "runtimeId": "claude"}} | values),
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
        for point in asyncio.run(
            s.points.list_for_round(s.sid, loop_id=row["id"], user_id=s.user_id)
        )
    ] == [1, 2]
    (s.root / "file.txt").write_text("after")
    asyncio.run(
        s.points.restore_for_round(
            s.sid, 1, "test-rollback", loop_id=row["id"], user_id=s.user_id
        )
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
        and asyncio.run(
            s.points.get_for_round(s.sid, 1, loop_id=row["id"], user_id=s.user_id)
        )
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
            "authorization": "button",
            "reviewer": {"runtime": "claude", "runtimeId": "claude"},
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
                    authorization="button",
                    reviewer={"runtime": "claude", "runtimeId": "claude"},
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


def test_round_fuse_user_message_clears_both_budgets_and_resumes(setup):
    s = setup
    s.ai.always_changes = True
    row = step(s, enabled(s, maxRounds=1), 3)
    assert row["pauseReason"] == "rounds" and row["segmentRounds"] == 1
    asyncio.run(s.store.note_review_user(s.sid))
    row = step(s, row)
    assert row["enabled"] and row["state"] == "reviewing"
    assert row["segmentRounds"] == 0 and row["exchanges"] == 1


def test_preflight_failure_never_starts_or_charges_reviewer(setup, monkeypatch):
    from unittest.mock import AsyncMock

    s = setup
    row = enabled(s)
    monkeypatch.setattr(
        s.points,
        "preflight_for_round",
        AsyncMock(side_effect=ValueError("archive capacity exhausted")),
    )
    row = step(s, row)
    assert row["pauseReason"] == "error" and "capacity" in row["error"]
    assert s.ai.calls == []
    assert not any(method == "review.prepare" for method, _ in s.rpc_calls)


def test_two_loops_on_same_session_each_finish_two_rounds(setup):
    s = setup
    first = step(s, enabled(s), 5)
    assert first["outcome"] == "pass" and len(first["history"]) == 2
    s.ai.review_count = 0
    second = asyncio.run(
        s.loop.enable(
            s.sid,
            Enable(
                operationId="second-loop-001",
                authorization="button",
                reviewer={"runtime": "claude", "runtimeId": "claude"},
                tests=[ReviewTestCommand(command="printf reviewed", timeoutSeconds=5)],
            ),
            user_id=s.user_id,
        )
    )
    calls = len(s.ai.calls)
    asyncio.run(s.store.note_review_user(s.sid))
    step(s, first)
    assert len(s.ai.calls) == calls
    assert (
        asyncio.run(s.store.session_review_loop(s.sid, user_id=s.user_id))["id"]
        == second["id"]
    )
    second = step(s, second, 5)
    assert second["outcome"] == "pass" and len(second["history"]) == 2, second.get(
        "error"
    )
    for state in [first, second]:
        points = asyncio.run(
            s.points.list_for_round(s.sid, loop_id=state["id"], user_id=s.user_id)
        )
        assert [p["reviewRound"] for p in points] == [1, 2]
        assert all(p["loopId"] == state["id"] for p in points)
    assert first["history"][0]["checkpointId"] != second["history"][0]["checkpointId"]


def test_user_can_continue_past_round_ten_without_lifetime_fuse(setup):
    s = setup
    s.ai.always_changes = True
    row = enabled(s, maxRounds=1)
    for n in range(1, 12):
        if n > 1:
            asyncio.run(s.store.note_review_user(s.sid))
        row = step(s, row, 3)
        assert len(row["history"]) == n and row["pauseReason"] == "rounds", row.get(
            "error"
        )
    asyncio.run(s.store.note_review_user(s.sid))
    row = step(s, row)
    assert row["round"] == 12 and row["enabled"] and row["segmentRounds"] == 0


def test_upgrade_only_changes_dsh_to_stronger_other_family_and_rejects_rank(setup):
    from agent_server.core.review_loop import Control

    s = setup
    s.ai.always_changes = True
    row = step(
        s, enabled(s, maxRounds=1, reviewer={"runtime": "dsh", "runtimeId": "dsh"}), 3
    )
    with pytest.raises(ValueError):
        Control(operationId="rank-forged-001", action="upgrade", modelRank=2)
    with pytest.raises(ValueError, match="different stronger AI family"):
        asyncio.run(
            s.loop.control(
                s.sid,
                Control(
                    operationId="same-family-001",
                    action="upgrade",
                    reviewer={
                        "runtime": "dsh",
                        "runtimeId": "dsh",
                        "selections": {"model": "other"},
                    },
                ),
                user_id=s.user_id,
            )
        )
    row = asyncio.run(
        s.loop.control(
            s.sid,
            Control(
                operationId="stronger-family-001",
                action="upgrade",
                reviewer={"runtime": "claude", "runtimeId": "claude"},
            ),
            user_id=s.user_id,
        )
    )
    assert row["enabled"] and row["reviewer"]["runtime"] == "claude"
    asyncio.run(
        s.loop.control(
            s.sid,
            Control(operationId="stop-upgraded-001", action="stop"),
            user_id=s.user_id,
        )
    )
    with pytest.raises(ValueError, match="only a DSH"):
        asyncio.run(
            s.loop.control(
                s.sid,
                Control(
                    operationId="same-claude-model",
                    action="upgrade",
                    reviewer={
                        "runtime": "claude",
                        "runtimeId": "claude",
                        "selections": {"model": "other"},
                    },
                ),
                user_id=s.user_id,
            )
        )


def test_each_round_diff_uses_opening_then_previous_checkpoint_tree(setup):
    from connector.local import worktrees as wt

    s = setup
    row = enabled(s)
    (s.root / "committed.txt").write_text("committed first round\n")
    wt.git(s.root, "add", "committed.txt")
    wt.git(
        s.root,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@localhost",
        "commit",
        "-m",
        "committed author change",
    )
    (s.root / "untracked.txt").write_text("uncommitted first round\n")
    row = step(s, row)
    diff = row["current"]["diff"]
    assert "committed.txt" in diff and "untracked.txt" in diff
    row = step(s, row, 2)
    assert len(row["history"]) == 1
    (s.root / "next.txt").write_text("second round\n")
    wt.git(s.root, "add", "next.txt")
    wt.git(
        s.root,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@localhost",
        "commit",
        "-m",
        "second committed change",
    )
    row = step(s, row)
    assert "next.txt" in row["current"]["diff"]
    assert (
        "committed.txt" not in row["current"]["diff"]
        and "untracked.txt" not in row["current"]["diff"]
    )


@pytest.mark.skipif(
    os.environ.get("AA_REVIEW_REAL_CHECKPOINTS") != "1",
    reason="requires temporary composition with real checkpoints",
)
def test_real_checkpoint_capacity_fail_fast_before_any_paid_call(setup, monkeypatch):
    from connector.local import checkpoints

    s = setup
    row = enabled(s)
    monkeypatch.setattr(checkpoints, "MAX_POINTS", 0)
    row = step(s, row)
    assert "50" in row["error"] and row["pauseReason"] == "error"
    assert s.ai.calls == [] and not any(
        method == "review.prepare" for method, _ in s.rpc_calls
    )


def test_only_explicit_start_and_message_priority(setup):
    s = setup
    path = f"/api/v2/sessions/{s.sid}"
    reviewer = {"runtime": "claude", "runtimeId": "claude"}
    request = {
        "operationId": "unauthorized-start",
        "tests": [{"command": "true", "timeoutSeconds": 5}],
    }
    for missing in ({}, {"reviewer": reviewer}, {"authorization": "button"}):
        assert (
            s.client.post(
                path + "/review-loop", headers=s.headers, json=request | missing
            ).status_code
            == 409
        )
    assert (
        s.client.post(
            path + "/review-loop",
            headers=s.headers,
            json=request
            | {
                "authorization": "button",
                "reviewer": {"runtime": "codex", "runtimeId": "codex"},
            },
        ).status_code
        == 409
    )
    asyncio.run(
        s.ai.item(
            s.sid,
            "assistant-intent",
            "message",
            "assistant",
            {"text": "给 Claude 审核"},
        )
    )
    assert asyncio.run(s.loop.get(s.sid, user_id=s.user_id)) is None
    assert not s.ai.calls


@pytest.mark.parametrize(
    ("text", "mode"),
    [
        ("给 Claude Code 审核", "review"),
        ("给 DSH 审核前，请转发给 Claude 审核", "forward_review"),
        ("转给 Claude 审核", "forward_review"),
    ],
)
def test_user_message_authorizes_and_records_mode(setup, text, mode):
    s = setup
    path = f"/api/v2/sessions/{s.sid}"
    response = s.client.post(
        path + "/runtime/messages",
        headers=s.headers,
        json={"content": text, "clientMessageId": "review-trigger"},
    )
    assert response.status_code == 200, response.text
    loop = asyncio.run(s.loop.get(s.sid, user_id=s.user_id))
    assert loop["authorization"] == {"mode": mode, "reviewer": "claude", "text": text}
    assert any(mode in str(item.content) for item in asyncio.run(s.loop.items(s.sid)))
    assert not s.ai.calls
    response = s.client.post(
        path + "/review-loop/control",
        headers=s.headers,
        json={
            "action": "confirm_tests",
            "operationId": "confirm-tests-001",
            "tests": [{"command": "printf reviewed", "timeoutSeconds": 5}],
        },
    )
    assert response.status_code == 200, response.text
    row = step(s, loop)
    assert row["stage"] == "reviewer", row.get("error")
    if mode == "forward_review":
        assert text in str(s.ai.calls)


@pytest.mark.parametrize(
    ("steps", "kind", "action"), [(1, "quota", "replace"), (2, "balance", "stop")]
)
def test_quota_control_never_silently_resumes(setup, steps, kind, action):
    from agent_server.core.review_loop import Control

    s = setup
    before = step(s, enabled(s), steps)
    sid = before["current"]["reviewerSessionId"] if steps == 1 else s.sid
    participant = asyncio.run(s.store.get_session(sid))
    assert asyncio.run(s.store.interrupt_review_participant(participant, kind))
    assert (
        asyncio.run(
            s.store.register_auto_interruption(
                participant, kind, {}, {}, None, {"status": "running"}
            )
        )
        is None
    )
    calls = len(s.ai.calls)
    paused = step(s, before, 2)
    assert paused["question"] and paused["interruption"]["snapshot"]
    assert len(s.ai.calls) == calls
    for invalid in ("resume", "decide", "upgrade"):
        with pytest.raises(ValueError):
            asyncio.run(
                s.loop.control(
                    s.sid,
                    Control(action=invalid, operationId="invalid-action"),
                    user_id=s.user_id,
                )
            )
    result = asyncio.run(
        s.loop.control(
            s.sid,
            Control(
                action=action,
                operationId="choice-001",
                reviewer={"runtime": "dsh", "runtimeId": "dsh"},
            ),
            user_id=s.user_id,
        )
    )
    assert result["id"] == before["id"] and result["round"] == before["round"]
    if action == "stop":
        assert step(s, result, 2)["pauseReason"] == "interruption_cancelled"
        assert len(s.ai.calls) == calls
    else:
        assert result["segmentRounds"] == before["segmentRounds"]
        assert result["exchanges"] == before["exchanges"] + 1
        assert result["current"]["snapshot"] == paused["interruption"]["snapshot"]
        assert result["reviewer"]["runtime"] == "dsh"
        assert result["usageLinks"][-1]["loopId"] == before["id"]
