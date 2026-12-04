"use client"

import * as React from "react"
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
  consumeMessage,
  creditsState,
  groupUsableCredits,
  newIdempotencyKey,
  type ConsumeOutcome,
  type CreditGroup,
  type ResetCreditsResponse,
} from "@/features/codex-credits/model"

/** 用量页「额度卡」区：Codex 重置卡展示、核销、自动使用开关。onReset 用来刷新上面的额度条。 */
export function CodexResetCredits({ onReset }: { onReset?: () => void }) {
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
      const message = consumeMessage(result.outcome)
      if (message.ok) {
        toast.success(message.text)
        onReset?.()
      } else {
        toast.error(message.text)
      }
    } catch {
      toast.error(consumeMessage("result_unknown").text)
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
      toast.success(next ? "已开启：周额度用完且离重置 ≥3 天时自动使用" : "已关闭自动使用重置卡")
    } catch {
      setData((current) => (current ? { ...current, autoConsumeResetCredit: !next } : current))
      toast.error("保存失败，请重试")
    } finally {
      setAutoSaving(false)
    }
  }

  if (!loaded) return null
  const state = creditsState(data)
  const groups = data ? groupUsableCredits(data.accounts) : []

  return (
    <section aria-label="额度卡" className="mt-4">
      <h3 className="mb-2 text-sm font-semibold">额度卡</h3>
      {state === "unavailable" ? (
        <div className="rounded-xl border bg-card p-4">
          <div className="text-sm font-semibold">Codex 重置卡</div>
          <div className="text-xs text-muted-foreground">读不到（当前不是 ChatGPT 账号登录，或设备离线）</div>
        </div>
      ) : state === "empty" ? (
        <div className="rounded-xl border bg-card p-4 text-center text-sm text-muted-foreground">暂无重置卡</div>
      ) : (
        <div className="flex flex-col gap-2">
          {groups.map((group) => (
            <div key={`${group.accountKey}|${group.date}`} className="flex items-center rounded-xl border bg-card p-4">
              <div className="min-w-0 flex-1">
                <div className="text-sm font-semibold">Codex 重置卡 ×{group.count} · 有效</div>
                <div className="text-xs text-muted-foreground">有效期至 {group.date}</div>
              </div>
              <Button size="sm" variant="outline" disabled={busyDate !== null} onClick={() => setConfirm(group)}>
                {busyDate === group.date ? "使用中…" : "使用"}
              </Button>
            </div>
          ))}
        </div>
      )}
      {state !== "unavailable" ? (
        <label className="mt-3 flex items-center justify-between gap-3 text-[13px]">
          <span>
            额度用完时自动使用重置卡
            <span className="block text-xs text-muted-foreground">只看周额度：周额度用完，且离周额度重置还有 3 天及以上，才自动使用</span>
          </span>
          <Switch
            checked={Boolean(data?.autoConsumeResetCredit)}
            disabled={autoSaving}
            onCheckedChange={(next) => void toggleAuto(next)}
            aria-label="额度用完时自动使用重置卡"
          />
        </label>
      ) : null}

      <AlertDialog open={confirm !== null} onOpenChange={(open) => { if (!open) setConfirm(null) }}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>使用 Codex 重置卡？</AlertDialogTitle>
            <AlertDialogDescription>
              会清空 Codex 的 5 小时和周额度用量，用掉后不能退回。{confirm ? `这张卡有效期至 ${confirm.date}。` : ""}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>取消</AlertDialogCancel>
            <AlertDialogAction onClick={() => { const group = confirm; setConfirm(null); if (group) void consume(group) }}>
              确认使用
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  )
}
