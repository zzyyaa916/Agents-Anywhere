import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest
from connector.runtime_protocol.committee import discuss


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
