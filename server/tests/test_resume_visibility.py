"""Exercise terminal quota signals, recovery, native activity and both UI projections."""
import asyncio
import json
from contextlib import suppress
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from test_auto_resume import api, disable_worker, prepare, setup  # noqa: F401
from test_account_usage import KEY

from agent_server.api.auto_resume import service
from agent_server.core.account_usage import ClaudeUsageEvent
from agent_server.core.auto_resume import RESUME_POLICIES, ResumePolicy, interruption
from agent_server.services.auto_resume.service import run_auto_resumes
from agent_server.deps import get_connector_ingest_service
from agent_server.services.account_usage import AccountUsageService
from agent_server.services.dsh_balance import DshBalanceService


@pytest.mark.parametrize("runtime", ["codex", "claude", "dsh", "future_ai"])
def test_auto_resume_visible_in_original_session_and_board(setup, runtime, monkeypatch):
    from connector.runtime_protocol.models import RuntimeTimelineItem
    from connector.server.runtime_host import ConnectorRuntimeHost

    s = setup
    prepare(s, runtime)
    if runtime == "future_ai":
        # A runtime with no verifier cannot opt in through a metadata flag alone.
        response = s.client.get(f"/sessions/{s.sid}/auto-resume", headers=s.headers)
        assert response.json()["available"] is False
        assert interruption(runtime, {"quotaLimited": True}, None) is None

        async def verify(rpc, session, quota):
            assert session.id == s.sid and quota["externalSessionId"] == thread
            return remaining > 0

        monkeypatch.setitem(RESUME_POLICIES, runtime, ResumePolicy(verify))
    state = s.client.app.state
    scope = SimpleNamespace(app=s.client.app)
    ingest = get_connector_ingest_service(scope)
    broker = state.timeline_broker
    dashboard = AsyncMock(wraps=broker.publish_dashboard)
    monkeypatch.setattr(broker, "publish_dashboard", dashboard)
    publish = AsyncMock(wraps=broker.publish)
    monkeypatch.setattr(broker, "publish", publish)
    thread = "native-original"
    phase = "error"
    remaining = 0
    sends = []
    previous = s.rpc.request.side_effect

    def timestamp(seconds=0):
        return datetime.fromtimestamp(s.clock[0] + seconds, UTC).isoformat()

    def windows():
        return [{"kind": "five_hour", "remainingPercent": remaining, "usedPercent": 100-remaining,
                 "resetsAt": timestamp(3600), "windowDurationMins": 300}]

    async def claude_sample():
        await s.store.record_claude_usage_event(s.device, ClaudeUsageEvent(
            runtimeId="claude", accountKey=KEY, eventId=f"{remaining:032x}", windows=windows()
        ), received_at=s.clock[0])

    async def request(device, method, params, **kwargs):
        if method == "session.state":
            return {"state": {"sessionId": s.sid, "runtime": runtime, "runtimeId": runtime,
                              "externalSessionId": thread, "status": phase}}
        if method == "accountUsage.resume":
            return {"runtime": "codex", "accountKey": KEY, "stale": False,
                    "fetchedAt": timestamp(), "windows": windows()}
        if method == "accountUsage.balance":
            return {"status": "available" if remaining else "insufficient", "accountKey": KEY,
                    "balances": [{"currency": "CNY", "total": str(remaining)}]}
        if method == "session.send_message":
            sends.append((device, params["sessionId"], params["externalSessionId"]))
            return {"accepted": True}
        return await previous(device, method, params, **kwargs)

    s.rpc.request.side_effect = request
    del s.runs._read_runtime_status
    s.svc.usage = AccountUsageService(s.store, s.rpc, clock=lambda: s.clock[0])
    s.svc.usage.probe_connector_id = None
    s.svc.balance = DshBalanceService(s.store, s.rpc)
    s.svc.confirm_balance = service(scope).confirm_balance
    s.svc.publish = broker.publish

    async def notify(method, params):
        if method in {"session.state.updated", "timeline.itemUpsert"}:
            await ingest.handle_notification_message(connector_id=s.device, method=method, params=params)

    host = ConnectorRuntimeHost(s.device, notify, AsyncMock())
    monkeypatch.setattr("connector.server.runtime_host.time", SimpleNamespace(time=lambda: s.clock[0]))

    def clocks():
        return [item["content"] for item in chat()["timeline"]["items"]
                if item["content"].get("kind") == "turn_timing"]

    async def emit(status, error=None):
        await host.session_state_update(
            s.sid, runtime, external_session_id=thread, status=status, error=error,
            metadata={"runtimeId": runtime, **({"quotaLimited": True} if error and runtime == "future_ai" else {})},
        )

    async def tick():
        s.clock[0] += 301
        for event_id in await s.store.due_auto_resumes(s.clock[0]):
            await s.svc.step(event_id)
        return (await s.store.auto_resume_view(s.sid))["pending"]["state"]

    def board_card():
        response = s.client.get("/api/v2/task-groups/board", headers=s.headers)
        assert response.status_code == 200
        return next((col["state"], card) for col in response.json()["columns"]
                    for card in col["cards"] if card["id"] == s.sid)

    def chat():
        response = s.client.get(f"/sessions/{s.sid}/snapshot", headers=s.headers)
        assert response.status_code == 200
        return response.json()

    if runtime == "claude":
        asyncio.run(claude_sample())
    toggle = f"/sessions/{s.sid}/auto-resume"
    for enabled in (False, True):
        changed = s.client.patch(toggle, headers=s.headers, json={"enabled": enabled})
        assert changed.status_code == 200 and changed.json()["enabled"] is enabled
    original = s.clock[0]
    asyncio.run(emit("running"))
    s.clock[0] += 8
    assert board_card()[0] == "running"
    asyncio.run(emit("error", {"code": "ACCOUNT_QUOTA" if runtime == "dsh" else "usage_limit_reached"}))
    stopped, = clocks()
    assert stopped["interrupted"] and stopped["completedAt"] - stopped["startedAt"] == 8000
    assert asyncio.run(tick()) == "waiting"
    state_name, card = board_card()
    assert not sends and card["automaticColumn"] == "todo" and state_name != "running"
    assert "resumeState" not in card and card["sessionId"] == s.sid
    config = s.client.get(f"/sessions/{s.sid}/auto-resume", headers=s.headers).json()
    assert config["enabled"] and config["available"]
    assert config["pending"]["type"] == ("balance" if runtime == "dsh" else "quota")
    assert chat()["session"]["status"] != "running"
    remaining = 80
    if runtime == "claude":
        asyncio.run(claude_sample())
    async def wait_for_background_worker():
        # Exercise the real background loop; no manual message or POST from the UI.
        s.clock[0] += 301
        worker = asyncio.create_task(run_auto_resumes(lambda: s.svc))
        try:
            async with asyncio.timeout(10):
                while True:
                    pending = (await s.store.auto_resume_view(s.sid))["pending"]
                    if pending["state"] == "sent":
                        break
                    await asyncio.sleep(0.05)
        finally:
            worker.cancel()
            with suppress(asyncio.CancelledError):
                await worker

    asyncio.run(wait_for_background_worker())
    assert sends == [(s.device, s.sid, thread)]
    # Delivery alone is not evidence that the runtime has started.
    assert board_card()[1]["automaticColumn"] == "todo"
    assert chat()["session"]["status"] != "running"
    dashboard.reset_mock()
    publish.reset_mock()
    assert clocks() == [stopped]
    phase = "running"
    asyncio.run(emit(phase))
    assert dashboard.await_count >= 1
    assert any(c.args[1].get("runtimeState", {}).get("status") == "running"
               for c in publish.await_args_list)
    first, second = clocks()
    assert first == stopped and second["startedAt"] == int(s.clock[0] * 1000)
    assert second["startedAt"] > int((original + 600) * 1000) and second.get("completedAt") is None
    current = chat()
    assert current["session"]["status"] == "running"
    assert current["state"]["status"] == "running"
    state_name, card = board_card()
    assert state_name == "running" and card["automaticColumn"] == "doing"
    assert "resumeState" not in card and card["sessionId"] == s.sid
    # Native agents may resume without echoing a user message. Both live events
    # and a fresh snapshot must show their new output in this same conversation.
    async def publish_reply():
        for seq, kind, role, content in [
            (100, "tool", "tool", {"kind": "command", "command": "pwd", "exitCode": 0}),
            (101, "message", "assistant", {"text": "已继续处理原任务"}),
        ]:
            await host.timeline_item_upsert(RuntimeTimelineItem(
                id=f"continued-{seq}", session_id=s.sid, type=kind, status="done",
                order_seq=seq, content_hash=f"continued-{seq}", role=role, content=content,
                source={"runtime": runtime, "runtimeId": runtime, "sessionId": thread},
            ))

    # Buffered timeline items use the pre-encoded broker path, unlike state events.
    messages = AsyncMock(wraps=broker.publish_message)
    monkeypatch.setattr(broker, "publish_message", messages)
    s.client.portal.call(publish_reply)
    live_ids = {item["id"] for call in messages.await_args_list if call.args[0] == s.sid
                for item in json.loads(call.args[1]).get("items", [])}
    assert {"continued-100", "continued-101"} <= live_ids
    saved = {item["id"]: item["content"] for item in chat()["timeline"]["items"]}
    assert saved["continued-100"]["command"] == "pwd"
    assert saved["continued-101"]["text"] == "已继续处理原任务"
    s.clock[0] += 5
    asyncio.run(host.session_turn_ended(s.sid, runtime, external_session_id=thread))
    first, second = clocks()
    assert first == stopped and second["completedAt"] - second["startedAt"] == 5000
    phase = "idle"
    asyncio.run(emit(phase))
    assert chat()["session"]["status"] == "idle"
    assert any(item["id"] == "continued-101" for item in chat()["timeline"]["items"])
    assert board_card()[1]["automaticColumn"] != "doing"
    asyncio.run(tick())
    assert len(sends) == 1


@pytest.mark.parametrize("runtime", ["codex", "claude", "dsh"])
def test_inactive_worker_never_claims_auto_resume_is_available(setup, runtime):
    s = setup
    prepare(s, runtime)
    path = f"/sessions/{s.sid}/auto-resume"
    assert s.client.get(path, headers=s.headers).json()["available"]
    state = s.client.app.state
    original = state.auto_resume_task
    try:
        for worker in (None, SimpleNamespace(done=lambda: True)):
            state.auto_resume_task = worker
            data = s.client.get(path, headers=s.headers).json()
            assert data["enabled"] and not data["available"]
            assert data["reason"] == "服务端自动续跑任务未运行"
    finally:
        state.auto_resume_task = original
