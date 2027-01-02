from __future__ import annotations

import asyncio
from typing import Any

from connector.local.skills import message_content
from connector.logging import logger
from connector.runtime_protocol import AgentRuntime
from connector.runtimes.codex.account_activity import account_binding_scope
from connector.server.runtime_rpc_params import (
    CommandExecuteParams,
    InteractionRespondParams,
    RuntimeCommandsParams,
    SessionCommandsParams,
    SessionCreateParams,
    SessionInterruptParams,
    SessionSelectionUpdateParams,
    TurnStartParams,
    TurnSteerParams,
)
from connector.server.runtime_rpc_payloads import (
    command_result_payload,
    operation_result_payload,
    runtime_command_payload,
)


async def dispatch_session_create(
    runtime: AgentRuntime,
    params: dict[str, Any],
) -> dict[str, Any]:
    parsed = SessionCreateParams.parse(params)
    from connector.local.worktrees import prepare_runtime_workspace

    workspace_state = {"enabled": False}
    if parsed.cwd:
        from connector.local.project_git import dispatch

        try:
            workspace_state = await asyncio.to_thread(dispatch, "ensure", {"root": parsed.cwd, "sessionId": parsed.session_id})
        except Exception as error:  # noqa: BLE001 - Git must never block Native session creation.
            logger.warning("Git check unavailable; native session continues ({})", type(error).__name__)
    # Conversation access failures still block (as in 6753cfda); the Git-only branch degrades internally.
    await asyncio.to_thread(prepare_runtime_workspace, parsed.cwd, runtime.identity.runtime, git_enabled=workspace_state.get("enabled", False) and workspace_state.get("kind") == "repository")
    if params.get("goalIntent") is not None:
        if runtime.goals is None:
            raise ValueError("goal_unavailable")
        runtime.goals.port.runtime.host.__dict__.setdefault("_goal_creations", {})[
            parsed.session_id
        ] = params["goalIntent"]
    if params.get("planningIntent") is not None:
        if runtime.planning is None:
            raise ValueError("Native planning is unavailable")
        runtime.planning.state(parsed.session_id).requested_mode = "plan"
    with account_binding_scope(params.get("autoResetAccountBinding")):
        result = await runtime.create_and_start_session(
            parsed.session_id,
            message_content(runtime, parsed.content, params.get("skills", []), session_id=parsed.session_id, client_message_id=parsed.client_message_id),
            parsed.title,
            parsed.cwd,
            parsed.selections,
            parsed.attachments,
            parsed.client_message_id,
            **({"runtime_options": parsed.runtime_options} if parsed.runtime_options else {}),
        )
    return operation_result_payload(result)


async def dispatch_session_selections_update(
    runtime: AgentRuntime,
    params: dict[str, Any],
) -> dict[str, Any]:
    parsed = SessionSelectionUpdateParams.parse(params)
    result = await runtime.update_session_selections(
        parsed.session_id,
        parsed.external_session_id,
        parsed.selections,
    )
    return operation_result_payload(result)


def turn_account_scope(runtime: AgentRuntime, params: dict[str, Any], external_id: str | None):
    expected = params.get("resumeAccountKey")
    if "resumeAccountKey" in params:
        from connector.runtimes.codex.sdk.client import CodexSdkClient

        native = getattr(runtime, "native_runtime", runtime)
        if (not isinstance(expected, str) or len(expected) != 64
                or any(c not in "0123456789abcdef" for c in expected)
                or not external_id or not isinstance(getattr(native, "client", None), CodexSdkClient)):
            raise ValueError("invalid Codex continuation binding")
    return account_binding_scope(params.get("autoResetAccountBinding"), resume=expected)


async def dispatch_session_send_message(
    runtime: AgentRuntime,
    params: dict[str, Any],
) -> dict[str, Any]:
    parsed = TurnStartParams.parse(params)
    with turn_account_scope(runtime, params, parsed.external_session_id):
        result = await runtime.start_turn(
            parsed.session_id,
            parsed.external_session_id,
            message_content(runtime, parsed.content, params.get("skills", []), session_id=parsed.session_id, client_message_id=parsed.client_message_id),
            parsed.selections,
            parsed.attachments,
            parsed.client_message_id,
            cwd=parsed.cwd,
        )
    return operation_result_payload(result)


async def dispatch_session_steer(
    runtime: AgentRuntime,
    params: dict[str, Any],
) -> dict[str, Any]:
    parsed = TurnSteerParams.parse(params)
    result = await runtime.steer_turn(
        parsed.session_id,
        parsed.external_session_id,
        message_content(runtime, parsed.content, params.get("skills", []), session_id=parsed.session_id, client_message_id=parsed.client_message_id),
        parsed.attachments,
        parsed.client_message_id,
    )
    return operation_result_payload(result)


async def dispatch_session_interrupt(
    runtime: AgentRuntime,
    params: dict[str, Any],
) -> dict[str, Any]:
    parsed = SessionInterruptParams.parse(params)
    result = await runtime.interrupt_session(
        session_id=parsed.session_id,
        reason=parsed.reason,
    )
    return operation_result_payload(result)


async def dispatch_session_commands(
    runtime: AgentRuntime,
    params: dict[str, Any],
) -> dict[str, Any]:
    parsed = SessionCommandsParams.parse(params)
    commands = await runtime.list_commands(
        session_id=parsed.session_id,
        external_session_id=parsed.external_session_id,
        query=parsed.query,
        limit=parsed.limit,
    )
    return {"commands": [runtime_command_payload(command) for command in commands]}


async def dispatch_runtime_commands(
    runtime: AgentRuntime,
    params: dict[str, Any],
) -> dict[str, Any]:
    parsed = RuntimeCommandsParams.parse(params)
    commands = await runtime.list_runtime_commands(limit=parsed.limit)
    return {"commands": [runtime_command_payload(command) for command in commands]}


async def dispatch_session_command_execute(
    runtime: AgentRuntime,
    params: dict[str, Any],
) -> dict[str, Any]:
    parsed = CommandExecuteParams.parse(params)
    if parsed.command == "plan":
        from uuid import uuid4

        from connector.planning.application.commands import parse_plan_command
        if runtime.planning is None:
            return {"command": "plan", "ok": False, "code": "planning_unavailable", "message": "原生 Plan 控制当前不可用。", "result": {}}
        intent = parse_plan_command(parsed.raw if parsed.raw is not None else "/plan" + (" " + " ".join(parsed.args) if parsed.args else ""))
        if intent is None:
            return {"command": "plan", "ok": False, "code": "invalid_command", "message": "请输入完整 /plan 命令。", "result": {}}
        result = await runtime.planning.execute(parsed.session_id, parsed.external_session_id,
            {**intent, "operationId": params.get("operationId") or uuid4().hex})
        return {"command": "plan", "ok": result["ok"], "code": result.get("code"), "message": result.get("message"), "result": result}
    result = await runtime.execute_command(
        session_id=parsed.session_id,
        command=parsed.command,
        external_session_id=parsed.external_session_id,
        raw=parsed.raw,
        args=parsed.args,
    )
    return command_result_payload(result)


async def dispatch_interaction_respond(
    runtime: AgentRuntime,
    params: dict[str, Any],
) -> dict[str, Any]:
    parsed = InteractionRespondParams.parse(params)
    result = await runtime.respond_interaction(
        session_id=parsed.session_id,
        notice_id=parsed.notice_id,
        action_id=parsed.action_id,
        input_data=parsed.input_data,
    )
    return operation_result_payload(result)
