// Pure presentation helpers for the redesigned usage page. No API calls here;
// node:test covers the money, quota-gradient and DSH-balance rules directly.

export type BalanceRow = {
  connectorId: string
  runtimeId: string
  accountKey?: string | null
  status: string
  checkedAt?: string
  balances: { currency: string; total: string }[]
}

export type UsageSnapshotWindow = {
  kind: string
  source?: "event" | "probe" | "cache" | null
  receivedAt?: string | null
}

export type DshBalance = {
  state: "normal" | "insufficient" | "unknown"
  amount: number | null
}

/** Parse a wire amount without inventing a value. */
export function parseAmount(value: string | number | null | undefined): number | null {
  if (value === null || value === undefined || value === "") return null
  const numeric = typeof value === "number" ? value : Number(String(value).replace(/[^\d.-]/g, ""))
  return Number.isFinite(numeric) ? numeric : null
}

/**
 * DSH balance follows the design's CNY-only rule: only CNY rows count, and the
 * ¥10 threshold is only meaningful when a CNY amount exists. Other currencies
 * are never summed into a ¥ figure.
 */
export function dshBalanceSummary(rows: BalanceRow[] | null | undefined): DshBalance {
  // A single account can be visible on several devices. Never add its wallets twice.
  const seen = new Set<string>()
  const source = (rows ?? []).filter(row => {
    if (row.status === "unknown") return false
    if (!row.accountKey) return true
    if (seen.has(row.accountKey)) return false
    seen.add(row.accountKey)
    return true
  })
  const cny = source
    .flatMap((row) => row.balances ?? [])
    .filter((row) => row.currency === "CNY")
  const amounts = cny
    .map((row) => /^-?\d+(?:\.\d+)?(?:e[+-]?\d+)?$/i.test(row.total) ? Number(row.total) : null)
    .filter((value): value is number => value !== null && Number.isFinite(value))
  if (source.length === 0 || amounts.length === 0) return { state: "unknown", amount: null }
  const total = amounts.reduce((sum, value) => sum + value, 0)
  return { state: total < 10 ? "insufficient" : "normal", amount: total }
}

/** The frozen design's three remaining-level gradients. */
export function quotaBarGradient(remainingPercent: number): string {
  const value = Number.isFinite(remainingPercent) ? remainingPercent : 0
  if (value < 10) return "linear-gradient(90deg, #f08c8c, #d93b3b)"
  if (value < 30) return "linear-gradient(90deg, #f5c97a, #d9930d)"
  return "linear-gradient(90deg, #7fd3a2, #1f9d55)"
}

/** A window's own source; an absent source never borrows another window's. */
export function usageSource(window: UsageSnapshotWindow): "probe" | "cache" | null {
  if (window.source === "probe") return "probe"
  if (window.source === "event" || window.source === "cache") return "cache"
  return null
}

export function costCurrencySymbol(currency: string | null | undefined): string {
  if (currency === "CNY") return "¥"
  if (currency === "USD") return "$"
  return ""
}

export function formatCost(value: string | number | null | undefined, currency: string | null | undefined): string {
  const numeric = parseAmount(value)
  if (numeric === null) return "—"
  const amount = numeric.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })
  const symbol = costCurrencySymbol(currency)
  return symbol ? `${symbol}${amount}` : `${amount} ${currency ?? ""}`.trim()
}

export function formatTokens(value: number | null | undefined): string {
  return Number.isFinite(value ?? NaN) ? (value as number).toLocaleString("zh-CN") : "—"
}

/** Display names for the real runtime ids used by cost-stats.byAI. */
export function aiDisplayName(runtime: string): string {
  if (runtime === "codex") return "Codex"
  if (runtime === "claude" || runtime === "claude_code") return "Claude Code"
  if (runtime === "dsh" || runtime === "deepseek") return "DeepSeek Harness"
  return runtime
}

export function aiRuntimeForIcon(runtime: string): string {
  return runtime === "claude_code" ? "claude" : runtime
}
