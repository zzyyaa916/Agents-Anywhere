import math
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from starlette.requests import HTTPConnection
from starlette.responses import JSONResponse

from agent_server.core.ui_settings import (
    AiPreferencesPatch,
    ConsumeCredit,
    CreditOutcome,
    auto_reset_due,
)
from agent_server.deps import current_user_id
from agent_server.services.codex_credits import EXECUTION_MODE, auto_consume_restriction, trusted_execution_proof


class SettingsRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def validated(request):
            try:
                return await handler(request)
            except RequestValidationError as error:
                # Illegal JSON NaN/Infinity must not break the error response itself.
                return JSONResponse(status_code=422, content={"detail": [
                    {key: item[key] for key in ("loc", "type", "msg")}
                    for item in error.errors()
                ]})

        return validated


router = APIRouter(tags=["ui-settings"], route_class=SettingsRoute)
User = Annotated[str, Depends(current_user_id)]


def _iso_timestamp(value):
    """Connector timestamps are epoch milliseconds; the UI contract is ISO 8601.

    Unreadable or already-normalized values are returned unchanged, so a future
    connector that sends ISO keeps working.
    """
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
    ):
        return value
    try:
        return (
            datetime.fromtimestamp(value / 1000, UTC)
            .isoformat()
            .replace("+00:00", "Z")
        )
    except (OverflowError, OSError, ValueError):
        return value


def _reset_credit_account(account, preferences=None):
    identity = account.get("consumptionIdentity")
    confirmed = (account.get("status") == "available" and isinstance(identity, dict)
                 and identity.get("accountKey") == account.get("accountKey")
                 and all(isinstance(identity.get(key), str) and bool(identity[key].strip())
                         for key in ("accountKey", "accountId", "userId")))
    prefs = preferences or {}
    return {
        **{key: value for key, value in account.items() if key not in {"freshness", "runningExecutions", "consumptionIdentity"}},
        "usageIdentityConfirmed": confirmed,
        "executionConfirmed": confirmed and trusted_execution_proof(account),
        "resetThresholdReached": confirmed and bool(account.get("freshness")) and auto_reset_due(
            account, datetime.now(UTC).timestamp(), prefs.get("autoResetWeeklyRemainingPercent", 1),
            prefs.get("autoResetMinHoursUntilWeeklyReset", 48)),
        "windows": [{key: value for key, value in w.items() if key != "resetTimeSource"} for w in account.get("windows", [])],
        "credits": [
            {**credit, "expiresAt": _iso_timestamp(credit.get("expiresAt"))}
            for credit in account.get("credits", [])
        ],
        "fetchedAt": _iso_timestamp(account.get("fetchedAt")),
    }


def _with_restriction(preferences):
    # A preference describes the policy. Per-account evidence is reported by the quota endpoint.
    return {**preferences, "autoConsumeMode": EXECUTION_MODE, "autoConsumeRestriction": auto_consume_restriction()}


@router.get("/preferences/ai")
async def preferences(conn: HTTPConnection, user: User):
    return _with_restriction(await conn.app.state.store.ai_preferences(user))


@router.patch("/preferences/ai")
async def configure_preferences(
    payload: AiPreferencesPatch, conn: HTTPConnection, user: User
):
    return _with_restriction(await conn.app.state.store.set_ai_preferences(
        user, payload.model_dump(exclude_none=True)
    ))


@router.get("/notifications")
async def notifications(conn: HTTPConnection, user: User):
    return {"notifications": await conn.app.state.store.notifications(user)}


@router.post("/notifications/cleanup/claim")
async def claim_cleanup_notices(conn: HTTPConnection, user: User):
    return {"tasks": await conn.app.state.store.claim_cleanup_notices(user)}


@router.get("/quota/codex/reset-credits")
async def reset_credits(conn: HTTPConnection, user: User):
    preferences = await conn.app.state.store.ai_preferences(user)
    accounts = await conn.app.state.codex_credits.readings(user)
    return {
        "accounts": [_reset_credit_account(account, preferences) for account in accounts],
        "status": "available"
        if any(a["status"] == "available" for a in accounts)
        else "unavailable",
        "autoConsumeResetCredit": preferences["autoConsumeResetCredit"],
        "autoConsumeMode": EXECUTION_MODE,
        "autoConsumeRestriction": None if any(trusted_execution_proof(a) for a in accounts) else auto_consume_restriction(),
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
