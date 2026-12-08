from typing import get_args

from agent_server.core.models import SessionStatus

# Values published by the review-loop contract and task group service.
REVIEW = ("pending_review", "reviewing", "needs_changes", "decision_required")
COLUMNS = (
    *REVIEW,
    "preparing",
    "ready",
    "merging",
    "merged",
    "conflict",
    "merge_blocked",
    "unknown",
    *get_args(SessionStatus),
)


LABELS = {
    "unknown": "未知",
    "merging": "合并中",
    "merged": "已合并",
    "conflict": "合并冲突",
    "merge_blocked": "合并受阻",
    "pending_review": "待审",
    "reviewing": "审中",
    "needs_changes": "待改",
    "decision_required": "熔断待拍板",
    "preparing": "任务组准备中",
    "ready": "任务组就绪",
    "idle": "空闲",
    "running": "运行中",
    "stopping": "停止中",
    "waiting": "等待中",
    "pending": "排队中",
    "waiting_approval": "等待批准",
    "error": "错误",
    "limited": "已限额",
    "blocked": "受阻",
}


# Unknown and empty states stay in todo; only durable completion evidence yields done.
ACTIVE = {"running", "stopping", "waiting_approval", "error", "limited", "blocked", "merging"}


def automatic_column(state, *, has_work=False, review_passed=False, recovering=False, pending_work=False,
                     execution_finished=False, execution_stopped=False, review_required=False,
                     goal_open=False, queued_work=False):
    if pending_work and state not in {"error", *REVIEW}:
        return "doing"
    if state == "error":
        return "doing" if recovering else "review"
    if state in ACTIVE:
        return "doing"
    if recovering:
        return "doing"
    if queued_work and state not in REVIEW:
        # A-9: undispatched queued work blocks completion but is not "doing".
        return "review" if has_work or execution_stopped or execution_finished else "todo"
    if goal_open:
        # An unfinished Goal is an outstanding execution obligation.
        return "review" if state in REVIEW or execution_stopped or has_work else "todo"
    if execution_stopped and state in {"idle", *REVIEW}:
        return "review"
    if review_passed and not pending_work and state in {"idle", *REVIEW}:
        return "done"
    # R1: native normal end + host drain + no obligation; review only if required.
    if execution_finished and state == "idle" and not review_required:
        return "done"
    if state in {*REVIEW, "conflict", "merge_blocked"}:
        return "review"
    if state == "merged":
        return "done"
    if state == "idle" and has_work:
        return "review"
    return "todo"


def group_column(group, sessions_by_id, progress=None):
    progress = progress or {}
    phase = group.get("phase")
    merge = (group.get("merge") or {}).get("status")
    if phase == "merging":
        return "doing"
    if phase == "ready" and merge == "merged":
        return "done"
    if phase == "ready" and merge in {"conflict", "blocked"}:
        return "review"
    if phase != "ready":
        return automatic_column(phase)
    candidates = [c for c in group.get("candidates", []) if c.get("phase") != "discarded"]
    statuses = [getattr(sessions_by_id.get(c.get("sessionId")), "status", c.get("status")) for c in candidates]
    if any(automatic_column(status, recovering=progress.get(c.get("sessionId"), {}).get("recovering", False)) == "doing"
           for c, status in zip(candidates, statuses)):
        return "doing"
    # Only durable runnable work beats a different candidate's review obligation.
    if any(progress.get(c.get("sessionId"), {}).get("pendingWork", False)
           and status != "error"
           and getattr(sessions_by_id.get(c.get("sessionId")), "reviewState", None) not in REVIEW
           for c, status in zip(candidates, statuses)):
        return "doing"
    # A historical group review cannot hide newly claimed dispatch. A candidate
    # still waiting for its own review is not evidence of executable work.
    if any(c.get("phase") == "dispatching" and status != "error"
           and getattr(sessions_by_id.get(c.get("sessionId")), "reviewState", None) not in REVIEW
           for c, status in zip(candidates, statuses)):
        return "doing"
    if (group.get("reviewState") in REVIEW or "error" in statuses
            or any(getattr(sessions_by_id.get(c.get("sessionId")), "reviewState", None) in REVIEW
                   for c in candidates)
            or any(c.get("phase") == "unknown" for c in candidates)):
        return "review"
    if not candidates or any(c.get("phase") != "sent" or status in {"pending", "waiting"}
                             for c, status in zip(candidates, statuses)):
        return "todo"
    # A stopped candidate is awaiting selection/review/merge, never automatically done.
    return "review" if all(status == "idle" for status in statuses) else "todo"


