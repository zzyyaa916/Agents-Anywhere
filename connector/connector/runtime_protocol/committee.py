"""Tool-free committee inference; no runtime session, file, shell or MCP access."""

import json

import httpx

from connector.runtime_protocol.model_probe import ModelProbeResult, probe_target


def member_target(entry, provider):
    if entry is None or entry.status != "running" or entry.config is None:
        return None
    target = probe_target(entry.config.values, provider.model_connection)
    return None if isinstance(target, ModelProbeResult) else target


async def discuss(target, prompt, *, transport=None):
    headers = {"Authorization": "Bearer " + target.api_key}
    body = {"model": target.model, "tools": []}
    if target.protocol == "anthropic":
        path = "/v1/messages"
        headers["anthropic-version"] = "2023-06-01"
        body.update(max_tokens=2048, messages=[{"role": "user", "content": prompt}])
    elif target.protocol == "openai_responses":
        path = "/responses"
        body.update(input=prompt, max_output_tokens=2048, store=False)
    else:
        path = "/chat/completions"
        body.update(
            messages=[{"role": "user", "content": prompt}],
            max_completion_tokens=2048,
            tool_choice="none",
        )
    try:
        async with httpx.AsyncClient(timeout=120, transport=transport) as client:
            response = await client.post(
                target.base_url + path, headers=headers, json=body
            )
    except httpx.HTTPError:
        raise ValueError("committee_endpoint_unreachable_result_unknown") from None
    if not response.is_success:
        raise ValueError("committee_endpoint_rejected_" + str(response.status_code))
    try:
        result = response.json()
        if target.protocol == "anthropic":
            blocks = result.get("content", [])
            if any(b.get("type") != "text" for b in blocks):
                raise ValueError("committee_tool_call_refused")
            text = "".join(b.get("text", "") for b in blocks)
        elif target.protocol == "openai_responses":
            output = result.get("output", [])
            if any(b.get("type") not in {"message", "reasoning"} for b in output):
                raise ValueError("committee_tool_call_refused")
            text = "".join(
                c.get("text", "")
                for b in output
                for c in b.get("content", [])
                if c.get("type") == "output_text"
            )
        else:
            message = result["choices"][0]["message"]
            if message.get("tool_calls") or message.get("function_call"):
                raise ValueError("committee_tool_call_refused")
            text = message.get("content", "")
        if not isinstance(text, str) or not text.strip() or len(text) > 32000:
            raise ValueError("committee_invalid_text")
    except (KeyError, TypeError, json.JSONDecodeError):
        raise ValueError("committee_invalid_response") from None
    return {"content": text, "usage": result.get("usage") or {}}
