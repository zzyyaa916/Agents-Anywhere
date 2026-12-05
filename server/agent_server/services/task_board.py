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
    *get_args(SessionStatus),
)


LABELS = {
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


def task_board(sessions, groups, projects, project_id=None, runtime_id=None):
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
        board_column=None,
    ):
        project_options[project or ""] = project_names.get(project, project or "—")
        runtime_options.update(runtimes)
        if project_id is not None and project_id != (project or ""):
            return
        if runtime_id is not None and runtime_id not in runtimes:
            return
        column = columns[state]
        column[kind] += 1
        column["cards"].append(
            dict(
                id=identifier,
                sessionId=session_id,
                kind=kind,
                title=title,
                project=project_options[project or ""],
                runtimes=runtimes,
                lastActivityAt=activity,
                **({"boardColumn": board_column} if board_column else {}),
            )
        )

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
                board_column=getattr(session, "manualPhase", None),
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
        phase = group["phase"]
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
            board_column=group.get("manualPhase"),
        )
    return {
        "columns": list(columns.values()),
        "projects": project_options,
        "runtimes": sorted(runtime_options),
    }
