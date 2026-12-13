"use client"

import { AgentChoiceLogo } from "@/components/sidebar/session-agent-icon"

import * as React from "react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from "@/components/ui/dialog"
import { SessionHeaderPanel } from "@/components/session/session-header-panel"
import { reviewApi, type ReviewState } from "@/features/review-loop/api"

const INPUT = "h-[34px] rounded-lg border border-[#d6d6cf] bg-card px-2.5 text-sm shadow-none"
const SMALL_BUTTON = "h-7 px-2.5 text-xs"
const DIALOG_BUTTON = "h-8 px-[13px] text-[13px]"

export function ReviewLoopControls({ token, sessionId }: { token: string; sessionId: string }) {
  const [open, setOpen] = React.useState(false)
  const [data, setData] = React.useState<ReviewState | null>(null)
  const [command, setCommand] = React.useState("")
  const reviewerGroup = React.useId()
  const [reviewer, setReviewer] = React.useState("")
  const [rounds, setRounds] = React.useState(3)
  const [limit, setLimit] = React.useState(10)
  const [timeout, setTimeoutValue] = React.useState(120)
  const [decision, setDecision] = React.useState("")
  const [busy, setBusy] = React.useState(false)
  const [error, setError] = React.useState("")
  const [restore, setRestore] = React.useState<string | null>(null)
  const ops = React.useRef(new Map<string, string>())
  const generation = React.useRef(0)

  const refresh = React.useCallback(async () => {
    const g = generation.current
    const value = await reviewApi.get(token, sessionId)
    if (g === generation.current) setData(value)
  }, [token, sessionId])

  React.useEffect(() => {
    ++generation.current
    ops.current.clear()
    setData(null)
    setError("")
    setBusy(false)
    setRestore(null)
    let cancelled = false
    const poll = () => {
      if (!cancelled) void refresh().catch((e) => { if (!cancelled) setError(e.message) })
    }
    poll()
    const timer = setInterval(poll, 5000)
    return () => {
      cancelled = true
      ++generation.current
      clearInterval(timer)
    }
  }, [refresh])

  async function run(key: string, fn: (op: string) => Promise<unknown>) {
    if (busy) return
    const g = generation.current
    setBusy(true)
    setError("")
    const op = ops.current.get(key) ?? crypto.randomUUID()
    ops.current.set(key, op)
    try {
      const result = await fn(op)
      if (g !== generation.current) return
      if (!(result && typeof result === "object" && "status" in result && result.status === "partial")) ops.current.delete(key)
      if (result && typeof result === "object" && "message" in result && typeof result.message === "string") setError(result.message)
      await refresh()
    } catch (e) {
      if (g === generation.current) setError(e instanceof Error ? e.message : "审核操作失败，请核查后重试")
    } finally {
      if (g === generation.current) setBusy(false)
    }
  }

  const loop = data?.loop
  const reviewers = data?.reviewers ?? []
  const selected = reviewers.find((row) => row.runtimeId === reviewer)
  const control = (action: string) => void run(action, (op) => reviewApi.control(token, sessionId, {
    operationId: op,
    action,
    ...(action === "upgrade"
      ? { reviewer: { runtime: (selected ?? reviewers.find((r) => r.runtime !== "dsh"))?.runtime, runtimeId: (selected ?? reviewers.find((r) => r.runtime !== "dsh"))?.runtimeId, selections: {} } }
      : {}),
    ...(action === "decide" ? { decision } : {}),
  }))
  const stateLabel = loop?.outcome === "pass" ? "PASS（未合并）" : data?.states?.[loop?.state ?? ""] ?? "未开启"

  return (
    <section className="contents" aria-label="自动审核">
      <button
        type="button"
        title={`自动审核 · ${stateLabel}`}
        onClick={() => setOpen(true)}
        className="inline-flex h-8 shrink-0 items-center justify-center gap-1.5 whitespace-nowrap rounded-lg border border-border bg-card px-[13px] text-[13px] hover:bg-secondary max-[820px]:px-2.5"
      >
        <span aria-hidden="true">✓</span>审核
      </button>
      <SessionHeaderPanel open={open} onClose={() => setOpen(false)} title="发起审核">
        <p className="mb-1 text-xs text-muted-foreground">让另一个 AI 审这个会话的改动（diff），审完把意见发回这里。</p>
        <p className="mb-4 text-xs text-muted-foreground">自动审核 · {stateLabel}</p>
        <div className="space-y-3 text-xs">
          <p className="leading-relaxed text-muted-foreground">跨 AI 审核会实际执行测试并产生用量；PASS 永不自动合并。</p>
          <fieldset className="space-y-1">
            <legend className="mb-1 text-xs text-muted-foreground">审核方</legend>
            {reviewers.map((row) => (
              <label key={row.runtimeId} className="flex cursor-pointer items-center gap-2 rounded-lg border px-2.5 py-1.5">
                <input type="radio" name={reviewerGroup} checked={reviewer === row.runtimeId} onChange={() => setReviewer(row.runtimeId)} />
                <AgentChoiceLogo runtime={row.runtime} />
                {row.label}
              </label>
            ))}
          </fieldset>
          {!loop?.enabled && (
            <>
              <Input aria-label="受影响测试命令" placeholder="受影响测试命令（缓存及输出用临时目录）" className={INPUT} value={command} onChange={(e) => setCommand(e.target.value)} />
              <div className="grid grid-cols-2 gap-2">
                <label className="block">
                  <span className="mb-1 block text-xs text-muted-foreground">测试超时秒</span>
                  <Input type="number" min={1} max={600} className={INPUT} value={timeout} onChange={(e) => setTimeoutValue(Number(e.target.value))} />
                </label>
                <label className="block">
                  <span className="mb-1 block text-xs text-muted-foreground">审核轮数</span>
                  <Input type="number" min={1} max={10} className={INPUT} value={rounds} onChange={(e) => setRounds(Number(e.target.value))} />
                </label>
              </div>
              <label className="block">
                <span className="mb-1 block text-xs text-muted-foreground">连续自动往返上限</span>
                <Input type="number" min={1} max={10} className={INPUT} value={limit} onChange={(e) => setLimit(Number(e.target.value))} />
              </label>
              {(!loop || loop.outcome === "pass" || loop.pauseReason === "interruption_cancelled") && (
                <Button
                  className="h-8 bg-foreground px-[13px] text-[13px] text-background hover:bg-black"
                  disabled={busy || !command.trim() || !selected}
                  onClick={() => void run("enable", (op) => reviewApi.enable(token, sessionId, {
                    operationId: op,
                    authorization: "button",
                    tests: [{ command, timeoutSeconds: timeout }],
                    maxRounds: rounds,
                    maxExchanges: limit,
                    ...(selected ? { reviewer: { runtime: selected.runtime, runtimeId: selected.runtimeId, selections: {} } } : {}),
                  }))}
                >
                  开启自动审核
                </Button>
              )}
            </>
          )}
          {loop?.stage === "awaiting_tests" && loop.enabled && (
            <>
              <Input aria-label="本轮测试命令" className={INPUT} value={command} onChange={(e) => setCommand(e.target.value)} />
              <Button size="sm" className={SMALL_BUTTON} disabled={busy || !command.trim()} onClick={() => void run("confirm_tests", (op) => reviewApi.control(token, sessionId, { operationId: op, action: "confirm_tests", tests: [{ command, timeoutSeconds: timeout }] }))}>确认测试并开始</Button>
            </>
          )}
          {loop && (
            <>
              <p className="text-muted-foreground">连续完整轮数 {loop.segmentRounds ?? 0} · 连续自动往返 {loop.exchanges} · 本周期轮次序号 {loop.round}</p>
              {loop.error && <p className="text-[#b42b2b]">{loop.error}</p>}
              {loop.interruption ? (
                <>
                  <p>{loop.question}</p>
                  <div className="flex flex-wrap gap-2">
                    <Button size="sm" className={SMALL_BUTTON} disabled={busy || !selected} onClick={() => void run("replace", (op) => reviewApi.control(token, sessionId, { operationId: op, action: "replace", reviewer: { runtime: selected!.runtime, runtimeId: selected!.runtimeId, selections: {} } }))}>从当前轮换人继续</Button>
                    <Button size="sm" variant="outline" className={SMALL_BUTTON} disabled={busy} onClick={() => control("stop")}>暂停本轮</Button>
                  </div>
                </>
              ) : loop.enabled ? (
                <Button size="sm" variant="outline" className={SMALL_BUTTON} disabled={busy} onClick={() => control("stop")}>停止自动审核</Button>
              ) : loop.pauseReason !== "interruption_cancelled" && loop.outcome !== "pass" && (
                <>
                  <p>{loop.question}</p>
                  <Input aria-label="争议裁决" value={decision} onChange={(e) => setDecision(e.target.value)} placeholder="对合并后的一个争议问题作出裁决" className={INPUT} />
                  <div className="flex flex-wrap gap-2">
                    <Button size="sm" className={SMALL_BUTTON} disabled={busy || !decision.trim()} onClick={() => control("decide")}>提交裁决并继续</Button>
                    {loop.reviewer?.runtime === "dsh" && <Button size="sm" variant="outline" className={SMALL_BUTTON} disabled={busy || !(selected ?? reviewers.find((r) => r.runtime !== "dsh")) || selected?.runtime === "dsh"} onClick={() => control("upgrade")}>换更强一家继续</Button>}
                    <Button size="sm" variant="outline" className={SMALL_BUTTON} disabled={busy} onClick={() => control("resume")}>明确继续本次审核</Button>
                  </div>
                </>
              )}
            </>
          )}
          {loop?.history?.map((round) => (
            <article className="rounded-xl border border-border bg-card p-3" key={round.round}>
              <p className="font-medium">第 {round.round} 轮 · {round.report?.verdict} · {round.summary}</p>
              {round.report?.issues?.map((issue) => (
                <p key={issue.id} className="mt-1 text-muted-foreground">{issue.file}:{issue.line} · {issue.summary}<br />{issue.evidence}<br />{issue.reproduce}</p>
              ))}
              <p className="mt-1 text-muted-foreground">共识：{JSON.stringify(round.consensus)}</p>
              <p className="mt-1 text-muted-foreground">争议（不阻塞）：{JSON.stringify(round.disputes)}</p>
              <Button size="sm" variant="outline" className={`${SMALL_BUTTON} mt-2`} disabled={busy} onClick={() => setRestore(round.checkpointId)}>回退本轮文件</Button>
            </article>
          ))}
        </div>
        {error && <p role="status" className="mt-3 text-xs text-[#b42b2b]">{error}</p>}
        <div className="mt-[18px] flex justify-end gap-2">
          <Button variant="outline" className={DIALOG_BUTTON} onClick={() => setOpen(false)}>取消</Button>
        </div>
      </SessionHeaderPanel>
      <Dialog open={!!restore} onOpenChange={(value) => { if (!value) setRestore(null) }}>
        <DialogContent showCloseButton={false} className="gap-4 rounded-[14px] p-5 sm:max-w-[420px]">
          <DialogHeader>
            <DialogTitle className="text-[15px] font-semibold">回退审核轮次文件</DialogTitle>
            <DialogDescription className="text-xs leading-relaxed text-muted-foreground">恢复文件、删除之后新增的非忽略文件；全部对话保留，并给 AI 发送系统提示。</DialogDescription>
          </DialogHeader>
          <DialogFooter className="mt-[18px] gap-2">
            <Button variant="outline" className={DIALOG_BUTTON} onClick={() => setRestore(null)}>取消</Button>
            <Button className="h-8 bg-foreground px-[13px] text-[13px] text-background hover:bg-black" disabled={busy} onClick={() => {
              const point = restore
              if (point) {
                setRestore(null)
                void run("restore:" + point, (op) => reviewApi.restore(token, sessionId, point, op))
              }
            }}>确认回退</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </section>
  )
}
