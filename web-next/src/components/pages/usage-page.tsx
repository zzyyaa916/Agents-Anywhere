"use client"

import * as React from "react"
import { useTranslations } from "next-intl"

import { RefreshCw } from "lucide-react"
import { usageRefreshState } from "@/features/usage-refresh"
import { useAccountUsage } from "@/components/account-usage"
import { CodexResetCredits } from "@/components/codex-reset-credits"
import { costCsv, type CostReport } from "@/components/usage-pages"
import { SessionAgentIcon } from "@/components/sidebar/session-agent-icon"
import { useAuth } from "@/components/auth/auth-context"
import { apiClient } from "@/lib/api"

type BalanceRow = {
  connectorId: string
  runtimeId: string
  status: string
  balances: { currency: string; total: string }[]
}

const money = (value: string | null | undefined) => {
  if (value == null || value === "") return null
  const numeric = Number(String(value).replace(/[^\d.-]/g, ""))
  return Number.isFinite(numeric) ? numeric : null
}

type UsageWindow = {
  kind: string
  modelScope: string | null
  remainingPercent: number
  resetsAt: string | null
  windowDurationMins: number
  source?: "event" | "probe" | null
  receivedAt?: string | null
}
type Snapshot = {
  runtime: string
  accountKey: string
  accountLabel: string
  planType: string | null
  fetchedAt: string | null
  stale: boolean
  windows: UsageWindow[]
}

const aiName = (runtime: string) => runtime === "codex" ? "Codex" : runtime === "claude_code" ? "Claude Code" : runtime
const aiRuntime = (runtime: string) => runtime === "claude_code" ? "claude" : runtime
const barColor = (value: number) => value < 10 ? "#d93b3b" : value < 30 ? "#d9930d" : "#1f9d55"
const clock = (value: string | null | undefined) => value
  ? new Date(value).toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false })
  : "—"
const windowName = (window: UsageWindow) => ({
  five_hour: "5 小时",
  weekly: "周",
  seven_day: "7 天",
  weekly_scoped: `周 · ${window.modelScope ?? "模型"}`,
}[window.kind] ?? `${window.windowDurationMins} 分钟`)

function Bars({ rows, empty }: { rows: { key: string; label?: string; cost: string | null; tokens: number }[]; empty: string }) {
  if (!rows.length) return <p className="text-xs text-muted-foreground">{empty}</p>
  const values = rows.map((row) => money(row.cost) ?? 0)
  const max = Math.max(...values, 1)
  return (
    <div className="space-y-2">
      {rows.map((row, index) => {
        const value = values[index] ?? 0
        return (
          <div key={row.key} className="grid grid-cols-[minmax(0,1fr)_2fr_auto] items-center gap-3 text-[13px]">
            <span className="truncate" title={row.label ?? row.key}>{row.label ?? row.key}</span>
            <span className="h-2 overflow-hidden rounded-full bg-muted">
              <i className="block h-full rounded-full bg-[#3b5bdb]" style={{ width: `${Math.max(2, (value / max) * 100)}%`, opacity: Math.max(0.35, 1 - index * 0.18) }} />
            </span>
            <span className="tabular-nums text-muted-foreground">{row.cost ?? `${row.tokens} tokens`}</span>
          </div>
        )
      })}
    </div>
  )
}

