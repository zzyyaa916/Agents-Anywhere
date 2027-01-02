"""One-shot native text inference, isolated from project and session tools."""

import asyncio
import json
import os
import re
import tempfile
from dataclasses import dataclass

from connector.native_cli import claude_command, codex_command


@dataclass(frozen=True)
class NativeMember:
    runtime: str
    model: str | None = None


def _text(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 32000:
        raise ValueError("committee_invalid_text")
    return {"content": value, "usage": {}}


async def _codex(process, prompt, model, effort):
    async def send(method, params, identifier=None):
        message = {"method": method, "params": params}
        if identifier is not None:
            message["id"] = identifier
        process.stdin.write(json.dumps(message, ensure_ascii=False).encode() + b"\n")
        await process.stdin.drain()

    async def receive():
        raw = await process.stdout.readline()
        if not raw:
            raise ValueError("committee_native_closed")
        value = json.loads(raw)
        if not isinstance(value, dict) or "error" in value:
            raise ValueError("committee_native_request_failed")
        if "method" in value and "id" in value:
            raise ValueError("committee_tool_call_refused")
        return value

    async def response(identifier):
        while True:
            event = await receive()
            if event.get("id") == identifier:
                return event["result"]

    await send("initialize", {"clientInfo": {"name": "aa_discussion", "version": "1.0.0"},
                              "capabilities": {"experimentalApi": True}}, 1)
    hello = await response(1)
    # Older binaries silently ignore unknown parameters. Do not send a prompt to them.
    version = re.search(r"/(\d+)\.(\d+)\.", hello.get("userAgent", ""))
    if not version or tuple(map(int, version.groups())) < (0, 180):
        raise ValueError("committee_codex_isolation_unsupported")
    await send("initialized", {})
    options = {"ephemeral": True, "isolatedDynamicTools": True, "dynamicTools": [],
               "baseInstructions": "You are a discussion participant.",
               "developerInstructions": "Respond only to the discussion. Do not use tools.",
               "environments": [], "selectedCapabilityRoots": []}
    if model:
        options["model"] = model
    await send("thread/start", options, 2)
    started = (await response(2))["thread"]
    if started.get("ephemeral") is not True or not started.get("id"):
        raise ValueError("committee_codex_isolation_unsupported")
    thread = started["id"]
    params = {"threadId": thread, "input": [{"type": "text", "text": prompt}]}
    if effort:
        params["effort"] = effort
    await send("turn/start", params, 3)
    turn = None
    answer = None
    while True:
        event = await receive()
        if event.get("id") == 3:
            turn = event["result"]["turn"]["id"]
            continue
        data = event.get("params") or {}
        if data.get("threadId") != thread:
            continue
        method = event.get("method")
        if method in {"item/started", "item/completed"}:
            item = data["item"]
            if item["type"] not in {"userMessage", "reasoning", "agentMessage"}:
                raise ValueError("committee_tool_call_refused")
            if method == "item/completed" and item["type"] == "agentMessage":
                answer = (data["turnId"], item.get("text"))
        if method == "turn/completed":
            final = data["turn"]
            if not turn or final["id"] != turn or final["status"] != "completed" or not answer or answer[0] != turn:
                raise ValueError("committee_native_incomplete")
            return _text(answer[1])


async def native_discuss(target, values, prompt, effort):
    codex = target.runtime == "codex"
    if codex:
        command, env = await asyncio.to_thread(codex_command, ["app-server", "--listen", "stdio://"],
                                               values.get("codexExecutablePath"))
    else:
        from connector.runtimes.claude.sdk.client import claude_sdk_environment

        args = ["--print", "--output-format", "json", "--tools", "", "--strict-mcp-config",
                "--mcp-config", '{"mcpServers":{}}', "--disable-slash-commands",
                "--no-session-persistence", "--setting-sources", "", "--max-turns", "1",
                "--settings", '{"disableAllHooks":true}', "--system-prompt", "Answer only the discussion prompt."]
        if target.model and target.model != "default":
            args.extend(["--model", target.model])
        if effort:
            args.extend(["--effort", effort])
        command = claude_command(args, values.get("executablePath"))
        env = {**os.environ, **claude_sdk_environment(values)}
    with tempfile.TemporaryDirectory(prefix="aa-discussion-") as cwd:
        async with asyncio.timeout(115):
            process = await asyncio.create_subprocess_exec(
                *command, env=env, cwd=cwd, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL, limit=2**20,
            )
            try:
                if codex:
                    return await _codex(process, prompt, target.model, effort)
                raw, _ = await process.communicate(prompt.encode())
                if process.returncode or len(raw) > 2**20:
                    raise ValueError("committee_native_request_failed")
                result = json.loads(raw)
                if result.get("is_error") is not False or result.get("subtype") != "success":
                    raise ValueError("committee_native_incomplete")
                return _text(result.get("result"))
            finally:
                if process.returncode is None:
                    process.stdin.close()
                    try:
                        await asyncio.wait_for(process.wait(), timeout=3)
                    except TimeoutError:
                        process.kill()
                        await process.wait()
