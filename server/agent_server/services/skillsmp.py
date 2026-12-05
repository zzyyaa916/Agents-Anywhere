"""Cached SkillsMP discovery: search and category boards.

The API is anonymous here, so the 50/day and 10/min allowances are protected by
caching rather than by a local counter: repeats never leave the server, boards
refresh at most once a day, and a 429 is reported honestly instead of retried.
"""

from __future__ import annotations

import json
import time

import httpx

from agent_server.core.skillsmp import (
    BOARD_TTL_SECONDS,
    QUOTA_MESSAGE,
    SEARCH_TTL_SECONDS,
    SkillSearchItem,
    SkillSearchPage,
    SkillSearchParams,
    SkillsMpError,
    board_params,
    cache_key,
)

BASE_URL = "https://skillsmp.com"
USER_AGENT = "AgentsAnywhere/2.9 (+https://github.com/zzyyaa916/Agents-Anywhere)"


def _retry_after(value: str | None) -> float | None:
    try:
        seconds = float(value) if value else None
    except ValueError:
        return None
    return seconds if seconds is not None and seconds >= 0 else None


def parse_response(response: httpx.Response) -> dict:
    try:
        data = response.json()
    except ValueError:
        raise SkillsMpError(
            "invalid_response",
            response.status_code if response.status_code >= 400 else 502,
        ) from None
    if response.status_code == 200 and isinstance(data, dict) and data.get("success"):
        return data
    error = data.get("error") if isinstance(data, dict) else None
    error = error if isinstance(error, dict) else {}
    raise SkillsMpError(
        str(error.get("code") or f"HTTP_{response.status_code}"),
        response.status_code,
        error.get("message"),
        _retry_after(response.headers.get("retry-after")),
    )


async def fetch_search(params: dict) -> dict:
    async with httpx.AsyncClient(
        base_url=BASE_URL,
        timeout=httpx.Timeout(10.0),
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    ) as client:
        response = await client.get("/api/v1/skills/search", params=params)
    return parse_response(response)


def page_response(
    data: dict, fetched_at: float, *, cached: bool, stale: bool = False
) -> dict:
    body = data.get("data")
    if (
        not isinstance(body, dict)
        or not isinstance(body.get("skills"), list)
        or not isinstance(body.get("pagination"), dict)
    ):
        raise TypeError("Invalid SkillsMP search response")
    skills = [SkillSearchItem(**row).model_dump() for row in body.get("skills", [])]
    pagination = SkillSearchPage(**(body.get("pagination") or {}))
    return {
        "skills": skills,
        "pagination": pagination.model_dump(),
        "cached": cached,
        "stale": stale,
        "fetchedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(fetched_at)),
    }


class SkillsMpService:
    def __init__(self, store, fetch=None, clock=time.time):
        self.store, self.fetch, self.clock = store, fetch or fetch_search, clock

    async def _page(self, key: str, params: dict, ttl: int, *, allow_stale: bool):
        async with self.store.skillsmp_cache_lock(key) as connection:
            return await self._locked_page(
                key, params, ttl, allow_stale=allow_stale, connection=connection
            )

    async def _locked_page(
        self, key: str, params: dict, ttl: int, *, allow_stale: bool, connection
    ):
        row = await self.store.skillsmp_cache_get(key, connection=connection)
        if row and self.clock() - row["fetched_at"] < ttl:
            return json.loads(row["payload"]), row["fetched_at"], True, False
        try:
            data = await self.fetch(params)
            page_response(data, self.clock(), cached=False)
        except httpx.HTTPError:
            raise SkillsMpError("network_error", 503, "SkillsMP 暂不可用") from None
        except (ValueError, TypeError, KeyError):
            raise SkillsMpError(
                "invalid_response", 502, "SkillsMP 响应格式无效"
            ) from None
        except SkillsMpError as error:
            if allow_stale and error.status == 429 and row:
                return json.loads(row["payload"]), row["fetched_at"], True, True
            raise
        fetched_at = self.clock()
        await self.store.skillsmp_cache_put(
            key, json.dumps(data, ensure_ascii=False), fetched_at, connection=connection
        )
        return data, fetched_at, False, False

    async def search(self, params: SkillSearchParams):
        data, fetched_at, cached, stale = await self._page(
            cache_key("search", params.request_params()),
            params.request_params(),
            SEARCH_TTL_SECONDS,
            allow_stale=False,
        )
        return page_response(data, fetched_at, cached=cached, stale=stale)

    async def board(self, category: str | None, language: str | None, limit: int):
        params = board_params(category, language, limit)
        data, fetched_at, cached, stale = await self._page(
            cache_key("board", params),
            params,
            BOARD_TTL_SECONDS,
            allow_stale=True,
        )
        response = page_response(data, fetched_at, cached=cached, stale=stale)
        if stale:
            response["quotaExhausted"] = True
            response["message"] = QUOTA_MESSAGE
        return response


def quota_error(error: SkillsMpError) -> dict:
    if error.status == 429:
        daily = error.code != "RATE_LIMITED"
        return {
            "code": "skillsmp_quota" if daily else "skillsmp_rate_limited",
            "message": QUOTA_MESSAGE if daily else "查询太频繁，请稍后再试",
            **(
                {"retryAfter": error.retry_after}
                if error.retry_after is not None
                else {}
            ),
        }
    return {
        "code": "skillsmp_unavailable",
        "message": error.message or "SkillsMP 暂不可用",
        **({"retryAfter": error.retry_after} if error.retry_after is not None else {}),
    }
