import os
import shlex
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError

from agent_server.deps import current_user_id

router = APIRouter(tags=["enrollment"])
public_router = APIRouter(tags=["enrollment"])
User = Annotated[str, Depends(current_user_id)]


class Enroll(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")
    installationId: UUID


def origin(request):
    scheme = request.headers.get("x-forwarded-proto") or request.url.scheme
    host = request.headers.get("x-forwarded-host") or request.url.netloc
    if (
        scheme not in {"http", "https"}
        or not host
        or any(c in host for c in "\r\n /\\@")
    ):
        raise HTTPException(400, "Invalid public server origin")
    return f"{scheme}://{host}"


def wheel_path(request):
    default = (
        Path(__file__).parents[3]
        / "connector-dist"
        / f"anywhere_cli-{request.app.version}-py3-none-any.whl"
    )
    path = Path(os.environ.get("AGENT_SERVER_CONNECTOR_WHEEL_PATH", str(default)))
    if not path.is_file():
        raise HTTPException(503, "Connector installation package is not configured")
    return path


@router.post("/connectors/enrollment-tokens")
async def issue(request: Request, user: User):
    wheel_path(request)
    base = origin(request)
    result = await request.app.state.store.create_enrollment(user)
    return {
        **result,
        "expiresAt": datetime.fromtimestamp(result["expiresAt"], UTC).isoformat(),
        "installCommand": f"curl -fsSL {shlex.quote(base + '/install.sh')} | bash -s -- --token {result['token']}",
    }


@router.get("/connectors/enrollment-tokens/{identifier}")
async def status(identifier: str, request: Request, user: User):
    try:
        result = await request.app.state.store.enrollment_status(identifier, user)
        result["online"] = bool(
            result["connectorId"]
            and await request.app.state.rpc.is_online(result["connectorId"])
        )
        return result
    except KeyError:
        raise HTTPException(404, "Enrollment not found") from None


@router.post("/connectors/enroll")
async def enroll(payload: Enroll, request: Request):
    try:
        return await request.app.state.store.enroll_connector(
            payload.token, str(payload.installationId)
        )
    except (ValueError, IntegrityError):
        raise HTTPException(
            409, "Enrollment expired, consumed or installation already registered"
        ) from None


@router.get("/connector-package/anywhere_cli-{version}-py3-none-any.whl")
async def package(version: str, request: Request):
    if version != request.app.version:
        raise HTTPException(404, "Connector version not available")
    return FileResponse(wheel_path(request), media_type="application/octet-stream")


@public_router.get("/install.sh", response_class=PlainTextResponse)
async def installer(request: Request):
    wheel_path(request)
    base = origin(request)
    script = (Path(__file__).parents[1] / "infra/connector-install.sh").read_text()
    return PlainTextResponse(
        script.replace("__AA_SERVER__", shlex.quote(base)).replace(
            "__AA_WHEEL__",
            shlex.quote(
                base
                + f"/api/v2/connector-package/anywhere_cli-{request.app.version}-py3-none-any.whl"
            ),
        ),
        media_type="text/x-shellscript",
        headers={"Cache-Control": "no-store"},
    )
