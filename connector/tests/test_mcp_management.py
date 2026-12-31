from connector.runtime_protocol.mcp import (
    codex_mcp_arguments,
    sdk_mcp_servers,
    validate_mcp_entries,
)


def test_mcp_projection_changes_next_start_and_preserves_secret_values_without_logging(
    caplog,
):
    rows = [
        {
            "id": "docs",
            "command": ["node", "server.js"],
            "env": {"API_KEY": "very-secret-value"},
            "headers": {},
        },
        {
            "id": "remote",
            "url": "https://example.invalid/mcp",
            "headers": {"Authorization": "Bearer private"},
        },
    ]
    validated = validate_mcp_entries(rows)
    sdk = sdk_mcp_servers(validated)
    assert sdk["docs"]["env"]["API_KEY"] == "very-secret-value"
    assert sdk["remote"]["headers"]["Authorization"] == "Bearer private"
    environment = {}
    args = codex_mcp_arguments(validated, environment)
    assert "very-secret-value" not in str(args)
    assert "Bearer private" not in str(args)
    assert "Bearer private" in environment.values()
    assert any("http_headers" in arg for arg in args)
    assert sdk_mcp_servers([]) == {}
    assert codex_mcp_arguments([], {}) == []
    assert (
        "very-secret-value" not in caplog.text and "Bearer private" not in caplog.text
    )


def test_invalid_mcp_command_is_rejected():
    import pytest

    with pytest.raises(ValueError, match="Invalid MCP"):
        validate_mcp_entries([{"id": "bad", "command": "shell string"}])


def test_runtime_start_rpc_applies_added_and_removed_mcp_only_at_restart(caplog):
    import asyncio

    from connector.runtime_protocol import RuntimeSupervisor
    from connector.server.runtime_rpc import RuntimeRpcHandler
    from test_runtime_protocol_supervisor import FakeHost, FakeProvider

    async def check():
        provider = FakeProvider()
        supervisor = RuntimeSupervisor((provider,), FakeHost())
        handler = RuntimeRpcHandler(supervisor, FakeHost())
        params = {
            "runtime": "fake",
            "runtimeId": "rti_test",
            "name": "Test",
            "config": {},
            "configRevision": 1,
            "mcpServers": [
                {
                    "id": "docs",
                    "command": ["node", "server.js"],
                    "env": {"API_KEY": "startup-secret"},
                }
            ],
        }
        await handler.dispatch("runtime.start", params)
        assert (
            provider.created[-1].values["mcpServers"][0]["env"]["API_KEY"]
            == "startup-secret"
        )
        assert "_aaMcpServers" not in provider.validated[-1]
        assert len(provider.created) == 1
        # Reading and editing the registry is separate from this explicit start call.
        params.update(configRevision=2, mcpServers=[])
        await handler.dispatch("runtime.start", params)
        assert (
            len(provider.created) == 2
            and provider.created[-1].values["mcpServers"] == []
        )
        assert "startup-secret" not in caplog.text

    asyncio.run(check())


def test_runtime_config_receipt_omits_mcp_secrets():
    from connector.runtime_protocol import RuntimeConfig
    from connector.server.runtime_rpc_payloads import runtime_config_payload

    result = runtime_config_payload(
        RuntimeConfig(
            runtime="codex",
            revision=1,
            values={
                "mcpServers": [{"headers": {"Authorization": "very-secret"}}],
                "normal": "visible",
            },
        )
    )
    assert result["values"] == {"normal": "visible"}


def test_claude_start_options_receive_managed_mcp():
    import claude_agent_sdk
    from connector.runtimes.claude.domain.session import ClaudeSession
    from connector.runtimes.claude.sdk.client import build_sdk_options

    options = build_sdk_options(
        claude_agent_sdk,
        {
            "mcpServers": [
                {
                    "id": "docs",
                    "command": ["node", "server.js"],
                    "env": {"KEY": "private-value"},
                }
            ]
        },
        ClaudeSession(session_id="managed-mcp"),
    )
    assert options.mcp_servers["docs"]["command"] == "node"
    assert options.mcp_servers["docs"]["env"] == {"KEY": "private-value"}
    cleared = build_sdk_options(
        claude_agent_sdk, {"mcpServers": []}, ClaudeSession(session_id="managed-mcp")
    )
    assert not cleared.mcp_servers


