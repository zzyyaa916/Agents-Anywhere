from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from starlette.requests import HTTPConnection

from agent_server.core.review_loop import Control, Enable, Feedback
from agent_server.core.review_states import STATES
from agent_server.deps import current_user_id, get_session_run_service
from agent_server.services.review.loop import ReviewLoopService
from agent_server.services.session_run import SessionRunError

router = APIRouter(prefix="/sessions/{session_id}", tags=["review"])


def service(conn: HTTPConnection):
    if getattr(conn.app.state, "review_factory", None):
        return conn.app.state.review_factory()
    return ReviewLoopService(
        conn.app.state.store, conn.app.state.rpc, get_session_run_service(conn)
    )


Service = Annotated[ReviewLoopService, Depends(service)]
User = Annotated[str, Depends(current_user_id)]


async def invoke(action):
    try:
        return await action
    except KeyError:
        raise HTTPException(404, "session or loop not found") from None
    except SessionRunError as error:
        raise HTTPException(error.status_code, error.detail) from error
    except ValueError as error:
        raise HTTPException(
            503 if "dependency_unavailable" in str(error) else 409, str(error)
        ) from error


@router.get("/review-loop")
async def get(session_id: str, svc: Service, user_id: User):
    author = await invoke(svc.author(session_id, user_id, writable=False))
    available = await svc.store.list_device_runtimes(
        author.connectorId, user_id=user_id
    )
    loop = await invoke(svc.get(session_id, user_id=user_id))
    excluded = {author.runtime}
    if loop and loop.get("interruption"):
        excluded.update(
            [
                loop["reviewer"]["runtime"],
                (loop.get("repairTarget") or {}).get("runtime"),
            ]
        )
    return {
        "loop": loop,
        "default": await svc.store.review_default(session_id),
        "states": STATES,
        "reviewers": [
            {
                "runtime": row["runtimeType"],
                "runtimeId": row["runtimeId"],
                "label": row.get("name", row["runtimeId"]),
            }
            for row in available
            if row.get("available")
            and row["runtimeType"] in {"codex", "claude", "dsh"}
            and row["runtimeType"] not in excluded
        ],
    }


@router.post("/review-loop")
async def enable(session_id: str, payload: Enable, svc: Service, user_id: User):
    return await invoke(svc.enable(session_id, payload, user_id=user_id))


@router.post("/review-loop/control")
async def control(session_id: str, payload: Control, svc: Service, user_id: User):
    return await invoke(svc.control(session_id, payload, user_id=user_id))


@router.post("/review-feedback")
async def feedback(session_id: str, payload: Feedback, svc: Service, user_id: User):
    return await invoke(svc.feedback(session_id, payload, user_id=user_id))
