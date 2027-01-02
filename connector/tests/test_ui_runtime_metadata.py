import asyncio
from types import SimpleNamespace

from connector.core.config import ConnectorConfig
from connector.core.json_kv import JsonKeyValueStore
from connector.local import skills
from connector.runtime_protocol import RuntimeTimelineItem
from connector.runtimes.claude.sdk.events import context_usage_from_message
from connector.server.enrollment import save_enrollment_config
from connector.server.runtime_host import ConnectorRuntimeHost


def test_observed_turn_timing_is_persisted_as_one_updated_timeline_item():
    async def run():
        events = []

        async def notify(method, params):
            events.append((method, params))

        host = ConnectorRuntimeHost("device", notify, None)
        await host.session_state_update(
            "session", "codex", status="running", metadata={"turnId": "turn-1"}
        )
        # Native identity binding and an approval round trip do not start a new turn.
        await host.session_state_update(
            "session",
            "codex",
            status="running",
            external_session_id="native",
            metadata={"turnId": "turn-1"},
        )
        await host.session_state_update(
            "session", "codex", status="waiting_approval", external_session_id="native"
        )
        await host.session_state_update(
            "session", "codex", status="running", external_session_id="native"
        )
        # Some interim status notifications omit the external session id.
        await host.session_state_update("session", "codex", status="running")
        await host.session_turn_ended(
            "session", "codex", external_session_id="native", turn_id="turn-1"
        )
        markers = [p["item"] for m, p in events if m == "timeline.itemUpsert"]
        assert len(markers) == 2 and markers[0]["id"] == markers[1]["id"]
        first, last = markers[0]["content"], markers[1]["content"]
        assert first["completedAt"] is None
        assert last["completedAt"] >= last["startedAt"]
        assert last["timestampSource"] == "connector_observed"
        assert "turnId" not in last  # Runtime turn identities still stay on the device.

    asyncio.run(run())


def test_skill_instructions_reach_runtime_but_user_timeline_keeps_original(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(skills, "connector_data_dir", lambda: tmp_path)
    path = tmp_path / "skills/ponytail"
    path.mkdir(parents=True)
    (path / "SKILL.md").write_text(
        "---\nname: ponytail\n---\nInternal skill instructions"
    )

    async def run():
        events = []

        async def notify(method, params):
            events.append((method, params))

        host = ConnectorRuntimeHost("device", notify, None)
        host._runtime_kv = JsonKeyValueStore(tmp_path / "messages.json")
        runtime = SimpleNamespace(host=host, skill_directories=list)
        expanded = skills.message_content(
            runtime,
            "User's task",
            ["ponytail"],
            session_id="session",
            client_message_id="message-1",
        )
        assert "Internal skill instructions" in expanded
        item = RuntimeTimelineItem(
            id="user-message",
            session_id="session",
            type="message",
            role="user",
            status="done",
            order_seq=1,
            content_hash="native-hash",
            content={
                "text": expanded,
                "metadata": {"attachments": [{"fileId": "file"}]},
            },
            source={"runtime": "codex", "clientMessageId": "message-1"},
        )
        await host.timeline_item_upsert(item)
        content = events[-1][1]["item"]["content"]
        assert content["text"] == "User's task"
        assert content["metadata"] == {
            "attachments": [{"fileId": "file"}],
            "skills": ["ponytail"],
        }

    asyncio.run(run())


def test_claude_context_is_latest_request_not_cumulative_cost():
    current = context_usage_from_message(
        {
            "model": "real-model",
            "usage": {
                "input_tokens": 10,
                "output_tokens": 5,
                "cache_read_input_tokens": 100,
                "cache_creation_input_tokens": 20,
            },
        },
        role="assistant",
    )
    assert current == {"used": 135, "size": None, "model": "real-model"}
    current = context_usage_from_message(
        {
            "usage": {"input_tokens": 9999999},
            "modelUsage": {
                "real-model": {"contextWindow": 123456},
                "other-model": {"contextWindow": 200000},
            },
        },
        current,
        role="result",
    )
    assert current["used"] == 135 and current["size"] == 123456
    changed = context_usage_from_message(
        {"model": "another-model", "usage": {"input_tokens": 20}},
        current,
        role="assistant",
    )
    assert changed["used"] == 20 and changed["size"] is None
    assert (
        context_usage_from_message(
            {"model": "fake", "usage": {"input_tokens": True}}, role="assistant"
        )
        is None
    )


def test_enrollment_config_is_private_and_cannot_overwrite(tmp_path):
    import pytest

    path = tmp_path / "connector.json"
    config = ConnectorConfig(
        server_url="https://server.invalid",
        connector_id="device",
        connector_token="fake-token",
    )
    save_enrollment_config(path, config)
    assert path.stat().st_mode & 0o077 == 0
    with pytest.raises(FileExistsError):
        save_enrollment_config(path, config)


def test_limit_stops_clock_once_and_only_new_execution_can_restart_it(monkeypatch):
    async def run():
        events = []
        now = 100
        monkeypatch.setattr("connector.server.runtime_host.time", SimpleNamespace(time=lambda: now))

        async def notify(method, params):
            if method == "timeline.itemUpsert":
                events.append(params["item"])

        host = ConnectorRuntimeHost("device", notify, None)

        async def state(status, turn, error=None):
            await host.session_state_update(
                "session", "codex", status=status, external_session_id="native",
                metadata={"turnId": turn}, error=error,
            )

        await state("running", "a")
        now += 8
        limit = {"code": "usage_limit_reached"}
        await state("error", "a", limit)
        now += 3600
        await state("error", "a", limit)
        await host.session_turn_ended("session", "codex", turn_id="a", outcome="failed")
        assert len(events) == 2 and events[0]["id"] == events[1]["id"]
        assert events[1]["content"]["completedAt"] == 108000
        await state("running", "b")
        await state("error", "a", limit)
        await host.session_turn_ended("session", "codex", turn_id="a", outcome="failed")
        await host.session_turn_ended("session", "codex", external_session_id="other")
        assert len(events) == 3 and events[-1]["id"] != events[0]["id"]
        now += 6
        await host.session_turn_ended("session", "codex", turn_id="b", outcome="failed")
        await state("error", "b", limit)
        final = events[-1]["content"]
        assert len(events) == 4 and final["interrupted"]
        assert final["completedAt"] - final["startedAt"] == 6000

    asyncio.run(run())
