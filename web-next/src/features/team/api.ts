import { apiClient } from "@/lib/api"
import type { InlineAttachmentRef } from "@/features/dashboard/types"
import { taskGroupsApi, type TaskGroup } from "@/features/task-groups/api"
import type { SpeakMode } from "@/features/team/model"

export type CommitteeMember = {
  connectorId?: string | null
  runtimeId: string
  runtime: string
  name: string
  available?: boolean
  reason?: string
  activity: "silent" | "mentioned" | "active"
  speakMode?: SpeakMode
  model?: string | null
  effort?: string | null
}

export type CommitteeMessage = {
  sender: string
  mentions: string[]
  content: string
  round: number
  group: number
  skills?: string[]
  agreements?: string[]
  disagreements?: string[]
}

export type CommitteeSummary = {
  text?: string
  consensus?: string[]
  disagreements?: { sender: string; content: string }[]
  views?: { sender: string; name: string; content: string }[]
}

export type Committee = {
  id: string
  userId?: string
  connectorId: string
  projectId?: string | null
  topic: string
  members: CommitteeMember[]
  status: "running" | "finished" | "result_unknown" | string
  round: number
  group: number
  maxRounds: number
  messages: CommitteeMessage[]
  summary?: CommitteeSummary | null
  error?: string | null
  usageLinks?: Array<Record<string, unknown>>
  operations?: string[]
}

export type CommitteeCreateInput = {
  connectorId: string
  projectId?: string | null
  topic: string
  members: Array<{
    connectorId?: string
    runtimeId: string
    speakMode?: SpeakMode
    model?: string | null
    effort?: string | null
  }>
  maxRounds?: number
  skills?: string[]
}

function committeePath(id: string): string {
  return `/committees/${encodeURIComponent(id)}`
}

export const committeesApi = {
  list: (token: string) => apiClient.get<{ committees: Committee[] }>("/committees", { token }),
  get: (token: string, id: string) => apiClient.get<Committee>(committeePath(id), { token }),
  create: (token: string, body: CommitteeCreateInput) => apiClient.post<Committee>("/committees", body, { token }),
  message: (token: string, id: string, body: { operationId: string; content: string; skills?: string[] }) =>
    apiClient.post<Committee>(`${committeePath(id)}/messages`, body, { token }),
  patchMember: (
    token: string,
    id: string,
    runtimeId: string,
    body: { model?: string | null; effort?: string | null; speakMode?: SpeakMode },
  ) => apiClient.patch<Committee>(`${committeePath(id)}/members/${encodeURIComponent(runtimeId)}`, body, { token }),
}

/** The group list is a cross-project view; the task-group API is project-scoped. */
export async function listAllTaskGroups(token: string, projectIds: string[]): Promise<TaskGroup[]> {
  if (projectIds.length === 0) return []
  const pages = await Promise.allSettled(projectIds.map((projectId) => taskGroupsApi.list(token, projectId)))
  return pages.flatMap((page) => page.status === "fulfilled" ? page.value.groups : [])
}

export type { InlineAttachmentRef }
