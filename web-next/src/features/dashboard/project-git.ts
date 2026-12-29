import { apiClient } from "@/lib/api"

export type ProjectGitStatus = { kind: "repository" | "folder"; managed: boolean; enabled: boolean; eligible: boolean; reason: string | null; root: string; needsBaseline: boolean }
export type ArchivePurpose = "baseline" | "accepted"
export type ArchivePreview = { purpose: ArchivePurpose; token: string; files: { path: string; status: string; bytes: number }[]; excluded: string[] }
const path = (id: string) => `/projects/${encodeURIComponent(id)}/git`
export const projectGitApi = {
  status: (token: string, id: string, signal?: AbortSignal) => apiClient.get<ProjectGitStatus>(path(id), { token, signal }),
  initialize: (token: string, id: string) => apiClient.post<ProjectGitStatus>(`${path(id)}/initialize`, {}, { token }),
  settings: (token: string, id: string, enabled: boolean) => apiClient.post<ProjectGitStatus>(`${path(id)}/settings`, { enabled }, { token }),
  preview: (token: string, id: string, purpose: ArchivePurpose) => apiClient.post<ArchivePreview>(`${path(id)}/preview`, { purpose }, { token }),
  archive: (token: string, id: string, preview: ArchivePreview) => apiClient.post<{ commit: string; changed: boolean }>(`${path(id)}/archive`, { purpose: preview.purpose, token: preview.token }, { token }),
}