export function UsagePage() {
  const t = useTranslations("pages.usage")
  const { session } = useAuth()
  const token = session?.accessToken
  const { refresh, data, busy, failed, elapsed } = useAccountUsage()
  const refreshState = usageRefreshState(data, busy, failed, elapsed)
  const [tab, setTab] = React.useState<"quota" | "cost">("quota")
  const [range, setRange] = React.useState<"7d" | "month">("month")
  const [balances, setBalances] = React.useState<BalanceRow[] | null>(null)
  const [cost, setCost] = React.useState<CostReport | null>(null)
  const [costFailed, setCostFailed] = React.useState(false)

  const [balanceBusy, setBalanceBusy] = React.useState(false)
  const loadBalances = React.useCallback(async () => {
    if (!token) return
    setBalanceBusy(true)
    try {
      const data = await apiClient.get<{ balances: BalanceRow[] }>("/dsh-balances", { token })
      setBalances(Array.isArray(data.balances) ? data.balances : [])
    } catch {
      setBalances([])
    } finally {
      setBalanceBusy(false)
    }
  }, [token])

  React.useEffect(() => { void loadBalances() }, [loadBalances])

  const balance = React.useMemo(() => {
    const rows = balances ?? []
    const all = rows.flatMap((row) => row.balances ?? [])
    const cny = all.filter((item) => item.currency === "CNY" || item.currency === "¥")
    const picked = cny.length ? cny : all
    const amounts = picked.map((item) => money(item.total)).filter((value): value is number => value !== null)
    if (!rows.length || !amounts.length) return { state: "unknown" as const, amount: null }
    const total = amounts.reduce((sum, value) => sum + value, 0)
    return { state: total < 10 ? "insufficient" as const : "normal" as const, amount: total }
  }, [balances])

  const snapshots = (data?.snapshots ?? []) as Snapshot[]

  React.useEffect(() => {
    if (!token) return
    let alive = true
    setCostFailed(false)
    apiClient
      .get<CostReport>("/cost-stats", { token, query: { range } })
      .then((data) => { if (alive) setCost(data) })
      .catch(() => { if (alive) { setCost(null); setCostFailed(true) } })
    return () => { alive = false }
  }, [token, range])

  const download = () => {
    if (!cost) return
    const url = URL.createObjectURL(new Blob(["\ufeff" + costCsv(cost)], { type: "text/csv;charset=utf-8" }))
    const anchor = document.createElement("a")
    anchor.href = url
    anchor.download = "aa-estimated-costs.csv"
    anchor.click()
    setTimeout(() => URL.revokeObjectURL(url), 0)
  }

  const review = cost?.categories.find((row) => row.key === "review")

  return (
    <div className="mx-auto w-full max-w-[1080px] px-6 py-5 pb-20">
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="flex-1">
          <h1 className="text-[15px] font-semibold">{t("title")}</h1>
          <div className="text-xs text-muted-foreground">{tab === "quota" ? t("subtitleQuota") : t("subtitleCost")}</div>
        </div>
        <div className="inline-flex rounded-[9px] bg-muted p-[3px]">
          <button className={`rounded-[7px] px-3 py-1 text-[13px] ${tab === "quota" ? "bg-background font-semibold shadow-sm" : "text-muted-foreground"}`} onClick={() => setTab("quota")}>{t("tabQuota")}</button>
          <button className={`rounded-[7px] px-3 py-1 text-[13px] ${tab === "cost" ? "bg-background font-semibold shadow-sm" : "text-muted-foreground"}`} onClick={() => setTab("cost")}>{t("tabCost")}</button>
        </div>
      </div>

      {tab === "quota" ? (
        <div className="space-y-3">
          <section className="rounded-xl border bg-card p-4">
            <div className="mb-1 flex items-center gap-2">
              <h2 className="text-sm font-semibold">{t("remainingTitle")}</h2><button aria-label="刷新额度" disabled={refreshState.disabled} onClick={() => void refresh()} className="ml-auto flex items-center gap-1 rounded-lg border px-2 py-1 text-xs disabled:opacity-40"><RefreshCw className={`size-3 ${refreshState.pending ? "animate-spin" : ""}`} />{refreshState.label}</button>
            </div>
            {failed ? <p role="status" className="text-xs text-destructive">刷新失败，原有数据保留</p> : null}
            {snapshots.length === 0 ? <p className="mt-2 text-xs text-muted-foreground">{t("noData")}</p> : (
              <div className="divide-y">
                {snapshots.map((snapshot) => {
                  const updated = snapshot.fetchedAt ?? snapshot.windows.map((w) => w.receivedAt).filter(Boolean).sort().pop() ?? null
                  return (
                    <div key={`${snapshot.runtime}|${snapshot.accountKey}`} className="py-3 first:pt-2 last:pb-1">
                      <div className="mb-1 flex items-center gap-2">
                        <span className="flex size-6 items-center justify-center rounded-full border bg-background">
                          <SessionAgentIcon runtime={aiRuntime(snapshot.runtime)} runtimeType={snapshot.runtime} colored />
                        </span>
                        <span className="text-[13px] font-semibold">{aiName(snapshot.runtime)}</span>
                        <span className="min-w-0 truncate text-xs text-muted-foreground">
                          · {snapshot.accountLabel}{snapshot.planType ? ` · ${snapshot.planType}` : ""}
                        </span>
                      </div>
                      {snapshot.windows.map((window, index) => (
                        <div key={`${window.kind}-${index}`} className="mt-2">
                          <div className="grid grid-cols-[92px_minmax(0,1fr)_64px] items-center gap-2 text-[13px] sm:grid-cols-[150px_minmax(0,1fr)_96px] sm:gap-3">
                            <span className="truncate">{windowName(window)}</span>
                            <span className="h-[9px] overflow-hidden rounded-full bg-muted">
                              <i className="block h-full rounded-full" style={{ width: `${Math.max(0, Math.min(100, window.remainingPercent))}%`, background: barColor(window.remainingPercent) }} />
                            </span>
                            <span className="text-right tabular-nums">剩余 {Math.round(window.remainingPercent)}%</span>
                          </div>
                          <div className="pl-[100px] text-[11px] text-muted-foreground sm:pl-[162px]">
                            {t("resetTime", { time: clock(window.resetsAt) })}{snapshot.runtime === "claude_code" ? ` · ${window.source === "probe" ? "探针" : "缓存"}` : ""}
                          </div>
                        </div>
                      ))}
                      <div className="mt-1 text-[11px] text-muted-foreground">
                        {snapshot.stale ? t("stale") : ""}{t("updatedAt", { time: clock(updated) })}
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </section>

          <section className="rounded-xl border bg-card p-4">
            <div className="flex items-start gap-3">
              <span className="flex size-8 items-center justify-center rounded-full border bg-background">
                <SessionAgentIcon runtime="deepseek" runtimeType="deepseek" colored />
              </span>
              <div className="min-w-0 flex-1">
                <div className="font-semibold">DeepSeek Harness 余额</div>
                <div className="text-[11px] text-muted-foreground">
                  {balance.state === "normal" ? t("balanceHealthy") : balance.state === "insufficient" ? t("balanceLow") : t("balanceUnknown")}
                </div>
              </div>
              <span className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-2 py-0.5 text-xs ${balance.state === "normal" ? "bg-emerald-50 text-emerald-700" : balance.state === "insufficient" ? "bg-red-50 text-red-700" : "bg-muted text-muted-foreground"}`}>
                <span className={`size-1.5 rounded-full ${balance.state === "normal" ? "bg-emerald-600" : balance.state === "insufficient" ? "bg-red-600" : "bg-muted-foreground/50"}`} />
                {t(balance.state === "normal" ? "normal" : balance.state === "insufficient" ? "insufficient" : "unknown")}
              </span>
            </div>
            <div className="mt-2 text-[26px] font-semibold tabular-nums leading-none">
              {balance.amount === null ? "¥—" : `¥${balance.amount.toFixed(2)}`}
            </div>
            <div className="mt-2 text-[11px] text-muted-foreground">
              {t("dshAuto")} ·{" "}
              <button className="text-primary disabled:opacity-40" disabled={balanceBusy} onClick={() => void loadBalances()}>
                {balanceBusy ? t("reading") : t("reread")}
              </button>
            </div>
          </section>

          <CodexResetCredits onReset={() => void refresh()} />
        </div>
      ) : (
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <div className="inline-flex rounded-[9px] bg-muted p-[3px]">
              <button className={`rounded-[7px] px-3 py-1 text-[12px] ${range === "7d" ? "bg-background font-semibold shadow-sm" : "text-muted-foreground"}`} onClick={() => setRange("7d")}>{t("range7")}</button>
              <button className={`rounded-[7px] px-3 py-1 text-[12px] ${range === "month" ? "bg-background font-semibold shadow-sm" : "text-muted-foreground"}`} onClick={() => setRange("month")}>{t("range30")}</button>
            </div>
            <span className="flex-1" />
            <button className="rounded-lg border px-3 py-1.5 text-[12px] disabled:opacity-40" disabled={!cost} onClick={download}>{t("export")}</button>
          </div>

          {costFailed ? <p className="rounded-xl border bg-card p-4 text-xs text-destructive">{t("costFailed")}</p> : !cost ? <p className="rounded-xl border bg-card p-4 text-xs text-muted-foreground">{t("loading")}</p> : (
            <>
              <div className="grid gap-3 sm:grid-cols-3">
                <div className="rounded-xl border bg-card p-4"><div className="text-xs text-muted-foreground">{t("estimated")}</div><div className="mt-1 text-2xl font-semibold tabular-nums">{cost.totals.cost ?? "—"}</div></div>
                <div className="rounded-xl border bg-card p-4"><div className="text-xs text-muted-foreground">{t("review")}</div><div className="mt-1 text-2xl font-semibold tabular-nums">{review?.cost ?? "—"}</div></div>
                <div className="rounded-xl border bg-card p-4"><div className="text-xs text-muted-foreground">{t("tokens")}</div><div className="mt-1 text-2xl font-semibold tabular-nums">{cost.totals.tokens.toLocaleString()}</div></div>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <section className="rounded-xl border bg-card p-4"><h2 className="mb-2 text-sm font-semibold">{t("byAI")}</h2><Bars rows={cost.byAI} empty={t("noData")} /></section>
                <section className="rounded-xl border bg-card p-4"><h2 className="mb-2 text-sm font-semibold">{t("byProject")}</h2><Bars rows={cost.byProject} empty={t("noData")} /></section>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  )
}
