import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from connector.runtime_protocol import SessionNotice
from connector.runtimes.codex.domain.notices import CodexNoticeRegistry
from connector.runtimes.codex.runtime import CodexRuntime
from connector.server.runtime_session_rpc import read_session_notices


def runtime():
    registry = CodexNoticeRegistry()
    native = SimpleNamespace(
        _notices=registry, host=SimpleNamespace(notice_upsert=AsyncMock())
    )
    native.get_session_notices = AsyncMock(
        side_effect=lambda *a: registry.current_for_session("s")
    )

    async def recover(*args, **kwargs):
        return await CodexRuntime.recover_quota_notices(native, *args, **kwargs)

    native.recover_quota_notices = recover
    return native


def notice(
    identity="limit",
    episode="one",
    message="You've hit your usage limit. Upgrade to Pro",
    kind="execution_error",
):
    return SessionNotice(
        notice_id=identity,
        session_id="s",
        runtime="codex",
        type="interaction",
        title="Error",
        message=message,
        interaction_type=kind,
        blocking={"scope": "session", "targetId": "s"},
        metadata={"quotaEpisode": episode} if episode else {},
    )


def test_authoritative_recovery_closes_native_pro_notice_and_unblocks_without_new_turn():
    async def exercise():
        r = runtime()
        r._notices.upsert(notice())
        r._notices.upsert(
            notice("permission", message="permission denied", kind="approval")
        )
        params = {
            "sessionId": "s",
            "quotaRecovery": {
                "state": "limited",
                "noticeId": "limit",
                "episode": "one",
            },
        }
        limited = await read_session_notices(r, params)
        assert limited["notices"][0]["status"] == "open"
        assert r.host.notice_upsert.await_count == 0
        params["quotaRecovery"]["state"] = "ready"
        result = await read_session_notices(r, params)
        assert result["quotaRecoveryApplied"]
        closed = next(n for n in result["notices"] if n["noticeId"] == "limit")
        assert closed["status"] == "closed" and closed.get("blocking") is None
        assert r._notices.get("permission").status == "open"
        await read_session_notices(r, params)
        assert r.host.notice_upsert.await_count == 1

    asyncio.run(exercise())


def test_delayed_recovery_does_not_close_new_limit_episode():
    async def exercise():
        r = runtime()
        r._notices.upsert(notice(episode="two"))
        for episode in ["one", None]:
            await r.recover_quota_notices("s", notice_id="limit", episode=episode)
            assert r._notices.get("limit").status == "open"
        await r.recover_quota_notices("s", notice_id="limit", episode="two")
        assert r._notices.get("limit").status == "closed"

    asyncio.run(exercise())


def test_pre_upgrade_notice_recovers_but_unrelated_error_is_preserved():
    async def exercise():
        r = runtime()
        r._notices.upsert(notice(episode=None))
        r._notices.upsert(notice("network", episode=None, message="network timeout"))
        await r.recover_quota_notices("s")
        assert r._notices.get("limit").status == "closed"
        assert r._notices.get("network").status == "open"

    asyncio.run(exercise())


def test_invalid_recovery_identity_is_rejected():
    async def exercise():
        r = runtime()
        with pytest.raises(ValueError, match="identity"):
            await read_session_notices(
                r,
                {"sessionId": "s", "quotaRecovery": {"state": "ready", "episode": {}}},
            )

    asyncio.run(exercise())
