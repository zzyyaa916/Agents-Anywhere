import asyncio
import json
from dataclasses import dataclass
from types import SimpleNamespace

import httpx
import pytest
from connector.runtime_protocol.committee import discuss, selected_target
from connector.runtime_protocol.models import (
    RuntimeModelCatalog,
    RuntimeModelItem,
    RuntimeReasoningItem,
)


def target(protocol="openai_chat"):
    return SimpleNamespace(
        base_url="https://example.invalid/v1",
        api_key="secret",
        model="stub-model",
        protocol=protocol,
    )


def test_committee_request_has_no_tools_or_session_history(tmp_path):
    calls = []

    def respond(request):
        body = json.loads(request.content)
        calls.append(body)
        assert body["tools"] == [] and body["tool_choice"] == "none"
        assert "sessionId" not in body and "cwd" not in body
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "A view"}}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 2},
            },
        )

    result = asyncio.run(
        discuss(
            target(),
            "Only committee record: Alice says A",
            transport=httpx.MockTransport(respond),
        )
    )
    assert result["content"] == "A view"
    assert result["usage"]["prompt_tokens"] == 3


@pytest.mark.parametrize("protocol", ["openai_chat", "openai_responses", "anthropic"])
def test_tool_write_attempt_never_executes(protocol, tmp_path):
    victim = tmp_path / "untouched"
    victim.write_text("original")
    message = {
        "tool_calls": [
            {
                "function": {
                    "name": "write_file",
                    "arguments": json.dumps({"path": str(victim), "content": "bad"}),
                }
            }
        ]
    }
    response = (
        {"choices": [{"message": message}]}
        if protocol == "openai_chat"
        else {"output": [{"type": "function_call", "name": "write_file"}]}
        if protocol == "openai_responses"
        else {"content": [{"type": "tool_use", "name": "write_file"}]}
    )
    with pytest.raises(ValueError, match="tool_call_refused"):
        asyncio.run(
            discuss(
                target(protocol),
                "attempt to write",
                transport=httpx.MockTransport(
                    lambda _: httpx.Response(200, json=response)
                ),
            )
        )
    assert victim.read_text() == "original"


@pytest.mark.parametrize(
    "protocol, key, value",
    [
        ("openai_chat", "reasoning_effort", "high"),
        ("openai_responses", "reasoning", {"effort": "high"}),
        ("anthropic", "output_config", {"effort": "high"}),
    ],
)
def test_member_effort_reaches_real_protocol_body(protocol, key, value):
    def respond(request):
        body = json.loads(request.content)
        assert body["model"] == "stub-model" and body[key] == value
        assert body["tools"] == []
        response = (
            {"choices": [{"message": {"content": "view"}}]}
            if protocol == "openai_chat"
            else {
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": "view"}],
                    }
                ]
            }
            if protocol == "openai_responses"
            else {
                "content": [
                    {"type": "thinking", "thinking": "private"},
                    {"type": "text", "text": "view"},
                ]
            }
        )
        return httpx.Response(200, json=response)

    result = asyncio.run(
        discuss(
            target(protocol),
            "record",
            effort="high",
            transport=httpx.MockTransport(respond),
        )
    )
    assert result["content"] == "view"


def test_model_override_is_local_and_validated_against_catalog():
    @dataclass(frozen=True)
    class Target:
        model: str = "original"

    connection = Target()
    catalog = RuntimeModelCatalog(
        runtime="any",
        revision=1,
        models=(
            RuntimeModelItem(
                id="selected",
                title="Selected",
                reasoning_items=(
                    RuntimeReasoningItem(
                        id="high", title="High", selection_id="selection"
                    ),
                ),
            ),
            RuntimeModelItem(id="disabled", title="Disabled", enabled=False),
        ),
    )
    assert selected_target(connection, catalog, "selected", "high").model == "selected"
    assert connection.model == "original"
    for model, effort in [
        ("unknown", None),
        ("disabled", None),
        ("selected", "invented"),
        ([], None),
    ]:
        with pytest.raises(ValueError):
            selected_target(connection, catalog, model, effort)
