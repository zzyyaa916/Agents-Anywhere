"use client"

import { downloadBlob } from "@/lib/download"
import * as React from "react"
import { useTranslations } from "next-intl"

import { usageRefreshState } from "@/features/usage-refresh"
import { useAccountUsage } from "@/components/account-usage"
import { CodexResetCredits } from "@/components/codex-reset-credits"
import { costCsv, type CostReport } from "@/components/usage-pages"
import { SessionAgentIcon } from "@/components/sidebar/session-agent-icon"
import { useAuth } from "@/components/auth/auth-context"
import {
  aiDisplayName,
  aiRuntimeForIcon,
  costCurrencySymbol,
  dshBalanceSummary,
  formatCost,
  formatTokens,
  parseAmount,
  quotaBarGradient,
  usageSource,
} from "@/features/usage/model"
import { apiClient } from "@/lib/api"

const money = parseAmount

type UsageWindow = {
  kind: string
  modelScope: string | null
  remainingPercent: number
  resetsAt: string | null
  windowDurationMins: number
  source?: "event" | "probe" | "cache" | null
  receivedAt?: string | null
}
type Snapshot = {
  runtime: string
  accountKey: string
  accountLabel: string
  planType: string | null
  fetchedAt: string | null
  stale: boolean
  errorCode?: string | null
  windows: UsageWindow[]
}

const clock = (value: string | null | undefined) => value && Number.isFinite(Date.parse(value))
  ? new Date(value).toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false })
  : "—"
const windowName = (window: UsageWindow) => ({
  five_hour: "5 小时",
  weekly: "7天",
  seven_day: "7天",
  weekly_scoped: `7天 · ${window.modelScope ?? "模型"}`,
}[window.kind] ?? `${window.windowDurationMins} 分钟`)

const COST_SHADES = [
  "linear-gradient(90deg, #6d8ef0, #3b5bdb)",
  "linear-gradient(90deg, #a9c0f7, #6d8ef0)",
  "linear-gradient(90deg, #cbd8fa, #9fb6f4)",
  "linear-gradient(90deg, #dcdcd6, #c4c4bc)",
] as const

type BarRow = {
  key: string
  label: string
  value: number
  display: string
  /** Real runtime id when the row should show the brand mark. */
  runtime?: string
}

