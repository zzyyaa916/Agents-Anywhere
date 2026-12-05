import asyncio
from contextlib import asynccontextmanager

import httpx
import pytest

from agent_server.core.skillsmp import (
    BOARD_TTL_SECONDS,
    QUOTA_MESSAGE,
    SEARCH_TTL_SECONDS,
    SkillSearchParams,
    SkillsMpError,
)
from agent_server.services.skillsmp import (
    SkillsMpService,
    parse_response,
)

FIXTURE = {
    "success": True,
    "data": {
        "skills": [
            {
                "id": "owner-repo-skill-md",
                "name": "ponytail",
                "author": "owner",
                "description": "A recorded example.",
                "contentLanguage": "zh",
                "githubUrl": "https://github.com/owner/repo/tree/main/skills/ponytail",
                "skillUrl": "https://skillsmp.com/creators/owner/repo/ponytail",
                "stars": 123,
                "updatedAt": 1794655718,
            }
        ],
        "pagination": {
            "page": 1,
            "limit": 20,
            "total": 1,
            "totalPages": 1,
            "hasNext": False,
            "hasPrev": False,
            "totalIsExact": True,
        },
        "filters": {"search": "ponytail", "sortBy": "stars"},
    },
    "meta": {"requestId": "recorded", "responseTimeMs": 12},
}


class FakeStore:
    @asynccontextmanager
    async def skillsmp_cache_lock(self, key):
        yield

    def __init__(self):
        self.rows = {}

    async def skillsmp_cache_get(self, key, *, connection):
        return self.rows.get(key)

    async def skillsmp_cache_put(self, key, payload, fetched_at, *, connection):
        self.rows[key] = {"payload": payload, "fetched_at": fetched_at}


