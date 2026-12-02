import { apiClient } from "@/lib/api"

export type DiffAnchor = { path: string; side: "old" | "new"; line: number; originalLine: string; fingerprint: string; base: string }
export type InlineComment = { id: string; anchor: DiffAnchor; body: string; expired?: boolean }
export type InlineFeedback = { operationId: string; source: "inline"; content: string }
export type InlineBatch = { operationId: string; comments: InlineComment[]; feedback: InlineFeedback; receipt?: string; status?: "pending" | "responded"; responseItemId?: string | null }
export type InlineView = { available: boolean; deliveryAvailable: boolean; reason: string | null; diff: { base: string | null; files: { path: string; patch: string; lines: DiffAnchor[]; rows: { text: string; anchor: DiffAnchor | null }[] }[] }; batches: InlineBatch[] }
export type InlineRequest = { operationId: string; comments: InlineComment[] }
const path = (id: string) => `/sessions/${encodeURIComponent(id)}`
export const inlineCommentsApi = {
  view: (token: string, id: string) => apiClient.get<InlineView>(`${path(id)}/inline-comments`, { token }),
  prepare: (token: string, id: string, request: InlineRequest) => apiClient.post<{ feedback: InlineFeedback; batch: InlineBatch }>(`${path(id)}/inline-comments/prepare`, request, { token }),
  send: (token: string, id: string, feedback: InlineFeedback) => apiClient.post<{ status: string; message: string }>(`${path(id)}/review-feedback`, feedback, { token }),
}

// Keep the prepared payload on uncertain responses; callers retry this same operation.
export async function sendInlineBatch(token: string, sessionId: string, request: InlineRequest) {
  const prepared = await inlineCommentsApi.prepare(token, sessionId, request)
  return inlineCommentsApi.send(token, sessionId, prepared.feedback)
}
