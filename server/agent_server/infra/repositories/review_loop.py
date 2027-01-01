from __future__ import annotations

import json
import time

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert

from agent_server.infra.db.schema import (
    review_loops,
    sessions,
    task_groups,
    timeline_items,
)


class ReviewLoopRepositoryMixin:
    async def board_session_progress(self, *, user_id):
        """Read durable work and completed review receipts, without changing review state."""
        from sqlalchemy import and_, func

        from agent_server.core import execution_lifecycle as lc
        from agent_server.infra.db.schema import (
            connectors,
            session_active_runs,
            session_auto_resumes,
            session_goal_state,
            session_goals,
            session_resume_queue,
        )

        async with self._engine.connect() as conn:
            # R1: every fact and obligation comes from one consistent snapshot.
            await conn.execution_options(isolation_level="REPEATABLE READ", postgresql_readonly=True)
            await conn.begin()
            lifecycles = {}
            for sid, raw in (await conn.execute(
                select(sessions.c.id, sessions.c.execution_lifecycle_json)
                .join(connectors, connectors.c.id == sessions.c.connector_id)
                .where(connectors.c.user_id == user_id, connectors.c.revoked == 0,
                       sessions.c.execution_lifecycle_json.is_not(None))
            )).all():
                lifecycles[sid] = lc.parse_or_unknown(raw)[0]
            open_goals = set((await conn.execute(
                select(session_goal_state.c.session_id)
                .join(session_goals, and_(session_goals.c.session_id == session_goal_state.c.session_id,
                                          session_goals.c.goal_id == session_goal_state.c.current_goal_id))
                .join(sessions, sessions.c.id == session_goal_state.c.session_id)
                .join(connectors, connectors.c.id == sessions.c.connector_id)
                .where(connectors.c.user_id == user_id,
                       session_goals.c.status.not_in(["complete", "failed", "cleared", "replaced"]))
            )).scalars().all())
            # TA-02: a Goal that ended failed/cleared (user cancellation) stops execution.
            goal_outcomes = {sid: (status, ended) for sid, status, ended in (await conn.execute(
                select(session_goal_state.c.session_id, session_goals.c.status, session_goals.c.ended_at)
                .join(session_goals, and_(session_goals.c.session_id == session_goal_state.c.session_id,
                                          session_goals.c.goal_id == session_goal_state.c.last_outcome_goal_id))
                .join(sessions, sessions.c.id == session_goal_state.c.session_id)
                .join(connectors, connectors.c.id == sessions.c.connector_id)
                .where(connectors.c.user_id == user_id, session_goals.c.status.in_(["failed", "cleared"]))
            )).all()}
            # A configured switch is not evidence of scheduled recovery.
            recoveries = (await conn.execute(
                select(session_auto_resumes.c.session_id, session_auto_resumes.c.payload,
                       sessions.c.auto_resume_json, sessions.c.external_session_id,
                       sessions.c.runtime_id)
                .join(sessions, sessions.c.id == session_auto_resumes.c.session_id)
                .join(connectors, connectors.c.id == sessions.c.connector_id)
                .where(connectors.c.user_id == user_id,
                       session_auto_resumes.c.state.in_(["waiting", "claimed", "sending"]))
            )).all()
            recovering = set()
            for sid, payload, config, external_id, runtime_id in recoveries:
                event, settings = json.loads(payload), json.loads(config or "{}")
                if (settings.get("enabled", True)
                        and event.get("generation") == settings.get("generation", 0)
                        and event.get("externalSessionId") == external_id
                        and event.get("runtimeId") == runtime_id):
                    recovering.add(sid)
            # A-9: a queued mirror row is not executable by itself. It is real
            # pending work only with a Server-side dispatcher: a running
            # activeRun claiming it, or a valid-generation recovery event.
            queue_rows = (await conn.execute(
                select(session_resume_queue.c.session_id, session_resume_queue.c.state,
                       session_active_runs.c.status, session_active_runs.c.runtime,
                       session_active_runs.c.runtime_id, session_active_runs.c.external_session_id,
                       sessions.c.runtime, sessions.c.runtime_id, sessions.c.external_session_id)
                .join(sessions, sessions.c.id == session_resume_queue.c.session_id)
                .join(connectors, connectors.c.id == sessions.c.connector_id)
                .outerjoin(session_active_runs, session_active_runs.c.session_id == sessions.c.id)
                .where(connectors.c.user_id == user_id, connectors.c.revoked == 0,
                       sessions.c.archived == 0,
                       session_resume_queue.c.state.in_(["queued", "sending"]))
            )).all()
            pending, queued = set(), set()
            for sid, state, run_status, run_rt, run_rid, run_ext, rt, rid, ext in queue_rows:
                dispatching = state == "sending" and run_status == "running" and (run_rt, run_rid, run_ext) == (rt, rid, ext)
                if dispatching or (state == "queued" and sid in recovering):
                    pending.add(sid)
                elif state == "queued":
                    queued.add(sid)
            # Legacy/imported sessions may lack lifecycle receipts. Only accept a
            # finished assistant reply if it is the latest work (never a user echo,
            # intermediate tool or stale answer). Reuse the existing aggregate.
            work_rows = (await conn.execute(
                select(timeline_items.c.session_id, func.max(timeline_items.c.updated_seq),
                       func.max(timeline_items.c.order_seq),
                       func.max(timeline_items.c.order_seq).filter(
                           timeline_items.c.type == "message",
                           timeline_items.c.role == "assistant", timeline_items.c.status == "done"))
                .join(sessions, sessions.c.id == timeline_items.c.session_id)
                .join(connectors, connectors.c.id == sessions.c.connector_id)
                .where(connectors.c.user_id == user_id,
                       timeline_items.c.type.in_(["message", "tool"]))
                .group_by(timeline_items.c.session_id)
            )).all()
            work = {sid: seq for sid, seq, _, _ in work_rows}
            completed_replies = {sid for sid, _, last, reply in work_rows
                                 if sid not in lifecycles and reply is not None and last == reply}
            loops = (await conn.execute(
                select(review_loops.c.payload).where(review_loops.c.user_id == user_id)
            )).scalars().all()
            passed, reviewed_work, review_phases = {}, {}, {}
            for payload in loops:
                loop = json.loads(payload)
                if loop.get("supersededBy"):
                    continue
                # A passing or paused loop retains its old pending_review label.
                phase = None
                if loop.get("enabled"):
                    phase = "decision_required" if loop.get("stage") == "awaiting_tests" else loop.get("state")
                elif (loop.get("state") == "decision_required"
                      and loop.get("pauseReason") not in {"user_stop", "interruption_cancelled"}):
                    phase = "decision_required"
                review_phases[loop["authorSessionId"]] = phase
                if (not loop.get("enabled")
                        and loop.get("outcome") == "pass" and loop.get("history")):
                    passed[loop["authorSessionId"]] = (
                        f"review-consensus-{loop['id']}-{loop['history'][-1]['round']}"
                    )
                    reviewed_work[loop["authorSessionId"]] = loop["history"][-1].get("authorWorkId")
            markers = dict((await conn.execute(
                select(timeline_items.c.session_id, timeline_items.c.updated_seq)
                .join(sessions, sessions.c.id == timeline_items.c.session_id)
                .join(connectors, connectors.c.id == sessions.c.connector_id)
                .where(connectors.c.user_id == user_id,
                       timeline_items.c.id.in_(list(passed.values())))
            )).all()) if passed else {}
            await conn.rollback()
        def lifecycle_facts(sid):
            reg = lifecycles.get(sid)
            return {
                "executionFinished": lc.execution_finished_normally(reg),
                "executionStopped": lc.stopped_abnormally(reg) or _goal_stopped_current_work(
                    reg, goal_outcomes.get(sid)),
                "reviewRequired": bool(reg and reg["work"]["reviewRequired"]),
                "workRevision": reg["serverRevision"] if reg else None,
                "workId": reg["work"]["workId"] if reg else None,
            }
        return {
            sid: {"hasWork": sid in work,
                  "completedReply": sid in completed_replies,
                  **({"reviewPhase": review_phases[sid]} if sid in review_phases else {}),
                  "recovering": sid in recovering,
                  "pendingWork": sid in pending,
                  "reviewPassed": sid in passed and sid in markers
                  and work.get(sid, 0) <= markers[sid]
                  and _review_matches_work(lifecycles.get(sid), reviewed_work.get(sid)),
                  "goalOpen": sid in open_goals,
                  "queuedWork": sid in queued,
                  **lifecycle_facts(sid)}
            for sid in (work.keys() | review_phases.keys() | recovering | pending | queued | lifecycles.keys()
                        | open_goals | goal_outcomes.keys())
        }

    async def create_review_loop(self, state):
        async with self._engine.begin() as conn:
            # One enabled loop per source session; serialize enable calls.
            await conn.execute(
                select(sessions.c.id)
                .where(sessions.c.id == state["authorSessionId"])
                .with_for_update()
            )
            rows = (
                await conn.execute(
                    select(review_loops.c.id, review_loops.c.payload).where(
                        review_loops.c.session_id == state["authorSessionId"]
                    )
                )
            ).all()
            for identifier, payload in rows:
                previous = json.loads(payload)
                if identifier == state["id"]:
                    if previous["config"] != state["config"]:
                        raise ValueError("operationId already used")
                    return previous
                if (
                    previous["enabled"]
                    or previous.get("current", {}).get("path")
                    or previous.get("current", {}).get("preparing")
                ):
                    raise ValueError(
                        "session already has an enabled or cleaning review loop"
                    )
                previous["supersededBy"] = state["id"]
                await conn.execute(
                    update(review_loops)
                    .where(review_loops.c.id == identifier)
                    .values(payload=json.dumps(previous))
                )
            await conn.execute(
                insert(review_loops).values(
                    id=state["id"],
                    user_id=state["userId"],
                    session_id=state["authorSessionId"],
                    payload=json.dumps(state),
                    revision=0,
                    lease_until=0,
                )
            )
            await self._write_review_state(conn, state)
        return state

    async def get_review_loop(self, identifier, *, user_id):
        async with self._engine.connect() as conn:
            payload = (
                await conn.execute(
                    select(review_loops.c.payload, review_loops.c.user_epoch).where(
                        review_loops.c.id == identifier,
                        review_loops.c.user_id == user_id,
                    )
                )
            ).first()
        if payload is None:
            raise KeyError(identifier)
        return {**json.loads(payload[0]), "userEpoch": payload[1]}

    async def session_review_loop(self, session_id, *, user_id):
        async with self._engine.connect() as conn:
            rows = (
                (
                    await conn.execute(
                        select(review_loops.c.payload).where(
                            review_loops.c.session_id == session_id,
                            review_loops.c.user_id == user_id,
                        )
                    )
                )
                .scalars()
                .all()
            )
        return max(
            (json.loads(row) for row in rows),
            key=lambda row: row["createdAt"],
            default=None,
        )

    async def review_loop_ids(self):
        async with self._engine.connect() as conn:
            return [
                (row.id, row.user_id)
                for row in (
                    await conn.execute(
                        select(review_loops.c.id, review_loops.c.user_id)
                    )
                ).all()
            ]

    async def interrupt_review_participant(self, session, kind):
        # One row lock arbitrates an incoming interruption and the worker's next paid exchange.
        from sqlalchemy import cast
        from sqlalchemy.dialects.postgresql import JSONB

        payload = cast(review_loops.c.payload, JSONB)
        query = (
            select(review_loops)
            .where(
                (review_loops.c.session_id == session.id)
                | (payload["current"]["reviewerSessionId"].astext == session.id)
                | (payload["current"]["repairSessionId"].astext == session.id)
            )
            .with_for_update()
        )
        async with self._engine.begin() as conn:
            for row in (await conn.execute(query)).mappings():
                state = json.loads(row["payload"])
                current = state["current"]
                role = state["stage"]
                participant = (
                    current.get("reviewerSessionId")
                    if role == "reviewer"
                    else current.get("repairSessionId", state["authorSessionId"])
                    if role == "author"
                    else None
                )
                if participant != session.id or state.get("supersededBy"):
                    continue
                if state.get("interruption"):
                    return True
                if not state["enabled"] or not state.get("authorization"):
                    continue
                interruption = {
                    "role": role,
                    "kind": kind,
                    "sessionId": session.id,
                    "round": state["round"],
                    "key": current.get("clientMessageId"),
                }
                question = (
                    "审核方中断，换哪个 AI 继续审，或暂停审核？"
                    if role == "reviewer"
                    else "修复方中断，换哪个 AI 继续修复，或停下来？"
                )
                state.update(
                    interruption=interruption,
                    enabled=False,
                    state="decision_required",
                    pauseReason=kind,
                    question=question,
                )
                await conn.execute(
                    update(review_loops)
                    .where(review_loops.c.id == row["id"])
                    .values(
                        payload=json.dumps(state), revision=review_loops.c.revision + 1
                    )
                )
                return True
        return False

    async def claim_review_loop(self, identifier, *, user_id):
        now = time.time()
        async with self._engine.begin() as conn:
            result = await conn.execute(
                update(review_loops)
                .where(
                    review_loops.c.id == identifier,
                    review_loops.c.user_id == user_id,
                    review_loops.c.lease_until < now,
                )
                .values(lease_until=now + 900)
            )
        return bool(result.rowcount)

    async def save_review_loop(self, state):
        async with self._engine.begin() as conn:
            await conn.execute(
                select(sessions.c.id)
                .where(sessions.c.id == state["authorSessionId"])
                .with_for_update()
            )
            current = (
                await conn.execute(
                    select(review_loops.c.payload).where(
                        review_loops.c.id == state["id"]
                    )
                )
            ).scalar_one()
            stored = json.loads(current)
            if (
                stored.get("interruption")
                and not state.get("interruption")
                and state.get("handledInterruption") != stored["interruption"]
            ):
                state.update(
                    {
                        key: stored[key]
                        for key in (
                            "interruption",
                            "enabled",
                            "state",
                            "pauseReason",
                            "question",
                        )
                    }
                )
            if stored.get("supersededBy"):
                raise ValueError("review loop superseded by a new enable cycle")
            await self._write_review_state(conn, state)
            await conn.execute(
                update(review_loops)
                .where(
                    review_loops.c.id == state["id"],
                    review_loops.c.user_id == state["userId"],
                )
                .values(payload=json.dumps(state), revision=review_loops.c.revision + 1)
            )

    async def _write_review_state(self, conn, state):
        await conn.execute(
            update(sessions)
            .where(sessions.c.id == state["authorSessionId"])
            .values(review_state=state["state"])
        )
        groups = (
            await conn.execute(
                select(task_groups.c.id, task_groups.c.state_json)
                .where(
                    task_groups.c.user_id == state["userId"],
                    task_groups.c.project_id == state["projectId"],
                )
                .with_for_update()
            )
        ).all()
        for identifier, payload in groups:
            group = json.loads(payload)
            affected = [
                candidate
                for candidate in group.get("candidates", [])
                if candidate.get("sessionId") == state["authorSessionId"]
            ]
            if affected:
                group["reviewState"] = state["state"]
                for candidate in affected:
                    candidate["reviewState"] = state["state"]
                await conn.execute(
                    update(task_groups)
                    .where(task_groups.c.id == identifier)
                    .values(state_json=json.dumps(group))
                )

    async def release_review_loop(self, identifier, *, user_id):
        async with self._engine.begin() as conn:
            await conn.execute(
                update(review_loops)
                .where(
                    review_loops.c.id == identifier, review_loops.c.user_id == user_id
                )
                .values(lease_until=0)
            )

    async def note_review_user(self, session_id):
        async with self._engine.begin() as conn:
            await conn.execute(
                update(review_loops)
                .where(review_loops.c.session_id == session_id)
                .values(user_epoch=review_loops.c.user_epoch + 1)
            )

    async def purge_review_timeline(self, session_id):
        async with self._engine.begin() as conn:
            await conn.execute(
                delete(timeline_items).where(timeline_items.c.session_id == session_id)
            )

    async def claim_review_feedback(self, identifier, session_id, digest):
        from agent_server.infra.db.schema import review_feedback

        async with self._engine.begin() as conn:
            result = await conn.execute(
                insert(review_feedback)
                .values(
                    id=identifier,
                    session_id=session_id,
                    digest=digest,
                    status="dispatching",
                )
                .on_conflict_do_nothing()
                .returning(review_feedback.c.id)
            )
            inserted = result.scalar_one_or_none() is not None
            existing = (
                (
                    await conn.execute(
                        select(review_feedback).where(
                            review_feedback.c.id == identifier
                        )
                    )
                )
                .mappings()
                .one()
            )
            if existing["digest"] != digest or existing["session_id"] != session_id:
                raise ValueError(
                    "feedback operationId already used for different content"
                )
        return inserted, existing["status"]

    async def finish_review_feedback(self, identifier, status):
        from agent_server.infra.db.schema import review_feedback

        async with self._engine.begin() as conn:
            await conn.execute(
                update(review_feedback)
                .where(review_feedback.c.id == identifier)
                .values(status=status)
            )

    async def reserve_review_exchange(self, state):
        async with self._engine.begin() as conn:
            epoch = (
                await conn.execute(
                    select(review_loops.c.user_epoch, review_loops.c.payload)
                    .where(
                        review_loops.c.id == state["id"],
                        review_loops.c.user_id == state["userId"],
                    )
                    .with_for_update()
                )
            ).one()
            epoch, stored = epoch
            persisted = json.loads(stored)
            if (
                persisted.get("interruption")
                or not persisted.get("authorization")
                or not persisted["enabled"]
            ):
                raise ValueError("审核已暂停")
            if state.get("observedEpoch", 0) != epoch:
                state["exchanges"] = 0
                state["segmentRounds"] = 0
                state["observedEpoch"] = epoch
            if state["exchanges"] >= state["config"]["maxExchanges"]:
                return False
            state["exchanges"] += 1
            await conn.execute(
                update(review_loops)
                .where(review_loops.c.id == state["id"])
                .values(payload=json.dumps(state), revision=review_loops.c.revision + 1)
            )
        return True


def _review_matches_work(register, reviewed_work_id):
    """R1: with lifecycle facts, a pass counts only for the work it reviewed.

    Sessions without lifecycle facts (legacy) keep the existing timeline rule.
    """
    if register is None:
        return True
    return reviewed_work_id is not None and reviewed_work_id == register["work"]["workId"]


def _goal_stopped_current_work(register, outcome):
    """A failed/cleared Goal stops the current work only if it ended after that work began."""
    if register is None or outcome is None:
        return False
    from datetime import datetime

    _status, ended_at = outcome
    if not ended_at:
        return True
    try:
        ended = datetime.fromisoformat(ended_at).timestamp()
    except ValueError:
        return True  # unreadable: never let it complete
    return ended >= register["work"]["acceptedAt"]
