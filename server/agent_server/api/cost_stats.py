import csv
import io
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from starlette.requests import HTTPConnection

from agent_server.deps import current_user_id

router = APIRouter(tags=["cost-stats"])
User = Annotated[str, Depends(current_user_id)]


async def report(conn, user_id, period, session_id, project_id):
    try:
        return await conn.app.state.store.cost_stats(
            user_id, period, session_id, project_id
        )
    except ValueError:
        raise HTTPException(503, "server price table is invalid") from None


@router.get("/cost-stats")
async def stats(
    conn: HTTPConnection,
    user_id: User,
    range: Literal["today", "7d", "30d", "month"] = "7d",
    sessionId: str | None = None,
    projectId: str | None = None,
):
    return await report(conn, user_id, range, sessionId, projectId)


@router.get("/cost-stats/export")
async def export(
    conn: HTTPConnection,
    user_id: User,
    range: Literal["today", "7d", "30d", "month"] = "7d",
    sessionId: str | None = None,
    projectId: str | None = None,
):
    data = await report(conn, user_id, range, sessionId, projectId)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        ["dimension", "key", "tokens", "estimated_cost", "currency", "unpriced_tokens"]
    )
    for dimension in ["byDay", "byAI", "byProject", "categories"]:
        for row in data[dimension]:
            key = row["key"]
            if key.startswith(("=", "+", "-", "@")):
                key = "'" + key
            writer.writerow(
                [
                    dimension,
                    key,
                    row["tokens"],
                    row["cost"],
                    data["currency"],
                    row["unpricedTokens"],
                ]
            )
    return Response(
        output.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="aa-estimated-costs.csv"'
        },
    )


@router.get("/dsh-balances")
async def balances(conn: HTTPConnection, user_id: User, force: bool = False):
    return {"balances": await conn.app.state.dsh_balance_service.list(user_id, force=force)}
