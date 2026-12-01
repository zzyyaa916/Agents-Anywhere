# Exact session-create function from baseline 6753cfda; retained for behavioral comparison.
from __future__ import annotations

import asyncio
from typing import Any

from connector.runtime_protocol import AgentRuntime
from connector.server.runtime_rpc_params import SessionCreateParams
from connector.server.runtime_rpc_payloads import operation_result_payload


async def dispatch_session_create(
    runtime: AgentRuntime,
    params: dict[str, Any],
) -> dict[str, Any]:
    parsed = SessionCreateParams.parse(params)
    from connector.local.worktrees import prepare_runtime_workspace

    await asyncio.to_thread(prepare_runtime_workspace, parsed.cwd, runtime.identity.runtime)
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
    result = await runtime.create_and_start_session(
        parsed.session_id,
        parsed.content,
        parsed.title,
        parsed.cwd,
        parsed.selections,
        parsed.attachments,
        parsed.client_message_id,
        **({"runtime_options": parsed.runtime_options} if parsed.runtime_options else {}),
    )
    return operation_result_payload(result)