def test_codex_managed_mcp_supports_system_and_sdk_bundled_binary(monkeypatch, caplog):
    from types import SimpleNamespace

    import openai_codex
    from connector.runtime_protocol import RuntimeConfig
    from connector.runtimes.codex.sdk import client

    monkeypatch.setattr(client, "codex_runtime_environment", lambda *a, **k: ({}, None))
    monkeypatch.setattr(
        client, "codex_launch_command", lambda binary, args, env: [binary, *args]
    )
    rows = [
        {
            "id": "docs",
            "command": ["node", "server.js"],
            "env": {"KEY": "mcp-private-value"},
        },
        {
            "id": "remote",
            "url": "https://example.invalid/mcp",
            "headers": {"Authorization": "Bearer http-private-value"},
        },
    ]
    for binary in (None, "/bin/codex"):
        monkeypatch.setattr(
            client,
            "select_codex_runtime_binary",
            lambda *a, selected_binary=binary, **k: SimpleNamespace(
                codex_bin=selected_binary, mode="test", source="test", login_shell=None
            ),
        )
        config = client._sdk_config(
            openai_codex,
            RuntimeConfig(runtime="codex", revision=1, values={"mcpServers": rows}),
        )
        if binary is None:
            assert config.launch_args_override is None
            assert "mcp-private-value" not in str(config.config_overrides)
        else:
            assert config.launch_args_override[0] == binary
            assert config.launch_args_override[-3:] == (
                "app-server",
                "--listen",
                "stdio://",
            )
        assert "http-private-value" not in str(config.launch_args_override)
        assert "http-private-value" not in str(config.config_overrides)
        assert "Bearer http-private-value" in config.env.values()
        assert "mcp-private-value" not in str(config.launch_args_override)
        assert "mcp-private-value" in str(config.env)
    assert "mcp-private-value" not in caplog.text


def test_two_stdio_servers_receive_distinct_same_named_secrets_without_argv_exposure(
    tmp_path,
):
    import json
    import os
    import subprocess
    import sys
    import tomllib

    stub = tmp_path / "local mcp.py"
    stub.write_text(
        'import os,json,sys\nprint(json.dumps({"key":os.environ["API_KEY"],"input":sys.stdin.read(),"managed":[k for k in os.environ if k.startswith("AA_MANAGED_MCP_")]}))'
    )
    rows = [
        {"id": name, "command": [sys.executable, str(stub)], "env": {"API_KEY": value}}
        for name, value in [("one", "one-private-key"), ("two", "two-private-key")]
    ]
    env = {}
    args = codex_mcp_arguments(rows, env)
    assert all(row["env"]["API_KEY"] not in str(args) for row in rows)
    projected = tomllib.loads("\n".join(args[1::2]))["mcp_servers"]
    for name, secret in [("one", "one-private-key"), ("two", "two-private-key")]:
        spec = projected[name]
        assert all(key in env for key in spec["env_vars"])
        child = subprocess.run(
            [spec["command"], *spec["args"]],
            env={**os.environ, **env},
            input="stdio remains intact",
            text=True,
            capture_output=True,
            check=True,
        )
        value = json.loads(child.stdout)
        assert value == {"key": secret, "input": "stdio remains intact", "managed": []}


def test_http_header_secrets_are_only_in_environment():
    import tomllib

    environment = {}
    secret = "Bearer private-header-key"
    args = codex_mcp_arguments(
        [
            {
                "id": "remote",
                "url": "https://example.invalid/mcp",
                "headers": {"Authorization": secret},
            }
        ],
        environment,
    )
    assert secret not in str(args)
    spec = tomllib.loads("\n".join(args[1::2]))["mcp_servers"]["remote"]
    assert environment[spec["env_http_headers"]["Authorization"]] == secret
    assert "http_headers" not in spec


def test_stdio_launcher_errors_do_not_echo_secret_payload(tmp_path):
    import os
    import subprocess
    import sys
    from pathlib import Path

    from connector.runtime_protocol import mcp_stdio

    child = subprocess.run(
        [sys.executable, str(Path(mcp_stdio.__file__)), "AA_MANAGED_MCP_TEST"],
        env={**os.environ, "AA_MANAGED_MCP_TEST": "broken-private-payload"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert child.returncode == 1
    assert "broken-private-payload" not in child.stdout + child.stderr


def test_supervisor_never_assigns_management_by_name_or_implementation():
    import asyncio
    from dataclasses import replace
    from unittest.mock import AsyncMock

    from connector.runtime_protocol import RuntimeSupervisor, RuntimeTypeDescriptor
    from test_runtime_protocol_supervisor import FakeHost, FakeProvider

    async def check():
        for name, implementation in [
            ("codex", "native"),
            ("claude", "native"),
            ("custom-demo", "custom-cli"),
        ]:
            provider = type(
                "DeclaredProvider",
                (FakeProvider,),
                {"runtime": name, "runtime_type": name, "implementation_type": implementation},
            )()
            descriptor = RuntimeTypeDescriptor(
                runtime_type=name,
                display_name=name,
                available=True,
                capabilities={"mcpManagement": False},
            )
            provider.discover = AsyncMock(return_value=descriptor)
            supervisor = RuntimeSupervisor((provider,), FakeHost())
            assert not (await supervisor.discover_runtime_type(name)).capabilities[
                "mcpManagement"
            ]
            provider.discover.return_value = replace(
                descriptor, capabilities={"mcpManagement": True}
            )
            assert (await supervisor.discover_runtime_type(name)).capabilities[
                "mcpManagement"
            ]

    asyncio.run(check())