class Clock:
    def __init__(self, now=1_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


def make_service(responses, clock=None):
    calls = []

    async def fetch(params):
        calls.append(params)
        item = responses[min(len(calls) - 1, len(responses) - 1)]
        if isinstance(item, Exception):
            raise item
        return item

    store = FakeStore()
    return SkillsMpService(store, fetch=fetch, clock=clock or Clock()), store, calls


def params(**overrides):
    return SkillSearchParams(**{"q": "ponytail", **overrides})


def test_search_is_cached_and_not_refetched_within_the_ttl():
    async def run():
        clock = Clock()
        svc, _store, calls = make_service([FIXTURE], clock)
        first = await svc.search(params())
        second = await svc.search(params())
        assert len(calls) == 1
        assert first["cached"] is False and second["cached"] is True
        assert second["skills"][0]["name"] == "ponytail"
        assert second["skills"][0]["githubUrl"].startswith("https://github.com/")
        clock.now += SEARCH_TTL_SECONDS + 1
        third = await svc.search(params())
        assert len(calls) == 2 and third["cached"] is False

    asyncio.run(run())


def test_search_forwards_only_the_documented_parameters():
    async def run():
        svc, _, calls = make_service([FIXTURE])
        await svc.search(
            params(page=2, limit=5, sortBy="recent", category="data-ai", language="zh")
        )
        assert calls[0] == {
            "q": "ponytail",
            "page": 2,
            "limit": 5,
            "sortBy": "recent",
            "category": "data-ai",
            "language": "zh",
        }

    asyncio.run(run())


def test_search_quota_error_is_not_swallowed_and_not_retried():
    async def run():
        svc, _, calls = make_service(
            [SkillsMpError("DAILY_QUOTA_EXCEEDED", 429, "over", 3600.0)]
        )
        with pytest.raises(SkillsMpError) as caught:
            await svc.search(params())
        assert caught.value.code == "DAILY_QUOTA_EXCEEDED"
        assert caught.value.retry_after == 3600.0
        assert len(calls) == 1

    asyncio.run(run())


def test_board_refreshes_at_most_once_a_day():
    async def run():
        clock = Clock()
        svc, _, calls = make_service([FIXTURE], clock)
        await svc.board("data-ai", "zh", 20)
        await svc.board("data-ai", "zh", 20)
        assert len(calls) == 1
        clock.now += BOARD_TTL_SECONDS - 1
        await svc.board("data-ai", "zh", 20)
        assert len(calls) == 1
        clock.now += 2
        await svc.board("data-ai", "zh", 20)
        assert len(calls) == 2
        assert calls[0]["category"] == "data-ai" and calls[0]["language"] == "zh"
        assert calls[0]["q"] == "data-ai"

    asyncio.run(run())


def test_board_serves_stale_data_with_an_honest_quota_message():
    async def run():
        clock = Clock()
        svc, _store, calls = make_service(
            [
                FIXTURE,
                SkillsMpError("RATE_LIMITED", 429, "minute", 45.0),
            ],
            clock,
        )
        await svc.board("data-ai", None, 20)
        clock.now += BOARD_TTL_SECONDS + 1
        result = await svc.board("data-ai", None, 20)
        assert len(calls) == 2
        assert result["stale"] is True and result["cached"] is True
        assert result["quotaExhausted"] is True
        assert result["message"] == QUOTA_MESSAGE
        assert result["skills"][0]["name"] == "ponytail"

    asyncio.run(run())


def test_board_without_cache_reports_the_quota_instead_of_inventing_rows():
    async def run():
        svc, _, _ = make_service(
            [SkillsMpError("DAILY_QUOTA_EXCEEDED", 429, "over", None)]
        )
        with pytest.raises(SkillsMpError):
            await svc.board("data-ai", None, 20)

    asyncio.run(run())


@pytest.mark.parametrize(
    ("status", "body", "retry_after", "code"),
    [
        (
            429,
            {
                "success": False,
                "error": {"code": "DAILY_QUOTA_EXCEEDED", "message": "x"},
            },
            "120",
            "DAILY_QUOTA_EXCEEDED",
        ),
        (
            400,
            {"success": False, "error": {"code": "INVALID_LIMIT", "message": "y"}},
            None,
            "INVALID_LIMIT",
        ),
        (
            503,
            {
                "success": False,
                "error": {"code": "SEARCH_INDEX_UNAVAILABLE", "message": "z"},
            },
            "5",
            "SEARCH_INDEX_UNAVAILABLE",
        ),
    ],
)
def test_parse_response_maps_documented_errors(status, body, retry_after, code):
    headers = {"retry-after": retry_after} if retry_after else {}
    response = httpx.Response(
        status,
        headers=headers,
        json=body,
        request=httpx.Request("GET", "https://skillsmp.com/api/v1/skills/search"),
    )
    with pytest.raises(SkillsMpError) as caught:
        parse_response(response)
    assert caught.value.code == code and caught.value.status == status
    assert caught.value.retry_after == (float(retry_after) if retry_after else None)


def test_parse_response_accepts_the_recorded_success_shape():
    response = httpx.Response(
        200,
        json=FIXTURE,
        request=httpx.Request("GET", "https://skillsmp.com/api/v1/skills/search"),
    )
    assert parse_response(response)["data"]["skills"][0]["name"] == "ponytail"


def test_query_requires_a_letter_or_number():
    with pytest.raises(ValueError):
        SkillSearchParams(q="!!!")
    assert SkillSearchParams(q="技能").q == "技能"


def test_invalid_limit_is_rejected_before_any_request():
    with pytest.raises(ValueError):
        SkillSearchParams(q="x", limit=51)


from test_connector_deletion import api as api_fixture

api = api_fixture


def test_search_http_cache_and_error_shapes(api, monkeypatch):
    from agent_server.services import skillsmp

    client, headers = api
    calls = []

    async def fetch(params):
        calls.append(params)
        if params.get("q") == "quota":
            raise SkillsMpError("DAILY_QUOTA_EXCEEDED", 429, "over", 60)
        if params.get("q") == "bad":
            raise SkillsMpError("INVALID_LANGUAGE", 400, "Invalid language")
        return FIXTURE

    monkeypatch.setattr(skillsmp, "fetch_search", fetch)
    url = "/api/v2/skills/search"
    assert client.get(url, params={"q": "test"}).status_code == 401
    for cached in (False, True):
        response = client.get(url, params={"q": "test"}, headers=headers)
        assert response.status_code == 200, response.text
        assert response.json()["cached"] is cached
    assert len(calls) == 1
    assert client.get(url, params={"q": "!!!"}, headers=headers).status_code == 422
    assert (
        client.get(url, params={"q": "test", "limit": 51}, headers=headers).status_code
        == 422
    )
    assert len(calls) == 1
    assert (
        client.get(url, params={"creator": "anthropics"}, headers=headers).status_code
        == 200
    )
    assert calls[-1]["creator"] == "anthropics" and "q" not in calls[-1]
    response = client.get(url, params={"q": "quota"}, headers=headers)
    assert response.status_code == 429
    assert response.headers["retry-after"] == "60"
    assert response.json()["detail"]["message"] == QUOTA_MESSAGE
    assert client.get(url, params={"q": "bad"}, headers=headers).status_code == 400
    for cached in (False, True):
        response = client.get("/api/v2/skills/discover", headers=headers)
        assert response.status_code == 200, response.text
        assert response.json()["cached"] is cached


def test_concurrent_cache_misses_only_spend_one_request(api):
    client, _ = api
    calls = []

    async def fetch(params):
        calls.append(params)
        await asyncio.sleep(0.02)
        return FIXTURE

    async def run():
        services = [
            SkillsMpService(client.app.state.store, fetch=fetch) for _ in range(12)
        ]
        pages = await asyncio.wait_for(
            asyncio.gather(*(svc.search(params()) for svc in services)), 10
        )
        assert sum(not page["cached"] for page in pages) == 1
        assert len(calls) == 1

    asyncio.run(run())


@pytest.mark.parametrize("failure", [httpx.ReadTimeout("timeout"), {"success": True}])
def test_upstream_failure_never_becomes_an_empty_cached_success(failure):
    async def run():
        svc, store, calls = make_service([failure])
        with pytest.raises(SkillsMpError) as caught:
            await svc.search(params())
        assert caught.value.status in (502, 503)
        assert not store.rows and len(calls) == 1

    asyncio.run(run())
