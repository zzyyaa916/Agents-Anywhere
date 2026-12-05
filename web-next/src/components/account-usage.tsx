"use client"

import * as React from "react"
import { useAuth } from "@/components/auth/auth-context"
import { apiClient } from "@/lib/api"

type UsageWindow = { kind: string; modelScope: string | null; usedPercent?: number; remainingPercent: number; resetsAt: string | null; windowDurationMins: number; source?: "event" | "probe" | null; receivedAt?: string | null; ageSeconds?: number | null }
type Snapshot = { runtime: string; accountKey: string; accountLabel: string; planType: string | null; windows: UsageWindow[]; fetchedAt: string | null; stale: boolean; errorCode?: string | null; parseWarnings?: ParseWarning[]; bindings: { connectorId: string; runtimeId: string }[] }
type ParseWarning = { field: string; reason: string }
type Refresh = { status: "idle" | "running" | "success" | "retry" | "offline" | "circuit" | "disabled"; nextAllowedAt?: string | null; completedAt?: string | null; errorCode?: string | null; parseWarnings?: ParseWarning[] }
type Response = { snapshots: Snapshot[]; unavailable: string[]; serverTime?: string; refresh?: Refresh }
type State = { data: Response | null; busy: boolean; failed: boolean; elapsed: number; read: () => Promise<void>; refresh: () => Promise<void> }
const Context = React.createContext<State>({ data: null, busy: false, failed: false, elapsed: 0, read: async () => {}, refresh: async () => {} })
export const useAccountUsage = () => React.useContext(Context)
export const localTime = (value: string | null) => value === null ? "—" : new Date(value).toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false })
export function AccountUsageProvider({ children }: { children: React.ReactNode }) {
  const { session } = useAuth()
  const token = session?.accessToken
  const [saved, setSaved] = React.useState<{ token: string; data: Response; at: number } | null>(null)
  const [busy, setBusy] = React.useState(false)
  const [failed, setFailed] = React.useState(false)
  const [tick, setTick] = React.useState(() => performance.now())
  const active = React.useRef(token)
  const sending = React.useRef(false)
  const readRevision = React.useRef(0)
  active.current = token
  const read = React.useCallback(async (manual = false) => {
    if (!token) return
    const revision = ++readRevision.current
    try {
      const data = manual ? await apiClient.post<Response>("/account-usage/refresh", {}, { token }) : await apiClient.get<Response>("/account-usage", { token })
      if (active.current === token && readRevision.current === revision) {
        const at = performance.now()
        setSaved({ token, data, at }); setTick(at); setFailed(false)
      }
    } catch {
      // Transport failures affect only the refresh control, never the cached values or their age.
      if (active.current === token && readRevision.current === revision) setFailed(true)
    }
  }, [token])
  React.useEffect(() => { void read() }, [read])
  React.useEffect(() => {
    const timer = setInterval(() => setTick(performance.now()), 1000)
    return () => clearInterval(timer)
  }, [])
  const refresh = React.useCallback(async () => {
    if (sending.current) return
    sending.current = true; setBusy(true)
    try { await read(true) } finally { sending.current = false; setBusy(false) }
  }, [read])
  const current = saved && saved.token === token ? saved : null
  const data = current?.data ?? null
  const elapsed = current ? Math.max(0, (tick - current.at) / 1000) : 0
  React.useEffect(() => {
    if (data?.refresh?.status !== "running") return
    const timer = setInterval(() => void read(), 1500)
    return () => clearInterval(timer)
  }, [read, data?.refresh?.status])
  return <Context.Provider value={{ data, busy, failed, elapsed, read, refresh }}>{children}</Context.Provider>
}

export function SessionUsageNotice({ connectorId, runtimeId }: { connectorId: string; runtimeId?: string }) {
  const { data, elapsed } = React.useContext(Context)
  const matches = data?.snapshots.filter(s => s.bindings.some(b => b.connectorId === connectorId && b.runtimeId === runtimeId)) ?? []
  const now = data?.serverTime ? Date.parse(data.serverTime) + elapsed * 1000 : Date.now()
  return <>{matches.flatMap(s => s.windows.filter(w => w.kind === "five_hour" && w.remainingPercent <= 20 && w.resetsAt !== null && Date.parse(w.resetsAt) > now).map((w, index) =>
    <div role="status" key={`${s.accountKey}-${index}`} className={`px-4 py-2 text-sm ${w.remainingPercent === 0 ? "bg-amber-100 text-amber-950 dark:bg-amber-950 dark:text-amber-100" : "bg-muted"}`}>
      {s.runtime === "codex" ? "Codex" : "Claude Code"} 5 小时窗口仅剩 {Math.round(w.remainingPercent)}%，{localTime(w.resetsAt)} 重置{s.stale ? "（数据已过期）" : ""}
    </div>))}</>
}