def task_board(sessions, groups, projects, project_id=None, runtime_id=None, progress=None):
    progress = progress or {}
    sessions_by_id = {session.id: session for session in sessions}
    columns = {
        key: {
            "state": key,
            "label": LABELS[key],
            "sessions": 0,
            "groups": 0,
            "cards": [],
        }
        for key in COLUMNS
    }
    visible = {session.id for session in sessions if not session.archived}
    activity_by_id = {session.id: session.lastActivityAt for session in sessions}
    project_names = {project.id: project.name for project in projects}
    project_options = {}
    runtime_options = set()

    def add(
        state,
        kind,
        identifier,
        title,
        project,
        runtimes,
        activity,
        session_id,
        automatic=None,
    ):
        project_options[project or ""] = project_names.get(project, project or "—")
        runtime_options.update(runtimes)
        if project_id is not None and project_id != (project or ""):
            return
        if runtime_id is not None and runtime_id not in runtimes:
            return
        column = columns.get(state, columns["unknown"])
        column[kind] += 1
        column["cards"].append({
            "id": identifier,
            "sessionId": session_id,
            "kind": kind,
            "title": title,
            "project": project_options[project or ""],
            "runtimes": runtimes,
            "lastActivityAt": activity,
            "automaticColumn": automatic,
            "workRevision": progress.get(session_id, {}).get("workRevision") if kind == "sessions" else None,
        })

    for session in sessions:
        if session.id in visible:
            review = getattr(session, "reviewState", None)
            add(
                review if review in REVIEW else session.status,
                "sessions",
                session.id,
                session.title or session.id,
                session.projectId,
                [session.runtimeId or session.runtime],
                session.lastActivityAt,
                session.id,
                automatic=automatic_column(
                    session.status if session.status in ACTIVE else (review if review in REVIEW else session.status),
                    recovering=progress.get(session.id, {}).get("recovering", False),
                    has_work=progress.get(session.id, {}).get("hasWork", False),
                    pending_work=progress.get(session.id, {}).get("pendingWork", False),
                    review_passed=progress.get(session.id, {}).get("reviewPassed", False),
                    execution_finished=progress.get(session.id, {}).get("executionFinished", False),
                    execution_stopped=progress.get(session.id, {}).get("executionStopped", False),
                    review_required=progress.get(session.id, {}).get("reviewRequired", False),
                    goal_open=progress.get(session.id, {}).get("goalOpen", False),
                    queued_work=progress.get(session.id, {}).get("queuedWork", False),
                ),
            )
    for group in groups:
        candidates = group["candidates"]
        ids = [
            candidate["sessionId"]
            for candidate in candidates
            if candidate.get("sessionId") in visible
        ]
        selected = group.get("selected")
        preferred = (
            candidates[selected].get("sessionId")
            if isinstance(selected, int) and 0 <= selected < len(candidates)
            else None
        )
        destination = preferred if preferred in ids else next(iter(ids), None)
        activity = max(
            [
                group.get("lastActivityAt") or group["createdAt"],
                *(activity_by_id[id] for id in ids if activity_by_id[id]),
            ]
        )
        review = group.get("reviewState")
        phase = group.get("phase")
        outcome = (group.get("merge") or {}).get("status")
        if phase == "ready" and outcome in {"merged", "conflict", "blocked"}:
            phase = "merge_blocked" if outcome == "blocked" else outcome
        add(
            review if phase == "ready" and review in REVIEW else phase,
            "groups",
            group["id"],
            group["request"]["content"],
            group["projectId"],
            sorted({target["runtimeId"] for target in group["request"]["candidates"]}),
            activity,
            destination,
            automatic=group_column(group, sessions_by_id, progress),
        )
    return {
        "columns": list(columns.values()),
        "projects": project_options,
        "runtimes": sorted(runtime_options),
    }
