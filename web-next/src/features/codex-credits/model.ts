// Codex 重置卡：前端只做展示分组和结果文案，判定与幂等都在服务端（docs/api/ui-backend.md）。

// 后端契约是 ISO 8601；Connector 原始读数是 epoch 毫秒。两种都接受，避免接口版本差异把卡全吞掉。
export type ResetCredit = { id?: string | null; expiresAt?: string | number | null; label?: string | null; status: string }

export type ResetCreditAccount = {
  accountKey: string
  connectorId: string
  runtimeId: string
  status: "available" | "unavailable"
  executionConfirmed?: boolean
  available?: number
  credits: ResetCredit[]
  fetchedAt?: string | number | null
}

export type ResetCreditsResponse = { autoConsumeMode?: string; accounts: ResetCreditAccount[]; autoConsumeResetCredit: boolean }

export type ConsumeOutcome = "reset" | "nothing_to_reset" | "already_used" | "no_credit" | "unavailable" | "result_unknown"

export type CreditGroup = { accountKey: string; date: string; count: number; creditIds: string[] }

/** ISO 字符串或 epoch 毫秒都转成毫秒；读不出返回 NaN。 */
export function expiresAtMs(value: string | number | null | undefined): number {
  if (typeof value === "number") return value
  if (typeof value === "string" && value.trim()) return Date.parse(value)
  return Number.NaN
}

const BEIJING_DAY = new Intl.DateTimeFormat("en-CA", {
  timeZone: "Asia/Shanghai",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
})

/** 到期日按北京时间（Asia/Shanghai）取日期，UTC 午夜不会显示成前一天。 */
const day = (ms: number) => {
  const parts = BEIJING_DAY.formatToParts(new Date(ms))
  const value = (type: string) => parts.find((part) => part.type === type)?.value ?? ""
  return `${value("year")}-${value("month")}-${value("day")}`
}

/** 可用 = 状态 available、有 id、未过期。同账号同到期日合成一组，按日期升序。 */
export function groupUsableCredits(accounts: ResetCreditAccount[], now: number = Date.now()): CreditGroup[] {
  const groups = new Map<string, CreditGroup>()
  for (const account of accounts) {
    if (account.status !== "available") continue
    for (const credit of account.credits) {
      if (credit.status !== "available" || !credit.id || !credit.expiresAt) continue
      const expires = expiresAtMs(credit.expiresAt)
      if (Number.isNaN(expires) || expires <= now) continue
      const date = day(expires)
      const key = `${account.accountKey}|${date}`
      const group = groups.get(key) ?? { accountKey: account.accountKey, date, count: 0, creditIds: [] }
      group.count += 1
      group.creditIds.push(credit.id)
      groups.set(key, group)
    }
  }
  return [...groups.values()].sort((a, b) => a.date.localeCompare(b.date))
}

/** 页面整体状态：读不到 / 没卡 / 有卡。 */
export function creditsState(data: ResetCreditsResponse | null): "unavailable" | "empty" | "ready" {
  if (!data || data.accounts.length === 0) return "unavailable"
  if (groupUsableCredits(data.accounts).length) return "ready"
  // A failed account read cannot establish that every account has zero cards.
  return data.accounts.every((account) => account.status === "available") ? "empty" : "unavailable"
}

const OUTCOME_KEYS: Record<ConsumeOutcome, string> = {
  reset: "reset",
  already_used: "alreadyUsed",
  nothing_to_reset: "nothingToReset",
  no_credit: "noCredit",
  unavailable: "unavailable",
  result_unknown: "resultUnknown",
}

/** 核销结果 → i18n 文案 key；只有 reset 算成功。 */
export function consumeOutcomeKey(outcome: ConsumeOutcome): { ok: boolean; key: string } {
  return { ok: outcome === "reset", key: OUTCOME_KEYS[outcome] ?? "resultUnknown" }
}

export function newIdempotencyKey(): string {
  const random = globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`
  return `rc-${random}`
}
