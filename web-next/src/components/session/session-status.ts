/**
 * The frozen design's status vocabulary.
 *
 * The runtime status column has exactly eight user-visible labels:
 * 运行中 / 等待中 / 等待批准 / 空闲 / 额度用完 / 出错 / 疑似卡住 / 停止中.
 * Review-loop states are not runtime statuses: `pending_review` is only a
 * session-row marker, while `decision_required` ("熔断待拍板") replaces the
 * header capsule for groups and their member sessions.
 */
export type SessionStatusLabelKey =
  | "running"
  | "waiting"
  | "waitingApproval"
  | "idle"
  | "limited"
  | "error"
  | "suspectedStuck"
  | "stopping"
  | "pendingReview"
  | "fuse"

const RUNTIME_LABEL: Record<string, SessionStatusLabelKey> = {
  running: "running",
  pending: "waiting",
  waiting: "waiting",
  waiting_approval: "waitingApproval",
  idle: "idle",
  limited: "limited",
  error: "error",
  blocked: "error",
  // A lost connector is a stopped session, never a ninth label.
  disconnected: "stopping",
  stopping: "stopping",
  suspected_stuck: "suspectedStuck",
}

export function runtimeStatusLabelKey(status: string | null | undefined): SessionStatusLabelKey {
  return RUNTIME_LABEL[status ?? ""] ?? "idle"
}

export function sessionHeaderStatusKey(
  status: string | null | undefined,
  options: { reviewState?: string | null; suspectedStuck?: boolean } = {},
): SessionStatusLabelKey {
  if (options.reviewState === "decision_required") return "fuse"
  if (options.suspectedStuck) return "suspectedStuck"
  return runtimeStatusLabelKey(status)
}

/** Returns the second-line marker for a session row, if the review state has one. */
export function sessionRowMarkerKey(reviewState: string | null | undefined): SessionStatusLabelKey | null {
  return reviewState === "pending_review" ? "pendingReview" : null
}
