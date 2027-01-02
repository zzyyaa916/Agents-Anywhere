/**
 * 自动使用 Codex 重置卡：阈值设置（前端部分）。
 *
 * 字段契约（待总指挥与 Codex 统一，见 docs/design/ui-2026-12/auto-reset-sliders-design.md）：
 * GET/PATCH /api/v2/preferences/ai
 *   autoConsumeResetCredit             boolean        默认 false（沿用现有开关字段）
 *   autoResetWeeklyRemainingPercent    integer 0..10  默认 1
 *   autoResetMinHoursUntilWeeklyReset  integer 0..120 默认 48
 * 前端只负责展示与保存；是否自动消费由 Server 判断。
 */

export const AUTO_RESET_FIELDS = {
  enabled: "autoConsumeResetCredit",
  weekly: "autoResetWeeklyRemainingPercent",
  hours: "autoResetMinHoursUntilWeeklyReset",
} as const

export const WEEKLY = { min: 0, max: 10, step: 1, defaultValue: 1, ticks: [0, 2, 4, 6, 8, 10] } as const
export const HOURS = { min: 0, max: 120, step: 1, defaultValue: 48, ticks: [0, 24, 48, 72, 96, 120] } as const

export type AutoResetConfig = { enabled: boolean; weekly: number; hours: number }
export type WeeklyPreview = { label: string; remaining: number; untilReset: number; stale: boolean }

/** Preview only. Consumption requires a fresh native credential check on the server and host. */
export function matchesWeeklyThresholds(sample: WeeklyPreview, draft: AutoResetConfig) {
  if (sample.stale || !Number.isFinite(sample.remaining) || sample.remaining < 0 || sample.remaining > 100
    || !Number.isFinite(sample.untilReset) || sample.untilReset <= 0) return null
  return sample.remaining <= draft.weekly && sample.untilReset >= draft.hours * 3600000
}

export type AutoResetPatch = Partial<AutoResetConfig>
export const DEFAULT_CONFIG: AutoResetConfig = { enabled: false, weekly: WEEKLY.defaultValue, hours: HOURS.defaultValue }

/** 只接受范围内的整数；0 是合法值，不能用真假判断替换成默认值。 */
export function validThreshold(value: unknown, range: { min: number; max: number }): value is number {
  return typeof value === "number" && Number.isInteger(value) && value >= range.min && value <= range.max
}

/**
 * Server 返回的偏好 → 配置。缺字段（旧配置）或非法值都退回默认值，并在 invalid 里列出非法字段，
 * 开关保留 Server 原值。
 */
export function parseAutoReset(raw: unknown): { config: AutoResetConfig; invalid: string[] } {
  const source = raw && typeof raw === "object" ? (raw as Record<string, unknown>) : {}
  const invalid: string[] = []
  const pick = (key: string, range: { min: number; max: number; defaultValue: number }) => {
    const value = source[key]
    if (value === undefined || value === null) return range.defaultValue
    if (validThreshold(value, range)) return value
    invalid.push(key)
    return range.defaultValue
  }
  return {
    config: {
      enabled: source[AUTO_RESET_FIELDS.enabled] === true,
      weekly: pick(AUTO_RESET_FIELDS.weekly, WEEKLY),
      hours: pick(AUTO_RESET_FIELDS.hours, HOURS),
    },
    invalid,
  }
}

/** The policy can be configured before the first eligible turn. Legacy servers stay restricted. */
export function autoConsumeRestriction(raw: unknown): string | null {
  if (raw && typeof raw === "object" && (raw as Record<string, unknown>).autoConsumeMode === "linux-file-turn-v1") return null
  const value = raw && typeof raw === "object" ? (raw as Record<string, unknown>).autoConsumeRestriction : null
  return typeof value === "string" && value ? value : null
}

/** 配置补丁 → 请求体（只带变化的字段，字段名与契约一致）。 */
export function patchBody(patch: AutoResetPatch): Record<string, boolean | number> {
  const body: Record<string, boolean | number> = {}
  if (patch.enabled !== undefined) body[AUTO_RESET_FIELDS.enabled] = patch.enabled
  if (patch.weekly !== undefined) body[AUTO_RESET_FIELDS.weekly] = patch.weekly
  if (patch.hours !== undefined) body[AUTO_RESET_FIELDS.hours] = patch.hours
  return body
}

export function sameConfig(left: AutoResetConfig, right: AutoResetConfig): boolean {
  return left.enabled === right.enabled && left.weekly === right.weekly && left.hours === right.hours
}

/**
 * 刻度在轨道上的位置。Radix Slider 的滑块会保持在轨道内（两端各内缩半个滑块宽），
 * 刻度按同样规则定位才能对齐。thumbPx 为滑块直径。
 */
export function tickLeft(value: number, range: { min: number; max: number }, thumbPx = 16): string {
  const ratio = (value - range.min) / (range.max - range.min)
  return `calc(${thumbPx / 2}px + (100% - ${thumbPx}px) * ${ratio})`
}

/**
 * 单通道保存队列：同一时间只有一个请求在途；在途期间的新修改合并成一份待发补丁，
 * 前一请求结束后再发。这样 Server 收到的顺序就是用户操作的顺序，旧值不会覆盖新值。
 */
export function createSaveQueue(
  send: (body: Record<string, boolean | number>) => Promise<unknown>,
  handlers: {
    onConfirmed: (raw: unknown, idle: boolean) => void
    onFailed: (failed: AutoResetPatch) => void
    onBusy?: (busy: boolean) => void
  },
) {
  let disposed = false
  let inFlight = false
  let pending: AutoResetPatch | null = null

  const flush = () => {
    if (disposed || inFlight || !pending) return
    const patch = pending
    pending = null
    inFlight = true
    handlers.onBusy?.(true)
    send(patchBody(patch))
      .then((raw) => {
        if (disposed) return
        inFlight = false
        handlers.onConfirmed(raw, pending === null)
      })
      .catch(() => {
        if (disposed) return
        inFlight = false
        // 失败时丢弃排在后面的修改：界面回到 Server 最后确认的配置，用户可整体重试。
        const failed = { ...patch, ...(pending ?? {}) }
        pending = null
        handlers.onFailed(failed)
      })
      .finally(() => {
        if (disposed) return
        if (pending) flush()
        else handlers.onBusy?.(false)
      })
  }

  return {
    save(patch: AutoResetPatch) {
      if (disposed) return
      pending = { ...(pending ?? {}), ...patch }
      flush()
    },
    dispose() {
      disposed = true
      pending = null
    },
    get busy() {
      return !disposed && (inFlight || pending !== null)
    },
  }
}
