type UsageRefresh = {
  serverTime?: string
  refresh?: { status: string; nextAllowedAt?: string | null }
}
export function usageRefreshState(
  data: UsageRefresh | null,
  busy: boolean,
  failed: boolean,
  elapsed: number,
) {
  const status = data?.refresh?.status ?? "idle"
  const serverNow = data?.serverTime ? Date.parse(data.serverTime) + elapsed * 1000 : 0
  const deadline = data?.refresh?.nextAllowedAt ? Date.parse(data.refresh.nextAllowedAt) : 0
  const blocked = ["retry", "offline", "circuit"].includes(status) && deadline > serverNow
  const pending = busy || (status === "running" && (!deadline || deadline > serverNow))
  const retry =
    failed || ["retry", "offline"].includes(status) || (status === "running" && !pending)
  const label = pending
    ? "请求中…"
    : status === "circuit" && blocked
      ? "今日探针已熔断，明日恢复"
      : retry
        ? "稍后重试"
        : "刷新"
  return { blocked, pending, retry, label, disabled: pending || blocked }
}
