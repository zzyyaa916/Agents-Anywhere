"use client"

import * as React from "react"
import { useTranslations } from "next-intl"
import { toast } from "sonner"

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
import { Switch } from "@/components/ui/switch"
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

/** 用量页「额度卡」区：Codex 重置卡展示、核销、自动使用开关。onReset 用来刷新上面的额度条。 */
export function CodexResetCredits({ onReset }: { onReset?: () => void }) {
  const t = useTranslations("dashboard.accountUsage.resetCredits")
  const { session } = useAuth()
  const token = session?.accessToken
  const [data, setData] = React.useState<ResetCreditsResponse | null>(null)
  const [loaded, setLoaded] = React.useState(false)
  const [confirm, setConfirm] = React.useState<CreditGroup | null>(null)
  const [busyDate, setBusyDate] = React.useState<string | null>(null)
  const [autoSaving, setAutoSaving] = React.useState(false)

  const load = React.useCallback(async () => {
    if (!token) return
    try {
      const response = await apiClient.get<ResetCreditsResponse>("/quota/codex/reset-credits", { token })
      // 旧服务端没有这个接口或返回了别的结构时，按「读不到」处理
      setData(response && Array.isArray(response.accounts) ? response : null)
    } catch {
      setData(null)
    } finally {
      setLoaded(true)
    }
  }, [token])

  React.useEffect(() => { void load() }, [load])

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

  const toggleAuto = async (next: boolean) => {
    if (!token || autoSaving) return
    setAutoSaving(true)
    setData((current) => (current ? { ...current, autoConsumeResetCredit: next } : current))
    try {
      await apiClient.patch("/preferences/ai", { autoConsumeResetCredit: next }, { token })
      toast.success(t(next ? "autoOn" : "autoOff"))
    } catch {
      setData((current) => (current ? { ...current, autoConsumeResetCredit: !next } : current))
      toast.error(t("autoSaveFailed"))
    } finally {
      setAutoSaving(false)
    }
  }

  if (!loaded) return null
  const state = creditsState(data)
  const groups = data ? groupUsableCredits(data.accounts) : []

  return (
    <section aria-label={t("title")} className="mt-4">
      <h3 className="mb-2 text-sm font-semibold">{t("title")}</h3>
      {state === "unavailable" ? (
        <div className="rounded-xl border bg-card p-4">
          <div className="text-sm font-semibold">{t("unavailableTitle")}</div>
          <div className="text-xs text-muted-foreground">{t("unavailableHint")}</div>
        </div>
      ) : state === "empty" ? (
        <div className="rounded-xl border bg-card p-4 text-center text-sm text-muted-foreground">{t("noCards")}</div>
      ) : (
        <div className="flex flex-col gap-2">
          {groups.map((group) => (
            <div key={`${group.accountKey}|${group.date}`} className="flex items-center rounded-xl border bg-card p-4">
              <div className="min-w-0 flex-1">
                <div className="text-sm font-semibold">{t("card", { count: group.count })}</div>
                <div className="text-xs text-muted-foreground">{t("expires", { date: group.date })}</div>
              </div>
              <Button size="sm" variant="outline" disabled={busyDate !== null} onClick={() => setConfirm(group)}>
                {busyDate === group.date ? t("using") : t("use")}
              </Button>
            </div>
          ))}
        </div>
      )}
      {state !== "unavailable" ? (
        <label className="mt-3 flex items-center justify-between gap-3 text-[13px]">
          <span>
            {t("autoLabel")}
            <span className="block text-xs text-muted-foreground">{t("autoHint")}</span>
          </span>
          <Switch
            checked={Boolean(data?.autoConsumeResetCredit)}
            disabled={autoSaving}
            onCheckedChange={(next) => void toggleAuto(next)}
            aria-label={t("autoLabel")}
          />
        </label>
      ) : null}

      <AlertDialog open={confirm !== null} onOpenChange={(open) => { if (!open) setConfirm(null) }}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t("confirmTitle")}</AlertDialogTitle>
            <AlertDialogDescription>
              {t("confirmDescription")}{confirm ? ` ${t("expiresInline", { date: confirm.date })}` : ""}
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
