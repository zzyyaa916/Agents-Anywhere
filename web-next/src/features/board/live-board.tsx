"use client"

import * as React from "react"
import { useAuth } from "@/components/auth/auth-context"
import { useWorkspace } from "@/components/workspace-context"
import { mergeBoardSnapshot, type BoardApiResponse } from "./model"
import { readBoardSnapshot } from "./snapshot"

type Snapshot = { board: BoardApiResponse | null; error: string }
const empty: Snapshot = { board: null, error: "" }
const BoardContext = React.createContext({ ...empty, loading: true, refresh: () => {} })

export function useLiveBoard() {
  return React.useContext(BoardContext)
}

// Keep the badge, the unfiltered board and the open popover on one snapshot.
export function LiveBoardProvider({ children }: React.PropsWithChildren) {
  const { session } = useAuth()
  const { sessions, page } = useWorkspace()
  const token = session?.accessToken
  const [snapshot, setSnapshot] = React.useState<Snapshot & { owner?: string }>(empty)
  const current = snapshot.owner === session?.userId ? snapshot : empty
  const [revision, refresh] = React.useReducer((n: number) => n + 1, 0)
  const owner = session?.userId
  const decisions = sessions.filter(s => !s.archived && (s.status === "waiting_approval" || s.reviewState))
    .map(s => [s.id, s.status, s.reviewState].join(":")).sort().join("|")

  React.useEffect(() => {
    if (!token) {
      setSnapshot(empty)
      return
    }
    let active = true
    let timer: number | undefined
    const read = async () => {
      if (document.hidden) return
      try {
        const result = await readBoardSnapshot(token)
        if (active) setSnapshot(prev => ({
          owner, error: "", board: mergeBoardSnapshot(prev.owner === owner ? prev.board : null, result),
        }))
      } catch (cause) {
        if (active) setSnapshot(prev => ({
          owner, board: prev.owner === owner ? prev.board : null,
          error: cause instanceof Error ? cause.message : String(cause),
        }))
      } finally {
        if (active) timer = window.setTimeout(read, 10000)
      }
    }
    const resume = () => { if (!document.hidden) refresh() }
    document.addEventListener("visibilitychange", resume)
    void read()
    return () => {
      active = false
      window.clearTimeout(timer)
      document.removeEventListener("visibilitychange", resume)
    }
  }, [owner, token, decisions, revision, page === "board"])

  const { board, error } = token ? current : empty
  const value = React.useMemo(() => ({
    board, error, loading: !!token && !board && !error, refresh,
  }), [board, error, token])
  return <BoardContext.Provider value={value}>{children}</BoardContext.Provider>
}
