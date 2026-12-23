import { apiClient } from "@/lib/api"
import type { BoardApiResponse } from "./model"

const pending = new Map<string, Promise<BoardApiResponse>>()

export function readBoardSnapshot(token: string) {
  const current = pending.get(token)
  if (current) return current
  const request = apiClient.get<BoardApiResponse>("/task-groups/board", {
    token, signal: AbortSignal.timeout(10000),
  }).finally(() => pending.delete(token))
  pending.set(token, request)
  return request
}
