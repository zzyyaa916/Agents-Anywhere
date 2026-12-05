import base64
import mimetypes
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Header,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.responses import Response
from starlette.requests import HTTPConnection

from agent_server.api.sessions_fs import _attachment_file_response, _user_id_from_header
from agent_server.core.committee import Create, MemberPatch, Message
from agent_server.core.utc import utc_now
from agent_server.deps import (
    current_user_id,
    get_attachment_service,
    get_group_service,
)
from agent_server.infra.connector_rpc import ConnectorOfflineError, ConnectorRpcError
from agent_server.infra.files.base import UploadEmpty, UploadTooLarge
from agent_server.services.attachments import (
    COMMITTEE_ATTACHMENT_MAX_BYTES,
    COMMITTEE_ATTACHMENT_MAX_FILES,
    AttachmentService,
    UnsupportedAttachmentType,
)
from agent_server.services.committee import CommitteeService

router = APIRouter(prefix="/committees", tags=["committee"])
User = Annotated[str, Depends(current_user_id)]


def service(conn: HTTPConnection):
    return CommitteeService(conn.app.state.store, conn.app.state.rpc)


Service = Annotated[CommitteeService, Depends(service)]


async def invoke(action):
    try:
        return await action
    except KeyError:
        raise HTTPException(404, "Committee target not found") from None
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    except (ConnectorOfflineError, ConnectorRpcError, TimeoutError) as error:
        raise HTTPException(
            503,
            {
                "code": "connector_unavailable",
                "message": str(error),
                "queryBeforeRetry": True,
            },
        ) from error


@router.get("")
async def list_items(user: User, svc: Service):
    return {"committees": await svc.store.list_committees(user)}


@router.get("/members/{connector}")
async def members(connector: str, user: User, svc: Service):
    return {"members": await invoke(svc.members(connector, user))}


@router.post("")
async def create(payload: Create, user: User, svc: Service):
    return await invoke(svc.create(payload, user))


@router.post("/{identifier}/attachments")
async def upload_attachments(
    identifier: str,
    user: User,
    svc: Service,
    files: Annotated[list[UploadFile], File()],
    attachments: Annotated[AttachmentService, Depends(get_attachment_service)],
):
    if not files:
        raise HTTPException(status_code=422, detail="no files were uploaded")
    if len(files) > COMMITTEE_ATTACHMENT_MAX_FILES:
        raise HTTPException(
            status_code=422,
            detail=f"at most {COMMITTEE_ATTACHMENT_MAX_FILES} files per request",
        )
    await invoke(svc.store.get_committee(identifier, user))
    results = []
    for upload in files:
        name = upload.filename or "attachment"
        media_type = upload.content_type or (mimetypes.guess_type(name)[0] or "")
        try:
            saved = await attachments.save_committee_upload_stream(
                committee_id=identifier,
                user_id=user,
                name=name,
                source=upload.file,
                media_type=media_type,
                max_bytes=COMMITTEE_ATTACHMENT_MAX_BYTES,
            )
        except UploadEmpty:
            raise HTTPException(
                status_code=422, detail=f"file {name!r} is empty"
            ) from None
        except UploadTooLarge as exc:
            raise HTTPException(
                status_code=413,
                detail=f"file {name!r} exceeds {exc.limit} bytes",
            ) from None
        except UnsupportedAttachmentType as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from None
        except KeyError:
            raise HTTPException(status_code=404, detail="committee not found") from None
        finally:
            await upload.close()
        results.append(
            await attachments.committee_attachment_view(
                committee_id=identifier, saved=saved
            )
        )
    return {"attachments": results, "serverTime": utc_now()}


@router.get("/{identifier}/attachments/{file_id}")
async def attachment_download(
    identifier: str,
    file_id: str,
    user: User,
    attachments: Annotated[AttachmentService, Depends(get_attachment_service)],
):
    try:
        downloaded = await attachments.read_committee_file(
            committee_id=identifier, file_id=file_id, user_id=user
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="file not found") from None
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {
        **downloaded,
        "committeeId": identifier,
        "serverTime": utc_now(),
    }


@router.get("/{identifier}/attachments/{file_id}/open")
async def attachment_open(
    identifier: str,
    file_id: str,
    request: Request,
    attachments: Annotated[AttachmentService, Depends(get_attachment_service)],
    token: str | None = Query(None),
    authorization: str | None = Header(None, alias="Authorization"),
) -> Response:
    try:
        user_id = _user_id_from_header(authorization=authorization, token=token)
        path, metadata = await attachments.local_committee_file(
            committee_id=identifier, file_id=file_id, user_id=user_id
        )
        if path is not None:
            await attachments.verify_local_file(path, metadata)
            return _attachment_file_response(request, path, metadata)
        downloaded = await attachments.read_committee_file(
            committee_id=identifier, file_id=file_id, user_id=user_id
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="file not found") from None
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return Response(
        content=base64.b64decode(downloaded["contentBase64"]),
        media_type=downloaded.get("mediaType") or "application/octet-stream",
        headers={"X-File-Name": str(downloaded.get("name") or file_id)},
    )


@router.post("/{identifier}/conclude")
async def conclude(identifier: str, user: User, svc: Service):
    return await invoke(svc.conclude(identifier, user))


@router.post("/{identifier}/task-group")
async def ensure_task_group(
    identifier: str,
    user: User,
    groups: Annotated[object, Depends(get_group_service)],
):
    resolved = await invoke(groups.resolve(identifier, user_id=user))
    if not resolved["committeeId"]:
        raise HTTPException(409, "This group has no discussion face")
    task_group = await invoke(
        groups.ensure_task_group(resolved["committeeId"], user_id=user)
    )
    return {"committeeId": resolved["committeeId"], "taskGroup": task_group}


@router.post("/{identifier}/messages")
async def message(identifier: str, payload: Message, user: User, svc: Service):
    return await invoke(svc.message(identifier, payload, user))


@router.get("/{identifier}")
async def get(identifier: str, user: User, svc: Service):
    row = next(
        (r for r in await svc.store.list_committees(user) if r["id"] == identifier),
        None,
    )
    if row is None:
        raise HTTPException(404, "Committee not found")
    return row


@router.patch("/{identifier}/members/{runtime_id}")
async def configure_member(
    identifier: str, runtime_id: str, payload: MemberPatch, user: User, svc: Service
):
    return await invoke(svc.configure_member(identifier, runtime_id, payload, user))
