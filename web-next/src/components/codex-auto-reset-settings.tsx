"use client"

import * as React from "react"
import { useTranslations } from "next-intl"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { Slider } from "@/components/ui/slider"
import { Switch } from "@/components/ui/switch"
import { apiClient } from "@/lib/api"
import { cn } from "@/lib/utils"
import {
  DEFAULT_CONFIG,
  HOURS,
  WEEKLY,
  createSaveQueue,
  parseAutoReset, autoConsumeRestriction,
  tickLeft,
  type AutoResetConfig,
  type AutoResetPatch, type WeeklyPreview, matchesWeeklyThresholds,
} from "@/features/codex-credits/auto-reset"

/**
 * 自动使用 Codex 重置卡：开关 + 两个阈值滑块 + 当前规则说明。
 * 只负责展示与保存配置（GET/PATCH /preferences/ai）；自动消费由 Server 判断执行。
 */
export function CodexAutoResetSettings({ token, identity, preview = [] }: { token: string; identity?: string; preview?: WeeklyPreview[] }) {
  // A new mounted lifecycle, including A→B→A and same-account token refresh.
  return <AutoResetLifecycle key={JSON.stringify([identity ?? null, token])} token={token} preview={preview} />
}

function AutoResetLifecycle({ token, preview }: { token: string; preview: WeeklyPreview[] }) {
  const t = useTranslations("dashboard.accountUsage.resetCredits.autoRules")
  const [loaded, setLoaded] = React.useState(false)
  const [loadFailed, setLoadFailed] = React.useState(false)
  // confirmed：Server 最后一次确认的配置；draft：界面当前显示（拖动中、保存中）的配置。
  const confirmedRef = React.useRef<AutoResetConfig>(DEFAULT_CONFIG)
  const setConfirmed = React.useCallback((config: AutoResetConfig) => {
    confirmedRef.current = config
  }, [])
  const [draft, setDraftState] = React.useState<AutoResetConfig>(DEFAULT_CONFIG)
  const draftRef = React.useRef<AutoResetConfig>(DEFAULT_CONFIG)
  const setDraft = React.useCallback((next: AutoResetConfig | ((current: AutoResetConfig) => AutoResetConfig)) => {
    const config = typeof next === "function" ? next(draftRef.current) : next
    draftRef.current = config
    setDraftState(config)
  }, [])
  const unsubmitted = React.useRef(new Set<"weekly" | "hours">())
  const [saving, setSaving] = React.useState(false)
  const [failed, setFailed] = React.useState<AutoResetPatch | null>(null)

  const [reload, setReload] = React.useState(0)
  const [restriction, setRestriction] = React.useState<string | null>(null)
  const queueRef = React.useRef<ReturnType<typeof createSaveQueue> | null>(null)
  const feedback = React.useRef(t)
  React.useEffect(() => { feedback.current = t }, [t])

  React.useLayoutEffect(() => {
    // Invalidate at commit, before another account can become visible.
    // This closure is the lifetime authority, not the token value. StrictMode
    // cleanup and a later lifecycle with the same token cannot revive it.
    let active = true
    setLoaded(false)
    setLoadFailed(false)
    setSaving(false)
    setFailed(null)
    unsubmitted.current.clear()
    setConfirmed(DEFAULT_CONFIG)
    setDraft(DEFAULT_CONFIG)
    const queue = createSaveQueue(
      (body) => apiClient.patch<unknown>("/preferences/ai", body, { token }),
      {
        onBusy: (busy) => { if (active) setSaving(busy) },
        onConfirmed: (raw, idle) => {
          if (!active) return
          const { config } = parseAutoReset(raw)
          setRestriction(autoConsumeRestriction(raw))
          setConfirmed(config)
          setFailed(null)
          if (idle && unsubmitted.current.size === 0) setDraft(config)
        },
        onFailed: (patch) => {
          if (!active) return
          setFailed(patch)
          setDraft((current) => ({
            ...confirmedRef.current,
            ...(unsubmitted.current.has("weekly") ? { weekly: current.weekly } : {}),
            ...(unsubmitted.current.has("hours") ? { hours: current.hours } : {}),
          }))
          toast.error(feedback.current("saveFailed"))
        },
      },
    )
    queueRef.current = queue
    void apiClient.get<unknown>("/preferences/ai", { token })
      .then((raw) => {
        if (!active) return
        const { config } = parseAutoReset(raw)
        setRestriction(autoConsumeRestriction(raw))
        setConfirmed(config)
        setDraft(config)
      })
      .catch(() => { if (active) setLoadFailed(true) })
      .finally(() => { if (active) setLoaded(true) })
    return () => {
      active = false
      queue.dispose()
      if (queueRef.current === queue) queueRef.current = null
    }
  }, [token, reload, setConfirmed, setDraft])

  const commit = (patch: AutoResetPatch) => {
    if (patch.weekly !== undefined) unsubmitted.current.delete("weekly")
    if (patch.hours !== undefined) unsubmitted.current.delete("hours")
    setFailed(null)
    setDraft((current) => ({ ...current, ...patch }))
    queueRef.current?.save(patch)
  }

  if (!loaded) return null
  if (loadFailed) {
    return (
      <div role="alert" className="mt-3 flex items-center justify-between gap-3 rounded-xl border bg-card p-4 text-xs text-muted-foreground">
        <span>{t("loadFailed")}</span>
        <Button size="sm" variant="outline" onClick={() => { setReload((version) => version + 1) }}>{t("retry")}</Button>
      </div>
    )
  }

  const enabled = draft.enabled
  const pendingSave = saving

  return (
    <div data-slot="auto-reset-settings" className="mt-3 rounded-xl border bg-card p-4 text-[13px]">
      <label className="flex items-start justify-between gap-3">
        <span className="min-w-0">
          <span className="block font-semibold">{t("title")}</span>
          <span className="mt-0.5 block text-xs text-muted-foreground">{t("hint")}</span>
        </span>
        <Switch
          data-slot="auto-reset-switch"
          checked={enabled}
          onCheckedChange={(next) => commit({ enabled: next })}
          aria-label={t("title")}
        />
      </label>

      {restriction ? (
        <div role="note" data-slot="auto-reset-restriction" className="mt-3 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs">
          {t("restricted")}
        </div>
      ) : null}

      <ThresholdSlider
        slot="auto-reset-weekly"
        label={t("weeklyLabel")}
        value={draft.weekly}
        range={WEEKLY}
        disabled={!enabled}
        format={(value) => `${value}%`}
        tickFormat={(value) => `${value}%`}
        description={t("weeklyDescription", { value: draft.weekly })}
        onChange={(value) => { if (draftRef.current.weekly !== value) unsubmitted.current.add("weekly"); setDraft((current) => ({ ...current, weekly: value })) }}
        onCommit={(value) => commit({ weekly: value })}
      />
      <ThresholdSlider
        slot="auto-reset-hours"
        label={t("hoursLabel")}
        value={draft.hours}
        range={HOURS}
        disabled={!enabled}
        format={(value) => t("hoursValue", { value })}
        tickFormat={(value) => `${value}h`}
        description={t("hoursDescription", { value: draft.hours })}
        onChange={(value) => { if (draftRef.current.hours !== value) unsubmitted.current.add("hours"); setDraft((current) => ({ ...current, hours: value })) }}
        onCommit={(value) => commit({ hours: value })}
      />

      <div
        data-slot="auto-reset-rules"
        data-enabled={enabled ? "true" : "false"}
        className={cn("mt-4 rounded-lg bg-muted/60 px-3 py-2.5", !enabled && "opacity-60")}
      >
        <div className="text-xs font-semibold">{t("rulesTitle")}</div>
        {preview.map(sample => {
          const match = matchesWeeklyThresholds(sample, draft)
          return <p key={sample.label} data-slot="auto-reset-preview" className="mt-1.5 text-xs">
            Codex · {sample.label} · {match === null ? t("staleQuota") : <>
              {t("preview", { remaining: sample.remaining, hours: Math.floor(sample.untilReset / 3600000) })}
              {" · "}<span className={match && enabled ? "text-emerald-600" : "text-muted-foreground"}>
                {t(match ? "thresholdsMet" : "thresholdsNotMet")}
              </span>
            </>}
          </p>
        })}
        <ul className="mt-1.5 space-y-0.5 text-xs text-muted-foreground">
          <li>· {t("ruleCard")}</li>
          <li>· {t("ruleRunning")}</li>
          <li>· {t("ruleWeekly", { value: draft.weekly })}</li>
          <li>· {t("ruleHours", { value: draft.hours })}</li>
        </ul>
        <div className="mt-1.5 text-xs" data-slot="auto-reset-rules-footer">
          {restriction ? t("rulesFooterRestricted") : enabled ? t("rulesFooterOn") : t("rulesFooterOff")}
        </div>
      </div>

      <div className="mt-2 min-h-4 text-[11px] text-muted-foreground" role="status" aria-live="polite" data-slot="auto-reset-status">
        {failed ? (
          <span className="text-destructive">
            {t("saveFailed")}{" "}
            <button type="button" className="underline" onClick={() => commit(failed)}>{t("retry")}</button>
          </span>
        ) : pendingSave ? t("saving") : null}
      </div>
    </div>
  )
}

