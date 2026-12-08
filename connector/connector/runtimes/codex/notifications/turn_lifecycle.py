from __future__ import annotations

from dataclasses import dataclass

from connector.runtime_protocol import RuntimeSessionStateCache
from connector.runtime_protocol.host import RuntimeHostClient
from connector.runtimes.codex.domain import sessions as codex_sessions
from connector.runtimes.codex.notifications.notices import (
    CodexNoticeHandler,
    error_from_params,
)
from connector.runtimes.codex.sdk.events import CodexSdkEvent
from connector.runtimes.codex.timeline.accumulator import CodexTimelineAccumulator


@dataclass(slots=True)
class CodexTurnLifecycleHandler:
    host: RuntimeHostClient
    session_states: RuntimeSessionStateCache
    active_turn_ids: dict[str, str]
    timeline: CodexTimelineAccumulator
    notice_handler: CodexNoticeHandler

    async def handle_turn_started(
        self,
        session_id: str,
        thread_id: str,
        event: CodexSdkEvent,
    ) -> None:
        """Publish running state for a started turn.

        Side effects:
        - binds the active turn id when present
        - closes open execution_error notices from earlier turns
        - updates SessionState.status to running
        """

        turn_id = event.turn_id or codex_sessions.turn_id_from_result(event.params)
        if turn_id is not None:
            self.active_turn_ids[session_id] = turn_id
            self.timeline.begin_turn(thread_id, turn_id)
            reporter = getattr(self.host, "execution_lifecycle", None)
            if reporter is not None:
                await reporter.started(runtime="codex", session_id=session_id, native_execution_id=turn_id)
        await self.notice_handler.close_execution_errors_for_started_turn(session_id)
        await self.session_states.update(
            session_id=session_id,
            external_session_id=thread_id,
            status="running",
            metadata={
                "source": "codex.turn/started",
                "pendingSelectionScopes": [],
                **({"turn_id": turn_id} if turn_id else {}),
            },
        )

    async def handle_turn_completed(
        self,
        session_id: str,
        thread_id: str,
        event: CodexSdkEvent,
    ) -> None:
        """Finish Runtime-owned turn state and publish the idle state.

        Side effects:
        - clears active_turn_ids for the session
        - releases bounded live timeline accumulation state
        - closes blocking notices
        - updates SessionState.status to idle
        """

        turn_id = (
            event.turn_id
            or codex_sessions.turn_id_from_result(event.params)
            or self.active_turn_ids.get(session_id)
        )
        if await self._finish_superseded_turn(
            session_id, thread_id, turn_id, event.event_type
        ):
            return
        self.active_turn_ids.pop(session_id, None)
        method = event.event_type
        self.timeline.end_turn(thread_id, turn_id)
        await self.notice_handler.close_blocking_notices_for_terminal_turn(
            session_id=session_id,
            status="closed",
            reason=method.rsplit("/", maxsplit=1)[-1],
            source=f"codex.{method}",
        )
        await self.host.session_turn_ended(
            session_id=session_id,
            runtime="codex",
            external_session_id=thread_id,
            turn_id=turn_id,
            outcome=method.rsplit("/", maxsplit=1)[-1],
            metadata={"source": f"codex.{method}"},
        )
        await self.session_states.update(
            session_id=session_id,
            external_session_id=thread_id,
            status="idle",
            metadata={"source": f"codex.{method}"},
        )
        await self._report_end(session_id, turn_id, *_native_outcome(method, event.params))

    async def handle_turn_failed(
        self,
        session_id: str,
        thread_id: str,
        event: CodexSdkEvent,
    ) -> None:
        """Finish Runtime-owned failed turn state and publish the error.

        Side effects:
        - clears active_turn_ids for the session
        - releases bounded live timeline accumulation state
        - closes blocking notices
        - upserts an execution error notice
        - updates SessionState.status to error
        """

        params = event.params
        turn_id = (
            event.turn_id
            or codex_sessions.turn_id_from_result(params)
            or self.active_turn_ids.get(session_id)
        )
        if await self._finish_superseded_turn(
            session_id, thread_id, turn_id, event.event_type
        ):
            return
        self.active_turn_ids.pop(session_id, None)
        self.timeline.end_turn(thread_id, turn_id)
        notice = self.notice_handler.execution_error_notice(
            session_id=session_id,
            thread_id=thread_id,
            turn_id=turn_id,
            params=params,
        )
        await self.notice_handler.close_blocking_notices_for_terminal_turn(
            session_id=session_id,
            status="closed",
            reason="failed",
            source="codex.turn/failed",
        )
        await self.notice_handler.publish_execution_error_notice(notice)
        await self.host.session_turn_ended(
            session_id=session_id,
            runtime="codex",
            external_session_id=thread_id,
            turn_id=turn_id,
            outcome="failed",
            metadata={"source": "codex.turn/failed"},
        )
        await self.session_states.update(
            session_id=session_id,
            external_session_id=thread_id,
            status="error",
            error=error_from_params(params),
            metadata={
                "source": "codex.turn/failed",
                "notice_id": notice.notice_id,
                **({'quota_episode':notice.metadata['quotaEpisode']} if notice.metadata.get('quotaEpisode') else {}),
                **({"turn_id": turn_id} if turn_id else {}),
            },
        )
        await self._report_end(session_id, turn_id, "failed", None)

    async def _report_end(self, session_id, turn_id, outcome, normal_source):
        """R1: terminal, then drain once the turn slot is released and idle/error published."""
        reporter = getattr(self.host, "execution_lifecycle", None)
        if reporter is None or turn_id is None:
            return
        await reporter.terminal(runtime="codex", session_id=session_id, native_execution_id=turn_id,
                                outcome=outcome, normal_source=normal_source)
        await reporter.drained(runtime="codex", session_id=session_id, native_execution_id=turn_id,
                               local_work_pending=session_id in self.active_turn_ids)

    async def _finish_superseded_turn(
        self, session_id: str, thread_id: str, turn_id: str | None, method: str
    ) -> bool:
        # Native command turns and ordinary SDK streams can deliver independently.
        # A late terminal event belongs to its physical turn, not a newer goal turn.
        active = self.active_turn_ids.get(session_id)
        if turn_id is None or active is None or active == turn_id:
            return False
        self.timeline.end_turn(thread_id, turn_id)
        await self.host.session_turn_ended(
            session_id=session_id,
            runtime="codex",
            external_session_id=thread_id,
            turn_id=turn_id,
            outcome=method.rsplit("/", maxsplit=1)[-1],
            metadata={"source": f"codex.{method}"},
        )
        return True


def _native_outcome(method: str, params) -> tuple[str, str | None]:
    """Only an explicit native ``turn.status == "completed"`` is a normal end."""
    turn = params.get("turn") if isinstance(params, dict) else None
    status = turn.get("status") if isinstance(turn, dict) else None
    if method != "turn/completed":
        return {"turn/interrupted": "interrupted", "turn/cancelled": "cancelled"}.get(method, "unknown"), None
    if status == "completed" and not (isinstance(turn, dict) and turn.get("error")):
        return "normal", "codex.turn.completed"
    if status in {"interrupted", "failed"}:
        return status, None
    return "unknown", None
