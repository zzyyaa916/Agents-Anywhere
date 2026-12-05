import type { InlineAttachmentRef } from "@/features/dashboard/types"
import { apiClient } from "@/lib/api"

export type CandidateTarget = { runtime: string; runtimeId: string; selections: Record<string, string | null> }
export type CandidateTestResult = {
  status: "passed" | "failed" | "not_run"
  summary?: string | null
  counts?: Record<string, number>
}
export type TaskGroup = {
  reviewState?: string | null; manualPhase?: "todo" | "doing" | "review" | "done" | null;
  id: string; projectId: string; createdAt: string; lastActivityAt?: string; phase: "preparing" | "ready" | "merging"; selected: number | null
  base?: string; baseBranch?: string | null; paths?: string[]; handoffBrief?: string
  mergeOperationId?: string; merge?: MergeResult
  request: { content: string; attachments?: InlineAttachmentRef[]; candidates: CandidateTarget[]; source?: { groupId: string; slot: number; mode: string } }
  candidates: { phase: "pending" | "dispatching" | "sent" | "unknown" | "discarded"; sessionId: string | null; status?: string; reviewState?: string | null; error?: string; tests?: CandidateTestResult | null }[]
}
export type MergeResult = { status: "merged" | "conflict" | "blocked"; targetBranch: string; commit?: string; mergedAt?: string; conflicts: string[]; message: string; cleanupPending: boolean; cleanedSlots: number[] }
export type CandidateDiff = { base: string; head: string; stat: string; diff: string }
const path = (id: string) => `/task-groups/${encodeURIComponent(id)}`
export const taskGroupsApi = {
  list: (token: string, projectId: string) => apiClient.get<{ groups: TaskGroup[] }>("/task-groups", { token, query: { projectId } }),
  get: (token: string, id: string) => apiClient.get<TaskGroup>(path(id), { token }),
  create: (token: string, body: { operationId: string; conversationAcknowledged?: boolean; projectId: string; content: string; attachments?: InlineAttachmentRef[]; candidates: CandidateTarget[] }) => apiClient.post<TaskGroup>("/task-groups", body, { token }),
  start: (token: string, id: string, slot: number) => apiClient.post<TaskGroup>(`${path(id)}/candidates/${slot}/start`, {}, { token }),
  diff: (token: string, id: string, slot: number) => apiClient.get<CandidateDiff>(`${path(id)}/candidates/${slot}/diff`, { token }),
  select: (token: string, id: string, slot: number) => apiClient.post<TaskGroup>(`${path(id)}/select`, { slot }, { token }),
  setPhase: (token: string, id: string, phase: "todo" | "doing" | "review" | "done") => apiClient.patch<TaskGroup>(`${path(id)}/phase`, { phase }, { token }),
  merge: (token: string, id: string, operationId: string) => apiClient.post<TaskGroup>(`${path(id)}/merge`, { operationId }, { token, signal: AbortSignal.timeout(190000) }),
  handoff: (token: string, id: string, body: { operationId: string; slot: number; mode: "review" | "continue"; target: CandidateTarget; instructions?: string; attachments?: { fileId: string }[] }) => apiClient.post<TaskGroup>(`${path(id)}/handoffs`, body, { token }),
  handoffSession: (token: string, id: string, body: { operationId: string; slot: number; mode: "review" | "continue"; target: CandidateTarget; instructions?: string; attachments?: { fileId: string }[] }) => apiClient.post<TaskGroup>(`/task-groups/from-session/${encodeURIComponent(id)}/handoffs`, body, { token }),
}

export function candidateStopped(candidate: TaskGroup["candidates"][number]) {
  return candidate.phase === "sent" && ["idle", "error", "limited"].includes(candidate.status ?? "")
}
