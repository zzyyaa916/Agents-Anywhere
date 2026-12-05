import hashlib
import json
import secrets
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from starlette.requests import HTTPConnection

from agent_server.core.extensions import Approval, McpConfig, ReviewRequest
from agent_server.deps import current_user_id

router = APIRouter()
User = Annotated[str, Depends(current_user_id)]


def config_key(user, payload):
    return hashlib.sha256(
        json.dumps([user, payload.connectorId, payload.runtimeId, payload.id]).encode()
    ).hexdigest()


def public_config(row):
    return {
        **{
            k: v
            for k, v in row.items()
            if k not in {"env", "headers", "command", "url"}
        },
        "commandConfigured": bool(row.get("command")),
        "urlConfigured": bool(row.get("url")),
        "envKeys": list(row.get("env", {})),
        "headerKeys": list(row.get("headers", {})),
    }


@router.get("/extensions/mcp")
async def configs(conn: HTTPConnection, user: User):
    return {
        "servers": [
            public_config(r) for r in await conn.app.state.store.extension_configs(user)
        ]
    }


@router.post("/extensions/mcp")
async def put_config(payload: dict, conn: HTTPConnection, user: User):
    try:
        payload = McpConfig.model_validate(payload)
    except ValueError:
        raise HTTPException(422, "Invalid MCP configuration") from None
    store = conn.app.state.store
    owned = await store.get_connector(payload.connectorId)
    if owned.userId != user:
        raise HTTPException(404, "Connector not found")
    if payload.runtimeId:
        runtime = await store.get_device_runtime(
            payload.connectorId, payload.runtimeId, user_id=user
        )
        if not runtime.get(
            "capabilities", {}
        ).get("mcpManagement"):
            raise HTTPException(
                409, "This runtime does not support managed MCP services"
            )
    key = config_key(user, payload)
    row = payload.model_dump() | {"key": key}
    await store.put_extension_config(key, user, row)
    return public_config(row)


@router.delete("/extensions/mcp/{key}")
async def remove_config(key: str, conn: HTTPConnection, user: User):
    try:
        await conn.app.state.store.delete_extension_config(key, user)
    except KeyError:
        raise HTTPException(404, "MCP configuration not found") from None
    return {"ok": True}


@router.post("/extensions/credentials")
async def credential(conn: HTTPConnection, user: User):
    token = "aa_mcp_" + secrets.token_urlsafe(32)
    await conn.app.state.store.create_extension_token(
        hashlib.sha256(token.encode()).hexdigest(), user
    )
    return {"token": token, "message": "仅显示一次，请妥善保管"}


@router.delete("/extensions/credentials")
async def revoke(conn: HTTPConnection, user: User):
    await conn.app.state.store.revoke_extension_tokens(user)
    return {"ok": True}


async def worker(
    conn: HTTPConnection, authorization: Annotated[str | None, Header()] = None
):
    if not authorization or not authorization.startswith("Bearer aa_mcp_"):
        raise HTTPException(401, "MCP work credential required")
    user = await conn.app.state.store.extension_token_user(
        hashlib.sha256(authorization[7:].encode()).hexdigest()
    )
    if user is None:
        raise HTTPException(401, "Invalid MCP credential")
    return user


Worker = Annotated[str, Depends(worker)]


@router.post("/mcp")
async def mcp(body: dict, conn: HTTPConnection, user: Worker):
    if (
        body.get("jsonrpc") != "2.0"
        or not isinstance(body.get("method"), str)
        or not isinstance(body.get("params", {}), dict)
    ):
        return {
            "jsonrpc": "2.0",
            "id": body.get("id"),
            "error": {"code": -32600, "message": "Invalid Request"},
        }
    origin = conn.headers.get("origin")
    if origin:
        from urllib.parse import urlsplit

        if urlsplit(origin).netloc != conn.headers.get("host"):
            raise HTTPException(403, "Origin not allowed")
    ident = body.get("id")
    method = body.get("method")
    if ident is None and method != "notifications/initialized":
        return Response(status_code=202)
    result = None
    if method == "initialize":
        result = {
            "protocolVersion": "2025-11-25",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "Agents Anywhere", "version": "1"},
        }
    elif method == "notifications/initialized":
        return Response(status_code=202)
    elif method == "tools/list":
        result = {
            "tools": [
                {
                    "name": "request_review",
                    "description": "提交待用户批准的审核请求，不能自动开审",
                    "inputSchema": ReviewRequest.model_json_schema(),
                }
            ]
        }
    elif (
        method == "tools/call"
        and (body.get("params") or {}).get("name") == "request_review"
    ):
        try:
            request = ReviewRequest.model_validate(body["params"]["arguments"])
        except (ValueError, KeyError):
            return {
                "jsonrpc": "2.0",
                "id": ident,
                "error": {"code": -32602, "message": "Invalid review request"},
            }
        try:
            await conn.app.state.store.get_session(request.sessionId, user_id=user)
        except KeyError:
            raise HTTPException(404, "Session not found") from None
        key = hashlib.sha256((user + request.operationId).encode()).hexdigest()
        payload = request.model_dump() | {
            "id": key,
            "status": "pending",
            "createdAt": datetime.now(UTC).isoformat(),
        }
        saved = await conn.app.state.store.put_extension_request(
            key, user, request.sessionId, payload
        )
        result = {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(
                        {"requestId": saved["id"], "status": saved["status"]}
                    ),
                }
            ]
        }
    else:
        return {
            "jsonrpc": "2.0",
            "id": ident,
            "error": {"code": -32601, "message": "Method or tool not found"},
        }
    return {"jsonrpc": "2.0", "id": ident, "result": result}


@router.get("/extensions/review-requests")
async def requests(conn: HTTPConnection, user: User):
    return {"requests": await conn.app.state.store.extension_requests(user)}


@router.post("/extensions/review-requests/{key}/approve")
async def approve(key: str, payload: Approval, conn: HTTPConnection, user: User):
    try:
        from agent_server.api.review_loop import service as review_service
        from agent_server.core.review_loop import Enable
    except ImportError:
        raise HTTPException(
            503, "dependency_unavailable: install authorized review loop controls"
        ) from None
    # This is the same authenticated user enable path as the review button.
    try:
        body = Enable.model_validate(
            {
                "operationId": "mcp-" + key[:40],
                "authorization": "button",
                "reviewer": payload.reviewer,
                "tests": payload.tests,
            }
        )
    except ValueError:
        raise HTTPException(422, "Invalid review authorization") from None

    async def action(row):
        session = await conn.app.state.store.get_session(row["sessionId"], user_id=user)
        if payload.reviewer.get("runtime") == session.runtime:
            raise ValueError("Author cannot review their own work")
        return await review_service(conn).enable(row["sessionId"], body, user_id=user)

    try:
        return await conn.app.state.store.approve_extension_request(key, user, action)
    except (KeyError, ValueError) as error:
        raise HTTPException(409, str(error)) from error


from pydantic import BaseModel, ConfigDict, StrictBool


class McpEnabled(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool


@router.patch("/extensions/mcp/{key}")
async def enable_config(key: str, payload: McpEnabled, conn: HTTPConnection, user: User):
    try:
        return public_config(await conn.app.state.store.set_extension_enabled(key, user, payload.enabled))
    except KeyError:
        raise HTTPException(404, "MCP configuration not found") from None
