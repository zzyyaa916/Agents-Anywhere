import asyncio
import json
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock

from connector.runtimes.custom_cli import configured_providers


def test_configured_stub_cli_runs_one_turn_and_reports_usage(tmp_path, monkeypatch):
    cli = tmp_path / "stub.py"
    cli.write_text("""import sys,json
r=json.load(sys.stdin)
print(json.dumps({"content":"reply:"+r["content"],"usage":{"inputTokens":2,"outputTokens":1},"model":"stub"}))
""")
    path = tmp_path / "runtimes.json"
    path.write_text(
        json.dumps(
            [
                {
                    "id": "stub-cli",
                    "displayName": "Stub CLI",
                    "command": [sys.executable, str(cli)],
                }
            ]
        )
    )
    monkeypatch.setenv("AA_CUSTOM_RUNTIMES_FILE", str(path))
    provider = configured_providers({"codex"})[0]
    host = SimpleNamespace(
        sync_state_read=AsyncMock(return_value=None),
        sync_state_write=AsyncMock(),
        session_state_update=AsyncMock(),
        publish_runtime_notifications=AsyncMock(),
        session_turn_ended=AsyncMock(),
    )

    async def check():
        assert (await provider.discover()).available
        runtime = await provider.create_runtime(
            await provider.validate_config({}), host
        )
        await runtime.start()
        from connector.server.runtime_turn_rpc import dispatch_session_create

        result_dict = await dispatch_session_create(
            runtime,
            {
                "sessionId": "s",
                "content": "hello",
                "title": "Stub session",
                "clientMessageId": "turn-one",
                "selections": {},
            },
        )
        assert result_dict["externalSessionId"] == "s" and result_dict["messageAccepted"]
        notices = host.publish_runtime_notifications.await_args.args[1]
        assert notices[1]["params"]["item"]["content"]["text"] == "reply:hello"
        assert notices[2]["params"]["item"]["content"]["usage"]["inputTokens"] == 2
        assert (await runtime.get_session_state("s")).status == "idle"
        assert any(
            c.capability_id == "session.send_message"
            for c in (await runtime.get_session_capabilities("s")).capabilities
        )
        assert len((await runtime.get_session_snapshot("s")).items) == 3

    asyncio.run(check())


def test_bad_registration_is_unavailable_without_hiding_native_providers(
    tmp_path, monkeypatch
):
    from connector.runtimes.providers import default_runtime_providers

    path = tmp_path / "bad.json"
    path.write_text(
        json.dumps(
            [
                {
                    "id": "bad-cli",
                    "displayName": "Bad",
                    "command": ["no-such-executable-for-aa"],
                }
            ]
        )
    )
    monkeypatch.setenv("AA_CUSTOM_RUNTIMES_FILE", str(path))
    providers = default_runtime_providers()
    assert {p.runtime_type for p in providers} >= {"codex", "claude", "dsh", "bad-cli"}
    assert not asyncio.run(
        next(p for p in providers if p.runtime_type == "bad-cli").discover()
    ).available
    path.write_text("invalid json")
    assert not asyncio.run(configured_providers({"codex"})[0].discover()).available
