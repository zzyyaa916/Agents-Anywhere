import type { ResumeView } from "@/features/auto-resume/api"

// Recovery is a presentation state. Never use it as a runtime permission or dispatch signal.
export type SessionStatusLabelKey =
  | "running"
  | "waiting"
  | "waitingApproval"
  | "idle"
  | "limited"
  | "error"
  | "suspectedStuck"
  | "quotaRecovery"
  | "balanceRecovery"
  | "resuming"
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
  options: { reviewState?: string | null; suspectedStuck?: boolean; resume?: ResumeView | null } = {},
): SessionStatusLabelKey {
  if (options.reviewState === "decision_required") return "fuse"
  const resume = options.resume
  if (resume?.available && resume.enabled && ["idle", "error", "limited", "suspected_stuck"].includes(status ?? "")) {
    if (resume.pending?.state === "sending") return "resuming"
    if (resume.pending?.state === "waiting" || resume.pending?.state === "claimed") {
      return resume.pending.type === "balance" ? "balanceRecovery" : "quotaRecovery"
    }
  }
  if (options.suspectedStuck) return "suspectedStuck"
  return runtimeStatusLabelKey(status)
}

/** Returns the second-line marker for a session row, if the review state has one. */
export function sessionRowMarkerKey(reviewState: string | null | undefined): SessionStatusLabelKey | null {
  return reviewState === "pending_review" ? "pendingReview" : null
}
