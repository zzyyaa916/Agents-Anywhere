from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

from agent_server.core.inline_comments import Prepare
from agent_server.deps import current_user_id, get_rpc, get_store
from agent_server.infra.connector_rpc import ConnectorRpcManager
from agent_server.infra.repositories.facade import Store
from agent_server.services.inline_comments import InlineCommentService

router = APIRouter(
    prefix="/sessions/{session_id}/inline-comments", tags=["inline-comments"]
)


def service(
    request: Request,
    store: Annotated[Store, Depends(get_store)],
    rpc: Annotated[ConnectorRpcManager, Depends(get_rpc)],
):
    # Dependency stays in the API adapter. This branch never creates an alternate delivery route.
    available = any(
        getattr(route, "path", "").endswith("/sessions/{session_id}/review-feedback")
        and "POST" in getattr(route, "methods", set())
        for route in request.app.routes
    )
    return InlineCommentService(
        store, rpc, available, request.app.state.timeline_broker.publish
    )


Service = Annotated[InlineCommentService, Depends(service)]
User = Annotated[str, Depends(current_user_id)]


async def invoke(action):
    try:
        return await action
    except KeyError:
        raise HTTPException(404, "会话或项目不存在") from None
    except (RuntimeError, TimeoutError) as error:
        raise HTTPException(503, "连接器暂不可用，请稍后核对本批状态") from error
    except ValueError as error:
        raise HTTPException(
            503 if str(error).startswith("dependency_unavailable") else 409, str(error)
        ) from error


@router.get("")
async def view(session_id: str, svc: Service, user_id: User):
    return await invoke(svc.view(session_id, user_id=user_id))


@router.post("/prepare")
async def prepare(session_id: str, payload: Prepare, svc: Service, user_id: User):
    return await invoke(svc.prepare(session_id, payload, user_id=user_id))