function ThresholdSlider({
  slot,
  label,
  value,
  range,
  disabled,
  format,
  tickFormat,
  description,
  onChange,
  onCommit,
}: {
  slot: string
  label: string
  value: number
  range: { min: number; max: number; step: number; ticks: readonly number[] }
  disabled: boolean
  format: (value: number) => string
  tickFormat: (value: number) => string
  description: string
  onChange: (value: number) => void
  onCommit: (value: number) => void
}) {
  const id = React.useId()
  return (
    <div data-slot={slot} data-disabled={disabled ? "true" : "false"} className={cn("mt-4", disabled && "opacity-50")}>
      <div className="flex items-baseline justify-between gap-3">
        <span id={`${id}-label`} className="font-medium">{label}</span>
        <span className="tabular-nums font-semibold" data-slot={`${slot}-value`}>{format(value)}</span>
      </div>
      <Slider
        className="mt-2.5"
        min={range.min}
        max={range.max}
        step={range.step}
        value={[value]}
        disabled={disabled}
        aria-labelledby={`${id}-label`}
        onValueChange={([next]) => { if (next !== undefined) onChange(next) }}
        onValueCommit={([next]) => { if (next !== undefined) onCommit(next) }}
      />
      <div className="relative mt-1.5 h-4 text-[11px] text-muted-foreground" aria-hidden="true">
        {range.ticks.map((tick, index) => (
          <span
            key={tick}
            className={cn(
              "absolute tabular-nums",
              // 两端刻度贴齐轨道起止，避免标签凸出卡片；中间刻度以滑块位置居中。
              index > 0 && index < range.ticks.length - 1 && "-translate-x-1/2",
              // 窄屏只显示首、中、尾三个刻度（0/4/10、0/48/120），取值范围和步长不变。
              (index === 1 || index === 3 || index === 4) && "max-[480px]:hidden",
            )}
            style={index === 0 ? { left: 0 } : index === range.ticks.length - 1 ? { right: 0 } : { left: tickLeft(tick, range) }}
          >
            {tickFormat(tick)}
          </span>
        ))}
      </div>
      <div className="mt-1 text-xs text-muted-foreground" data-slot={`${slot}-description`}>{description}</div>
    </div>
  )
}
