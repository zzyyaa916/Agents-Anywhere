from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from starlette.requests import HTTPConnection

from agent_server.core.ui_settings import (
    AiPreferencesPatch,
    ConsumeCredit,
    CreditOutcome,
)
from agent_server.deps import current_user_id

router = APIRouter(tags=["ui-settings"])
User = Annotated[str, Depends(current_user_id)]


@router.get("/preferences/ai")
async def preferences(conn: HTTPConnection, user: User):
    return await conn.app.state.store.ai_preferences(user)


@router.patch("/preferences/ai")
async def configure_preferences(
    payload: AiPreferencesPatch, conn: HTTPConnection, user: User
):
    return await conn.app.state.store.set_ai_preferences(
        user, payload.model_dump(exclude_none=True)
    )


@router.get("/notifications")
async def notifications(conn: HTTPConnection, user: User):
    return {"notifications": await conn.app.state.store.notifications(user)}


@router.get("/quota/codex/reset-credits")
async def reset_credits(conn: HTTPConnection, user: User):
    preferences = await conn.app.state.store.ai_preferences(user)
    accounts = await conn.app.state.codex_credits.readings(user)
    return {
        "accounts": accounts,
        "status": "available"
        if any(a["status"] == "available" for a in accounts)
        else "unavailable",
        "autoConsumeResetCredit": preferences["autoConsumeResetCredit"],
    }


@router.post("/quota/codex/reset-credits/consume", response_model=CreditOutcome)
async def consume(payload: ConsumeCredit, conn: HTTPConnection, user: User):
    try:
        return await conn.app.state.codex_credits.consume(
            user, payload.accountKey, payload.creditId, payload.idempotencyKey
        )
    except KeyError:
        raise HTTPException(404, "Codex account unavailable") from None
    except ValueError:
        raise HTTPException(409, "idempotency_conflict") from None
