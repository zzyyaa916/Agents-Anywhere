from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from starlette.requests import HTTPConnection

from agent_server.core.forwarding import ForwardMessage
from agent_server.deps import current_user_id, get_session_run_service
from agent_server.services.forwarding import ForwardingService
from agent_server.services.session_run import SessionRunError, SessionRunService

router = APIRouter(tags=["forwarding"])


@router.post("/sessions/{session_id}/forward")
async def forward(
    session_id: str,
    payload: ForwardMessage,
    conn: HTTPConnection,
    user: Annotated[str, Depends(current_user_id)],
    runs: Annotated[SessionRunService, Depends(get_session_run_service)],
):
    try:
        result = await ForwardingService(conn.app.state.store, runs).forward(
            session_id, payload, user
        )
    except KeyError:
        raise HTTPException(404, "Forward target not found") from None
    except ValueError as error:
        raise HTTPException(409, str(error)) from None
    except SessionRunError as error:
        from agent_server.api.sessions import _raise_session_run_error

        _raise_session_run_error(error)
    await conn.app.state.timeline_broker.publish_dashboard(
        user, {"type": "dashboard.changed"}
    )
    return result
