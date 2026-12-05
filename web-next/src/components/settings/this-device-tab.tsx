"use client"
import * as React from "react"
import { toast } from "sonner"
import { nativeDesktop } from "@/features/local-notifications"
import { Switch } from "@/components/ui/switch"
import { apiClient } from "@/lib/api"
export function ThisDeviceTab({ token }: { token: string }) {
  const [state, setState] = React.useState<{
      running?: boolean
      startConnectorOnLaunch: boolean
      connectorId?: string
    } | null>(null),
    [busy, setBusy] = React.useState(false)
  const desktop = nativeDesktop()
  React.useEffect(() => {
    if (desktop)
      void desktop.connector
        .getState()
        .then(setState)
        .catch(() => toast.error("无法读取本机连接器"))
  }, [desktop])
  const run = async (action: () => Promise<unknown>) => {
    setBusy(true)
    try {
      await action()
      if (desktop) setState(await desktop.connector.getState())
    } catch {
      toast.error("本机设备操作失败")
    } finally {
      setBusy(false)
    }
  }
  if (!desktop) return null
  return (
    <>
      <p className="mb-2 text-xs text-muted-foreground">管理这台电脑上内置的连接器</p>
      <div className="divide-y rounded-xl border bg-card">
        <div className="flex items-center gap-3 px-3.5 py-3">
          <div className="flex-1 text-[13px]">
            本机连接器
            <p className="text-[11px] text-muted-foreground">
              {state ? (state.running ? "● 运行中" : "● 已停止") : "读取中…"}
            </p>
          </div>
          <button
            disabled={busy || !state}
            className="rounded-lg border px-2.5 py-1 text-xs disabled:opacity-40"
            onClick={() => void run(() => desktop.connector.restart())}
          >
            重启
          </button>
        </div>
        <div className="flex items-center gap-3 px-3.5 py-3">
          <div className="flex-1 text-[13px]">
            开机启动连接器<p className="text-[11px] text-muted-foreground">关掉后需要手动启动</p>
          </div>
          <Switch
            aria-label="开机启动连接器"
            checked={state?.startConnectorOnLaunch ?? false}
            disabled={busy || !state}
            onCheckedChange={(enabled) =>
              void run(() => desktop.connector.saveSettings({ startConnectorOnLaunch: enabled }))
            }
          />
        </div>
        <div className="flex items-center gap-3 px-3.5 py-3">
          <span className="flex-1 text-[13px]">本机 Runtime</span>
          <button
            disabled={busy || !state?.connectorId}
            className="rounded-lg border px-2.5 py-1 text-xs disabled:opacity-40"
            onClick={() =>
              void run(() =>
                apiClient.post(
                  `/connectors/${encodeURIComponent(state?.connectorId ?? "")}/runtimes/discover`,
                  {},
                  { token },
                ),
              )
            }
          >
            重新检测
          </button>
        </div>
      </div>
    </>
  )
}
