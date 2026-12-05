"use client"
import * as React from "react"
import { toast } from "sonner"
import { apiClient } from "@/lib/api"
import { Switch } from "@/components/ui/switch"
import { useAiPreferences, type AiPreferences } from "@/features/ai-preferences"
import type { DeviceRuntimeListResponse } from "@/features/dashboard/types"
export function AiBehaviorTab({
  token,
  connectors,
}: {
  token: string
  connectors: { id: string; status: string }[]
}) {
  const { preferences, loading, busy, save, error } = useAiPreferences(token)
  const [options, setOptions] = React.useState<{ id: string; name: string }[]>([])
  React.useEffect(() => {
    let active = true
    void Promise.all(
      connectors.map(async (connector) => {
        try {
          return (
            (
              await apiClient.get<DeviceRuntimeListResponse>(
                `/connectors/${encodeURIComponent(connector.id)}/runtimes`,
                { token },
              )
            ).runtimes ?? []
          )
        } catch {
          return []
        }
      }),
    ).then((rows) => {
      if (active)
        setOptions([
          ...new Map(
            rows
              .flat()
              .filter((row) => row.present)
              .map((row) => [
                row.runtimeType,
                {
                  id: row.runtimeType,
                  name: (row.typeDisplayName || row.displayName).replace(
                    /^DSH$/,
                    "DeepSeek Harness",
                  ),
                },
              ]),
          ).values(),
        ])
    })
    return () => {
      active = false
    }
  }, [token, connectors])
  const change = (patch: Partial<AiPreferences>) => {
    void save(patch).catch(() => toast.error("保存 AI 设置失败"))
  }
  const disabled = loading || busy
  return (
    <>
      <div className="divide-y rounded-xl border bg-card">
        <div className="flex items-center gap-3 px-3.5 py-3">
          <div className="min-w-0 flex-1 text-[13px]">
            默认 AI<p className="text-[11px] text-muted-foreground">新建会话时预选</p>
          </div>
          <select
            aria-label="默认 AI"
            disabled={disabled || !options.length}
            className="max-w-[55%] rounded-lg border bg-background p-1.5 text-xs"
            value={preferences.defaultRuntime ?? ""}
            onChange={(event) => change({ defaultRuntime: event.target.value })}
          >
            <option disabled value="">
              请选择 AI
            </option>
            {options.map((option) => (
              <option key={option.id} value={option.id}>
                {option.name}
              </option>
            ))}
          </select>
        </div>
        <div className="flex items-center gap-3 px-3.5 py-3">
          <div className="min-w-0 flex-1 text-[13px]">
            AI 工作时按 Enter
            <p className="text-[11px] text-muted-foreground">另一种用 Ctrl+Enter</p>
          </div>
          <div className="inline-flex rounded-[9px] bg-muted p-[3px]">
            {(
              [
                ["queue", "排队"],
                ["steer", "插队"],
              ] as const
            ).map(([value, label]) => (
              <button
                key={value}
                disabled={disabled}
                aria-pressed={preferences.enterMode === value}
                className={`rounded-[7px] px-2.5 py-1 text-[13px] ${preferences.enterMode === value ? "bg-card font-semibold shadow-sm" : ""}`}
                onClick={() => change({ enterMode: value })}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        <div className="flex items-center gap-3 px-3.5 py-3">
          <div className="min-w-0 flex-1 text-[13px]">
            自动续跑（默认）
            <p className="text-[11px] text-muted-foreground">新会话默认开启；每个会话可以单独关</p>
          </div>
          <Switch
            aria-label="自动续跑（默认）"
            checked={preferences.autoResume}
            disabled={disabled}
            onCheckedChange={(autoResume) => change({ autoResume })}
          />
        </div>
        <div className="flex items-center gap-3 px-3.5 py-3">
          <div className="min-w-0 flex-1 text-[13px]">
            熔断阈值
            <p className="text-[11px] text-muted-foreground">联立组连续往返多少次后停下等你</p>
          </div>
          <select
            aria-label="熔断阈值"
            disabled={disabled}
            className="rounded-lg border bg-background p-1.5 text-xs"
            value={preferences.committeeMaxRounds}
            onChange={(event) =>
              change({ committeeMaxRounds: Number(event.target.value) as 5 | 10 | 20 })
            }
          >
            {[5, 10, 20].map((value) => (
              <option key={value} value={value}>
                {value} 次
              </option>
            ))}
          </select>
        </div>
        <div className="flex items-center gap-3 px-3.5 py-3">
          <div className="min-w-0 flex-1 text-[13px]">
            审核闭环
            <p className="text-[11px] text-muted-foreground">
              完成后自动请另一个 AI 审 diff；新会话生效，测试范围仍须确认
            </p>
          </div>
          <Switch
            aria-label="审核闭环"
            checked={preferences.reviewLoopDefault}
            disabled={disabled}
            onCheckedChange={(reviewLoopDefault) => change({ reviewLoopDefault })}
          />
        </div>
      </div>
      {error ? (
        <p role="alert" className="mt-2 text-xs text-destructive">
          {error}
        </p>
      ) : null}
    </>
  )
}
