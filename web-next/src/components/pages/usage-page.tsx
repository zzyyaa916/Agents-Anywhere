"use client"

import * as React from "react"
import { useTranslations } from "next-intl"

import { AccountUsageDetails, useAccountUsage } from "@/components/account-usage"
import { CodexResetCredits } from "@/components/codex-reset-credits"
import { costCsv, type CostReport } from "@/components/usage-pages"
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
  const { busy, refresh } = useAccountUsage()
  const [tab, setTab] = React.useState<"quota" | "cost">("quota")
  const [range, setRange] = React.useState<"7d" | "month">("month")
  const [balances, setBalances] = React.useState<BalanceRow[] | null>(null)
  const [cost, setCost] = React.useState<CostReport | null>(null)
  const [costFailed, setCostFailed] = React.useState(false)

  React.useEffect(() => {
    if (!token) return
    let alive = true
    apiClient
      .get<{ balances: BalanceRow[] }>("/dsh-balances", { token })
      .then((data) => { if (alive) setBalances(Array.isArray(data.balances) ? data.balances : []) })
      .catch(() => { if (alive) setBalances([]) })
    return () => { alive = false }
  }, [token])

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
            <div className="mb-2 flex items-center justify-between">
              <h2 className="text-sm font-semibold">{t("remainingTitle")}</h2>
              <button className="text-xs text-primary disabled:opacity-40" disabled={busy} onClick={() => void refresh()}>{busy ? t("refreshing") : t("refresh")}</button>
            </div>
            <AccountUsageDetails />
          </section>

          <section className="rounded-xl border bg-card p-4">
            <h2 className="text-sm font-semibold">DeepSeek Harness</h2>
            {balances === null ? <p className="mt-1 text-xs text-muted-foreground">{t("loading")}</p> : balances.length === 0 ? <p className="mt-1 text-xs text-muted-foreground">{t("noBalanceAccount")}</p> : (
              <div className="mt-2 space-y-1 text-[13px]">
                {balances.map((row) => (
                  <div key={`${row.connectorId}|${row.runtimeId}`} className="flex items-center justify-between gap-3">
                    <span className="truncate text-muted-foreground">{row.runtimeId}</span>
                    <span className="tabular-nums">
                      {row.status === "unknown" || !row.balances.length
                        ? t("unknownBalance")
                        : row.balances.map((balance) => `${balance.total} ${balance.currency}`).join(" / ")}
                    </span>
                  </div>
                ))}
              </div>
            )}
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
