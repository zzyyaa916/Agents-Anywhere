import { apiClient, apiPath } from "@/lib/api"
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

export type CommitteeAttachment = {
  fileId: string
  name: string
  size?: number | null
  mediaType?: string | null
  sha256?: string | null
  createdAt?: string | null
  downloadUrl?: string | null
  openUrl?: string | null
}

export type CommitteeMessage = {
  sender: string
  senderName?: string | null
  senderRuntime?: string | null
  mentions: string[]
  content: string
  round: number
  group: number
  skills?: string[]
  agreements?: string[]
  disagreements?: string[]
  attachments?: CommitteeAttachment[]
  planMode?: boolean
  goal?: string | null
  createdAt?: string | null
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
  createdAt?: string | null
  lastActivityAt?: string | null
  endedAt?: string | null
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

export type ServerGroupEntry = {
  key: string
  committeeId: string | null
  taskGroupId: string | null
  projectId: string | null
  name: string
  lastActivityAt: string | null
  committee: Committee | null
  taskGroup: TaskGroup | null
}

function committeePath(id: string): string {
  return `/committees/${encodeURIComponent(id)}`
}

export const committeesApi = {
  list: (token: string) => apiClient.get<{ committees: Committee[] }>("/committees", { token }),
  get: (token: string, id: string) => apiClient.get<Committee>(committeePath(id), { token }),
  create: (token: string, body: CommitteeCreateInput) => apiClient.post<Committee>("/committees", body, { token }),
  message: (
    token: string,
    id: string,
    body: { operationId: string; content: string; skills?: string[]; attachments?: { fileId: string }[]; planMode?: boolean; goal?: string },
  ) => apiClient.post<Committee>(`${committeePath(id)}/messages`, body, { token }),
  uploadAttachments: (token: string, id: string, files: File[]) => {
    const form = new FormData()
    for (const file of files) form.append("files", file, file.name)
    return apiClient.post<{ attachments: CommitteeAttachment[]; serverTime: string }>(
      `${committeePath(id)}/attachments`,
      form,
      { token },
    )
  },
  conclude: (token: string, id: string) => apiClient.post<Committee>(`${committeePath(id)}/conclude`, {}, { token }),
  patchMember: (
    token: string,
    id: string,
    runtimeId: string,
    body: { model?: string | null; effort?: string | null; speakMode?: SpeakMode },
  ) => apiClient.patch<Committee>(`${committeePath(id)}/members/${encodeURIComponent(runtimeId)}`, body, { token }),
}

// The navigation badge and list mount together. Share only same-account reads.
type GroupList = { groups: ServerGroupEntry[] }
const pendingLists = new Map<string, Promise<GroupList>>()
let recentList: { token: string; groups: ServerGroupEntry[]; until: number } | undefined

export const groupsApi = {
  async remove(token: string, groupKey: string) {
    await apiClient.delete(`/groups/${encodeURIComponent(groupKey)}`, { token, signal: AbortSignal.timeout(12000) })
    pendingLists.delete(token)
    if (recentList?.token === token) recentList = undefined
  },
  recent(token: string) {
    return recentList?.token === token && recentList.until > Date.now() ? recentList.groups : undefined
  },
  list(token: string) {
    const pending = pendingLists.get(token)
    if (pending) return pending
    const request = apiClient.get<GroupList>("/groups", { token, signal: AbortSignal.timeout(10000) })
      .then(result => {
        if (pendingLists.get(token) === request && Array.isArray(result.groups)) {
          const entry = { token, groups: result.groups, until: Date.now() + 30000 }
          recentList = entry
          window.setTimeout(() => { if (recentList === entry) recentList = undefined }, 30000)
        }
        return result
      })
      .finally(() => { if (pendingLists.get(token) === request) pendingLists.delete(token) })
    pendingLists.set(token, request)
    return request
  },
  get: (token: string, groupKey: string) =>
    apiClient.get<ServerGroupEntry>(`/groups/${encodeURIComponent(groupKey)}`, { token, signal: AbortSignal.timeout(10000) }),
  ensureCommittee: (token: string, groupKey: string) =>
    apiClient.post<{ committee: Committee; committeeId: string }>(
      `/groups/${encodeURIComponent(groupKey)}/committee`,
      {},
      { token },
    ),
  ensureTaskGroup: (token: string, groupKey: string) =>
    apiClient.post<{ taskGroup: TaskGroup; taskGroupId: string }>(
      `/groups/${encodeURIComponent(groupKey)}/task-group`,
      {},
      { token },
    ),
}

/** Build an authenticated open URL for a committee attachment card. */
export function committeeAttachmentOpenUrl(token: string, committeeId: string, fileId: string): string {
  return `${apiPath(`/committees/${encodeURIComponent(committeeId)}/attachments/${encodeURIComponent(fileId)}/open`)}?token=${encodeURIComponent(token)}`
}

/** The group list is a cross-project view; the task-group API is project-scoped. */
export async function listAllTaskGroups(token: string, projectIds: string[]): Promise<TaskGroup[]> {
  if (projectIds.length === 0) return []
  const pages = await Promise.allSettled(projectIds.map((projectId) => taskGroupsApi.list(token, projectId)))
  return pages.flatMap((page) => page.status === "fulfilled" ? page.value.groups : [])
}

export type { InlineAttachmentRef }
