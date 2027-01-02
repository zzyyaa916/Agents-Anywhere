"use client"

import * as React from "react"
import { useTranslations } from "next-intl"
import { toast } from "sonner"

import { useAccountUsage } from "@/components/account-usage"
import { useAuth } from "@/components/auth/auth-context"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { CodexAutoResetSettings } from "@/components/codex-auto-reset-settings"
import { apiClient } from "@/lib/api"
import {
  consumeOutcomeKey,
  creditsState,
  groupUsableCredits,
  newIdempotencyKey,
  type ConsumeOutcome,
  type CreditGroup,
  type ResetCreditsResponse,
} from "@/features/codex-credits/model"

/** 用量页「额度卡」区：Codex 重置卡展示、核销；自动使用开关与阈值见 CodexAutoResetSettings。onReset 用来刷新上面的额度条。 */
type CreditProps = { onReset?: () => void; refreshVersion?: number }

export function CodexResetCredits(props: CreditProps) {
  const { session } = useAuth()
  if (!session?.accessToken) return null
  return <CreditPanel key={session.accessToken} {...props} token={session.accessToken} identity={session.userId} />
}

function CreditPanel({ token, identity, onReset, refreshVersion }: CreditProps & { token: string; identity?: string }) {
  const t = useTranslations("dashboard.accountUsage.resetCredits")
  const usage = useAccountUsage()
  const request = React.useRef(0)
  const [data, setData] = React.useState<ResetCreditsResponse | null>(null)
  const [loaded, setLoaded] = React.useState(false)
  const [confirm, setConfirm] = React.useState<CreditGroup | null>(null)
  const [busyDate, setBusyDate] = React.useState<string | null>(null)

  const load = React.useCallback(async () => {
    const current = ++request.current
    try {
      const response = await apiClient.get<ResetCreditsResponse>("/quota/codex/reset-credits", {
        token, signal: AbortSignal.timeout(75000),
      })
      if (request.current === current) setData(response && Array.isArray(response.accounts) ? response : null)
    } catch {
      if (request.current === current) setData(null)
    } finally {
      if (request.current === current) setLoaded(true)
    }
  }, [token])

  React.useEffect(() => {
    void load()
    return () => { request.current++ }
  }, [load, refreshVersion])

  const consume = async (group: CreditGroup) => {
    if (!token || busyDate) return
    setBusyDate(group.date)
    // 每次确认生成一个幂等 key；响应丢失时服务端返回 result_unknown，不自动换 key 重试。
    const idempotencyKey = newIdempotencyKey()
    try {
      const result = await apiClient.post<{ outcome: ConsumeOutcome }>(
        "/quota/codex/reset-credits/consume",
        { accountKey: group.accountKey, creditId: group.creditIds[0], idempotencyKey },
        { token },
      )
      const message = consumeOutcomeKey(result.outcome)
      if (message.ok) {
        toast.success(t(`outcomes.${message.key}`))
        onReset?.()
      } else {
        toast.error(t(`outcomes.${message.key}`))
      }
    } catch {
      toast.error(t("outcomes.resultUnknown"))
    } finally {
      setBusyDate(null)
      await load()
    }
  }

  const state = creditsState(data)
  const groups = data ? groupUsableCredits(data.accounts) : []
  const snapshots = usage.data?.snapshots.filter(s => s.runtime === "codex") ?? []
  const now = Date.parse(usage.data?.serverTime ?? "") + usage.elapsed * 1000
  const preview = snapshots.flatMap(s => {
    const window = s.windows.find(w => w.kind === "weekly" && !w.modelScope && w.windowDurationMins === 10080)
    if (!window) return []
    return [{ label: s.accountLabel, remaining: window.remainingPercent, stale: s.stale,
      untilReset: Date.parse(window.resetsAt ?? "") - now }]
  })
  const hint = !loaded ? "checking" : state === "empty"
    ? data?.accounts.some(a => (a.available ?? 0) > 0) ? "missingDetails" : "noCards"
    : state === "unavailable"
      ? snapshots.some(s => s.windows.length) ? "quotaOnly" : "unavailableHint"
      : null

  return (
    <section aria-label={t("title")} className="mt-4">
      <h3 className="mb-2 text-sm font-semibold">{t("title")}</h3>
      {hint && <p role="status" data-slot="reset-credit-state" className="mt-2 text-xs text-muted-foreground">{t(hint)}</p>}
      <div className="flex flex-col gap-2">
          {groups.map((group) => (
            <div key={`${group.accountKey}|${group.date}`} className="flex items-center rounded-xl border bg-card p-4">
              <div className="min-w-0 flex-1">
                <div className="text-sm font-semibold">{t("card", { count: group.count })}</div>
                <div className="text-xs text-muted-foreground">
                  Codex · {group.accountKey.slice(0, 8)} · {t(data?.accounts.find(a => a.accountKey === group.accountKey)?.executionConfirmed ? "verifiedTurn" : "waitingTurn")}
                </div>
                <div className="text-xs text-muted-foreground">{t("expires", { date: group.date })}</div>
              </div>
              <Button size="sm" variant="outline" disabled={busyDate !== null} onClick={() => setConfirm(group)}>
                {busyDate === group.date ? t("using") : t("use")}
              </Button>
            </div>
          ))}
      </div>
      <CodexAutoResetSettings token={token} identity={identity} preview={preview} />

      <AlertDialog open={confirm !== null} onOpenChange={(open) => { if (!open) setConfirm(null) }}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t("confirmTitle")}</AlertDialogTitle>
            <AlertDialogDescription>
              {t("confirmDescription")}{confirm ? ` Codex · ${confirm.accountKey.slice(0, 8)} · ${t("expiresInline", { date: confirm.date })}` : ""}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{t("cancel")}</AlertDialogCancel>
            <AlertDialogAction onClick={() => { const group = confirm; setConfirm(null); if (group) void consume(group) }}>
              {t("confirm")}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  )
}
