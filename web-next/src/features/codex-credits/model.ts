// Codex 重置卡：前端只做展示分组和结果文案，判定与幂等都在服务端（docs/api/ui-backend.md）。

export type ResetCredit = { id?: string | null; expiresAt?: string | null; label?: string | null; status: string }

export type ResetCreditAccount = {
  accountKey: string
  connectorId: string
  runtimeId: string
  status: "available" | "unavailable"
  available?: number
  credits: ResetCredit[]
  fetchedAt?: string | null
}

export type ResetCreditsResponse = { accounts: ResetCreditAccount[]; autoConsumeResetCredit: boolean }

export type ConsumeOutcome = "reset" | "nothing_to_reset" | "already_used" | "no_credit" | "unavailable" | "result_unknown"

export type CreditGroup = { accountKey: string; date: string; count: number; creditIds: string[] }

const day = (iso: string) => iso.slice(0, 10)

/** 可用 = 状态 available、有 id、未过期。同账号同到期日合成一组，按日期升序。 */
export function groupUsableCredits(accounts: ResetCreditAccount[], now: number = Date.now()): CreditGroup[] {
  const groups = new Map<string, CreditGroup>()
  for (const account of accounts) {
    if (account.status !== "available") continue
    for (const credit of account.credits) {
      if (credit.status !== "available" || !credit.id || !credit.expiresAt) continue
      const expires = Date.parse(credit.expiresAt)
      if (Number.isNaN(expires) || expires <= now) continue
      const key = `${account.accountKey}|${day(credit.expiresAt)}`
      const group = groups.get(key) ?? { accountKey: account.accountKey, date: day(credit.expiresAt), count: 0, creditIds: [] }
      group.count += 1
      group.creditIds.push(credit.id)
      groups.set(key, group)
    }
  }
  return [...groups.values()].sort((a, b) => a.date.localeCompare(b.date))
}

/** 页面整体状态：读不到 / 没卡 / 有卡。 */
export function creditsState(data: ResetCreditsResponse | null): "unavailable" | "empty" | "ready" {
  if (!data || data.accounts.length === 0 || data.accounts.every((account) => account.status === "unavailable")) return "unavailable"
  return groupUsableCredits(data.accounts).length ? "ready" : "empty"
}

/** 核销结果 → 提示文字与是否算成功。文案按施工单 3.10。 */
export function consumeMessage(outcome: ConsumeOutcome): { ok: boolean; text: string } {
  switch (outcome) {
    case "reset": return { ok: true, text: "已使用重置卡，额度已重置" }
    case "already_used": return { ok: false, text: "这张卡已经用过了" }
    case "nothing_to_reset": return { ok: false, text: "额度没有用完，不需要重置，卡没有被使用" }
    case "no_credit": return { ok: false, text: "这张卡已失效或不存在" }
    case "unavailable": return { ok: false, text: "暂时读不到 Codex 账号，请稍后再试" }
    default: return { ok: false, text: "结果未知，请稍后刷新查看，不要重复点击" }
  }
}

export function newIdempotencyKey(): string {
  const random = globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`
  return `rc-${random}`
}
