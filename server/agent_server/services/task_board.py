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


# "Review" means a person is needed. AI review loops are still running work.
ACTIVE = {"running", "stopping", "merging"}
HUMAN = {"waiting_approval", "decision_required", "conflict", "merge_blocked"}
AI_REVIEW = set(REVIEW) - HUMAN


def automatic_column(state, *, has_work=False, review_passed=False, recovering=False, pending_work=False,
                     execution_finished=False, execution_stopped=False, review_required=False,
                     goal_open=False, queued_work=False, completed_reply=False):
    if state in HUMAN:
        return "review"
    if state == "merged":
        return "done"
    if state in ACTIVE:
        return "doing"
    if recovering or state in {"error", "limited", "blocked"}:
        return "todo"
    if pending_work:
        return "doing"
    if state in AI_REVIEW and not review_passed:
        return "doing"
    if queued_work or goal_open or execution_stopped:
        return "todo"
    if review_passed and state in {"idle", *AI_REVIEW}:
        return "done"
    if state == "idle" and not review_required and (execution_finished or (has_work and completed_reply)):
        return "done"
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
    facts = [progress.get(c.get("sessionId"), {}) for c in candidates]
    reviews = [
        p.get("reviewPhase", getattr(sessions_by_id.get(c.get("sessionId")), "reviewState", c.get("reviewState")))
        for c, p in zip(candidates, facts)
    ]
    # The group mirrors its last review. Prefer current loop facts over that cached state.
    cached_review = None if any("reviewPhase" in p for p in facts) else group.get("reviewState")
    if cached_review == "decision_required" or "decision_required" in reviews or "waiting_approval" in statuses:
        return "review"
    recovering = any(p.get("recovering") for p in facts)
    if cached_review in AI_REVIEW and not recovering:
        return "doing"
    if any(review in AI_REVIEW and not p.get("recovering") for review, p in zip(reviews, facts)):
        return "doing"
    for c, status, p in zip(candidates, statuses, facts):
        if automatic_column(status, recovering=p.get("recovering")) == "doing":
            return "doing"
        if not p.get("recovering") and status not in {"error", "limited"} and (c.get("phase") == "dispatching" or p.get("pendingWork")):
            return "doing"
    if recovering:
        return "todo"
    # A passed candidate can be selected even if some alternatives were never started.
    if (any(p.get("reviewPassed") and c.get("phase") == "sent" for c, p in zip(candidates, facts))
            and all(c.get("phase") == "pending" or (
                c.get("phase") == "sent" and status == "idle" and not p.get("queuedWork")
                and not p.get("goalOpen") and not p.get("executionStopped")
            ) for c, status, p in zip(candidates, statuses, facts))):
        return "review"
    if not candidates or any(c.get("phase") != "sent" or status in {"pending", "waiting"}
                             for c, status in zip(candidates, statuses)):
        return "todo"
    # A ready group with all candidates delivered needs a human selection or merge.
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
            current_review = progress.get(session.id, {}).get("reviewPhase", review)
            state = session.status
            if current_review == "decision_required" or (state == "idle" and current_review in AI_REVIEW):
                state = current_review
            add(
                state,
                "sessions",
                session.id,
                session.title or session.id,
                session.projectId,
                [session.runtimeId or session.runtime],
                session.lastActivityAt,
                session.id,
                automatic=automatic_column(
                    state,
                    completed_reply=progress.get(session.id, {}).get("completedReply", False),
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