function Bars({ rows, empty, showLogo = false }: { rows: BarRow[]; empty: string; showLogo?: boolean }) {
  if (!rows.length) return <p className="text-xs text-muted-foreground">{empty}</p>
  const sorted = [...rows].sort((left, right) => right.value - left.value)
  const max = Math.max(...sorted.map((row) => row.value), 1)
  return (
    <div className="space-y-2">
      {sorted.map((row, index) => (
        <div key={row.key} data-slot="cost-bar" className="grid grid-cols-[minmax(0,1fr)_2fr_auto] items-center gap-3 text-[13px]">
          <span className="flex min-w-0 items-center gap-1.5" title={row.label}>
            {showLogo && row.runtime ? (
              <span className="flex size-5 shrink-0 items-center justify-center rounded-full border bg-background [&>svg]:size-3.5">
                <SessionAgentIcon runtime={aiRuntimeForIcon(row.runtime)} runtimeType={row.runtime} colored />
              </span>
            ) : null}
            <span className="truncate">{row.label}</span>
          </span>
          <span className="h-2 overflow-hidden rounded-full bg-muted">
            <i
              className="block h-full rounded-full"
              style={{ width: `${Math.max(2, (row.value / max) * 100)}%`, background: COST_SHADES[Math.min(index, COST_SHADES.length - 1)] }}
            />
          </span>
          <span className="tabular-nums text-muted-foreground">{row.display}</span>
        </div>
      ))}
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
  // 近 30 天 is a real rolling window, not the current calendar month.
  const [range, setRange] = React.useState<"7d" | "30d">("30d")
  const [balanceResult, setBalanceResult] = React.useState<{
    token: string
    rows: NonNullable<Parameters<typeof dshBalanceSummary>[0]> | null
    failed: boolean
  } | null>(null)
  const balanceRequest = React.useRef(0)
  const currentBalance = balanceResult?.token === token ? balanceResult : null
  const balances = currentBalance?.rows ?? null
  const [cost, setCost] = React.useState<CostReport | null>(null)
  const [costFailed, setCostFailed] = React.useState(false)

  const refreshStatus = data?.refresh?.status ?? "idle"
  const { blocked: refreshBlocked, pending: refreshPending } = refreshState
  const refreshLabel = refreshPending ? t("refreshing") : refreshBlocked && refreshStatus === "circuit"
    ? t("circuitBlocked") : refreshState.retry ? t("retryLater") : t("refresh")

  const [creditRefresh, setCreditRefresh] = React.useState(0)
  const [balanceBusy, setBalanceBusy] = React.useState(false)
  const loadBalances = React.useCallback(async (force = false) => {
    if (!token) return
    const request = ++balanceRequest.current
    setBalanceBusy(true)
    try {
      const data = await apiClient.get<{ balances: Parameters<typeof dshBalanceSummary>[0] }>("/dsh-balances", { token, query: { force }, signal: AbortSignal.timeout(18000) })
      if (!Array.isArray(data.balances)) throw new Error("Invalid balance response")
      if (balanceRequest.current === request) setBalanceResult({ token, rows: data.balances, failed: false })
    } catch {
      if (balanceRequest.current === request) setBalanceResult({ token, rows: null, failed: true })
    } finally {
      if (balanceRequest.current === request) setBalanceBusy(false)
    }
  }, [token])

  React.useEffect(() => {
    void loadBalances()
    return () => { balanceRequest.current += 1 }
  }, [loadBalances])

  const balance = React.useMemo(() => dshBalanceSummary(balances), [balances])

  const balanceTimes = balances?.filter(row => row.balances.some(value => value.currency === "CNY"))
    .map(row => Date.parse(row.checkedAt ?? "")) ?? []
  const balanceCheckedAt = balanceTimes.length && balanceTimes.every(Number.isFinite)
    ? new Date(Math.min(...balanceTimes)).toISOString() : null

  const snapshots = (data?.snapshots ?? []) as Snapshot[]
  const claudeAccounts = snapshots.filter(s => s.runtime === "claude_code" || s.runtime === "claude")
  // The refresh result describes the probe, not a specific account.
  const probeNotice = (
    <div className="text-xs text-destructive" data-slot="claude-probe">
      {data?.refresh?.errorCode === "auth_expired" ? <p role="status">{t("authExpired")}</p> : null}
      {data?.refresh?.errorCode === "parse_error" ? <p role="status">{t("parseError")}</p> : null}
      {refreshStatus === "offline" ? <p role="status">{t("probeOffline")}</p> : null}
      {refreshStatus === "disabled" ? <p role="status">{t("probeDisabled")}</p> : null}
      {data?.refresh?.parseWarnings?.length ? <p role="status">{t("parseWarnings", { detail: data.refresh.parseWarnings.map(w => `${w.field}: ${w.reason}`).join("；") })}</p> : null}
    </div>
  )

  React.useEffect(() => {
    if (!token) return
    let alive = true
    setCost(null)
    setCostFailed(false)
    apiClient
      .get<CostReport>("/cost-stats", { token, query: { range } })
      .then((data) => { if (alive) setCost(data) })
      .catch(() => { if (alive) { setCost(null); setCostFailed(true) } })
    return () => { alive = false }
  }, [token, range])

  const download = () => {
    if (!cost) return
    downloadBlob(new Blob(["\ufeff" + costCsv(cost)], { type: "text/csv;charset=utf-8" }), "aa-estimated-costs.csv")
  }

  const review = cost?.categories.find((row) => row.key === "review")
  const currency = cost?.currency ?? "CNY"
  const estimatedLabel = currency === "CNY" ? t("estimated") : currency === "USD" ? t("estimatedUsd") : t("estimatedOther", { currency })

  const missingUsage = ["codex", "claude", "dsh"].filter(runtime =>
    !cost?.byAI.some(row => aiDisplayName(row.key) === aiDisplayName(runtime)))
  const costRows: BarRow[] = (cost?.byAI ?? []).map((row) => ({
    key: row.key,
    label: aiDisplayName(row.key),
    value: money(row.cost) ?? 0,
    display: row.cost === null ? "价格未配置" : formatCost(row.cost, currency),
    runtime: aiRuntimeForIcon(row.key),
  }))
  const projectRows: BarRow[] = (cost?.byProject ?? []).map((row) => ({
    key: row.key,
    label: row.label ?? row.key,
    value: money(row.cost) ?? 0,
    display: formatTokens(row.tokens) + " tokens · " + (row.cost === null ? "价格未配置" : formatCost(row.cost, currency)),
  }))
  const tokenRows: BarRow[] = (cost?.byAI ?? []).map((row) => ({
    key: row.key,
    label: aiDisplayName(row.key),
    value: row.tokens,
    display: formatTokens(row.tokens),
    runtime: aiRuntimeForIcon(row.key),
  }))

  return (
    <div data-slot="usage-page" className="mx-auto w-full max-w-[1080px] px-6 py-5 pb-20">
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
            <div className="mb-1 flex items-center justify-between gap-3">
              <h2 className="text-sm font-semibold">{t("remainingTitle")}</h2>
              <button
                type="button"
                data-slot="usage-refresh"
                aria-label="刷新额度"
                className="rounded-lg border px-2.5 py-1 text-xs disabled:opacity-40"
                disabled={refreshState.disabled}
                onClick={() => { void refresh(); void loadBalances(true); setCreditRefresh(value => value + 1) }}
              >
                {refreshLabel}
              </button>
            </div>
            {failed ? <p role="status" className="mb-2 text-xs text-[#b42b2b]">{t("refreshFailed")}</p> : null}
            {refreshBlocked ? <p role="status" className="mb-2 text-xs text-muted-foreground">{t("blockedUntil", { time: clock(data?.refresh?.nextAllowedAt) })}</p> : null}
            {claudeAccounts.length !== 1 && probeNotice}
            {claudeAccounts.length > 0 && (
              <a className="mb-3 block text-xs text-primary hover:underline" href="https://claude.ai/settings/usage" target="_blank" rel="noopener noreferrer">
                {t("claudeReset")}
              </a>
            )}
            {snapshots.length === 0 ? <p className="mt-2 text-xs text-muted-foreground">{t("noData")}</p> : (
              <div className="divide-y">
                {snapshots.map((snapshot) => {
                  return (
                    <div key={`${snapshot.runtime}|${snapshot.accountKey}`} className="py-3 first:pt-2 last:pb-1">
                      <div className="mb-1 flex items-center gap-2">
                        <span className="flex size-6 items-center justify-center rounded-full border bg-background">
                          <SessionAgentIcon runtime={aiRuntimeForIcon(snapshot.runtime)} runtimeType={snapshot.runtime} colored />
                        </span>
                        <span className="text-[13px] font-semibold">{aiDisplayName(snapshot.runtime)}</span>
                        <span className="min-w-0 truncate text-xs text-muted-foreground">
                          · {snapshot.accountLabel}{snapshot.planType ? ` · ${snapshot.planType}` : ""}
                        </span>
                      </div>
                      {claudeAccounts.length === 1 && snapshot === claudeAccounts[0] && probeNotice}
                      {snapshot.errorCode ? <p role="status">{t("runtimeUsageUnavailable", { runtime: aiDisplayName(snapshot.runtime), code: snapshot.errorCode })}</p> : null}
                      {snapshot.windows.map((window, index) => {
                        const source = usageSource(window)
                        const sampleTime = window.receivedAt ?? (snapshot.runtime !== "claude_code" ? snapshot.fetchedAt : null)
                        const updated = sampleTime && Number.isFinite(Date.parse(sampleTime)) ? sampleTime : null
                        const updateKey = source === "probe" ? "updatedProbe" : source === "cache" ? "updatedCache" : "updatedAt"
                        return (
                        <div key={`${window.kind}-${index}`} className="mt-2" data-slot="usage-window" data-window-kind={window.kind}>
                          <div className="grid grid-cols-[92px_minmax(0,1fr)_64px] items-center gap-2 text-[13px] sm:grid-cols-[150px_minmax(0,1fr)_96px] sm:gap-3">
                            <span className="truncate">{windowName(window)}</span>
                            <span className="h-[9px] overflow-hidden rounded-full bg-muted">
                              <i className="block h-full rounded-full" style={{ width: `${Math.max(0, Math.min(100, window.remainingPercent))}%`, background: quotaBarGradient(window.remainingPercent) }} />
                            </span>
                            <span className="text-right tabular-nums">{t("remainingPercent", { value: Math.round(window.remainingPercent) })}</span>
                          </div>
                          <div className="pl-[100px] text-[11px] text-muted-foreground sm:pl-[162px]">
                            <div data-slot="usage-window-reset">{t("resetTime", { time: clock(window.resetsAt) })}</div>
                            <div data-slot="usage-window-updated">
                              {snapshot.stale ? t("stale") : ""}
                              {updated ? t(updateKey, { time: clock(updated) }) : t("updatedUnknown")}
                              {!updated && source ? ` · ${t(source === "probe" ? "sourceProbe" : "sourceCache")}` : ""}
                            </div>
                          </div>
                        </div>
                        )
                      })}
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
              </div>
              <span className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-2 py-0.5 text-xs ${balance.state === "normal" ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-100" : balance.state === "insufficient" ? "bg-red-50 text-red-700 dark:bg-red-950 dark:text-red-100" : "bg-muted text-muted-foreground"}`}>
                <span className={`size-1.5 rounded-full ${balance.state === "normal" ? "bg-emerald-600" : balance.state === "insufficient" ? "bg-red-600" : "bg-muted-foreground/50"}`} />
                {t(balance.state === "normal" ? "normal" : balance.state === "insufficient" ? "insufficient" : "unknown")}
              </span>
            </div>
            <div className="mt-2 text-[26px] font-semibold tabular-nums leading-none" data-slot="dsh-balance">
              {balance.amount === null ? "" : `${costCurrencySymbol("CNY")}${balance.amount.toFixed(2)}`}
            </div>
            <p role="status" className="mt-2 text-[11px] text-muted-foreground">
              {currentBalance?.failed ? t("balanceRequestFailed")
                : balances?.length === 0 ? t("balanceNoSources")
                : balanceCheckedAt ? t("balanceCheckedAt", { time: clock(balanceCheckedAt) })
                : null}
            </p>
            <div className="mt-2 text-[11px] text-muted-foreground">
              <button type="button" aria-busy={balanceBusy} className="text-primary disabled:opacity-40" disabled={balanceBusy || !token} onClick={() => void loadBalances(true)}>
                {t("reread")}
              </button>
            </div>
          </section>

          <CodexResetCredits refreshVersion={creditRefresh} onReset={() => void refresh()} />
        </div>
      ) : (
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <div className="inline-flex rounded-[9px] bg-muted p-[3px]">
              <button className={`rounded-[7px] px-3 py-1 text-[12px] ${range === "7d" ? "bg-background font-semibold shadow-sm" : "text-muted-foreground"}`} onClick={() => setRange("7d")}>{t("range7")}</button>
              <button className={`rounded-[7px] px-3 py-1 text-[12px] ${range === "30d" ? "bg-background font-semibold shadow-sm" : "text-muted-foreground"}`} onClick={() => setRange("30d")}>{t("range30")}</button>
            </div>
            <span className="flex-1" />
            <button className="rounded-lg border px-3 py-1.5 text-[12px] disabled:opacity-40" disabled={!cost} onClick={download}>{t("export")}</button>
          </div>

          {costFailed ? <p className="rounded-xl border bg-card p-4 text-xs text-destructive">{t("costFailed")}</p> : !cost ? <p className="rounded-xl border bg-card p-4 text-xs text-muted-foreground">{t("loading")}</p> : (
            <>
              <div data-slot="cost-totals" className="grid gap-3 sm:grid-cols-3">
                <div className="rounded-xl border bg-card p-4"><div className="text-xs text-muted-foreground">{estimatedLabel}</div><div className="mt-1 text-2xl font-semibold tabular-nums">{cost.totals.cost === null ? "不可估算" : formatCost(cost.totals.cost, currency)}</div></div>
                <div className="rounded-xl border bg-card p-4"><div className="text-xs text-muted-foreground">{t("review")}</div><div className="mt-1 text-2xl font-semibold tabular-nums">{formatCost(review?.cost, currency)}</div></div>
                <div className="rounded-xl border bg-card p-4"><div className="text-xs text-muted-foreground">{t("tokens")}</div><div className="mt-1 text-2xl font-semibold tabular-nums">{formatTokens(cost.totals.tokens)}</div></div>
              </div>
              {cost.priceCurrency && cost.priceCurrency !== currency && cost.exchangeRate ? (
                <p className="text-[11px] text-muted-foreground" data-slot="cost-exchange-rate">
                  {t("exchangeRate", { rate: cost.exchangeRate, source: cost.exchangeRateSource ?? t("exchangeRateConfigured") })}
                </p>
              ) : null}
              {currency === "USD" ? (
                <p className="text-[11px] text-muted-foreground" data-slot="cost-currency-note">{t("usdNoRate")}</p>
              ) : null}
              <div className="grid gap-3 sm:grid-cols-2">
                <section className="rounded-xl border bg-card p-4"><h2 className="mb-2 text-sm font-semibold">{t("byAI")}</h2><Bars rows={costRows} empty={t("noData")} showLogo /></section>
                <section className="rounded-xl border bg-card p-4"><h2 className="mb-2 text-sm font-semibold">{t("byProject")}</h2><Bars rows={projectRows} empty={t("noData")} /></section>
              </div>
              <section className="rounded-xl border bg-card p-4" data-slot="token-by-ai">
                <h2 className="mb-2 text-sm font-semibold">{t("tokenByAI")}</h2>
                <Bars rows={tokenRows} empty={t("noData")} showLogo />
                {missingUsage.length > 0 && <p className="mt-2 text-xs text-muted-foreground">
                  {missingUsage.map(aiDisplayName).join("、")} 在此期间没有上报用量
                </p>}
              </section>
            </>
          )}
        </div>
      )}
    </div>
  )
}
