"use client"
import * as React from "react"
import { toast } from "sonner"
import { Switch } from "@/components/ui/switch"
import {
  nativeDesktop,
  prepareNotificationSound,
  useLocalNotifications,
  type LocalNotificationPreferences,
} from "@/features/local-notifications"

export function NotificationsTab({ userId }: { userId: string }) {
  const [preferences, save] = useLocalNotifications(userId)
  const [permission, setPermission] = React.useState<string>("default"),
    [autostart, setAutostart] = React.useState<boolean | null>(null),
    [busy, setBusy] = React.useState(false)
  const desktop = typeof window !== "undefined" ? nativeDesktop() : undefined
  React.useEffect(() => {
    if (typeof Notification !== "undefined") setPermission(Notification.permission)
    if (desktop)
      void desktop.connector
        .getState()
        .then((state) => setAutostart(state.openAtLogin))
        .catch(() => toast.error("无法读取开机启动设置"))
  }, [desktop])
  const toggle = async (key: keyof LocalNotificationPreferences, enabled: boolean) => {
    setBusy(true)
    try {
      if (key !== "sound" && enabled) {
        if (desktop) await desktop.connector.saveSettings({ notificationsEnabled: true })
        else {
          const next = await Notification.requestPermission()
          setPermission(next)
          if (next !== "granted") {
            toast.error("系统通知尚未授权，请在浏览器设置中允许通知")
            return
          }
        }
      }
      if (key === "sound" && enabled) await prepareNotificationSound()
      save({ ...preferences, [key]: enabled })
    } catch {
      toast.error("无法保存本机通知设置")
    } finally {
      setBusy(false)
    }
  }
  const supported =
    Boolean(desktop) || (typeof Notification !== "undefined" && window.isSecureContext)
  return (
    <div className="divide-y rounded-xl border bg-card">
      {(
        [
          ["complete", "AI 完成时通知", "一轮结束时在本机通知"],
          ["decision", "需要拍板时通知", "待审核、熔断、额度用完"],
          ["sound", "通知声音", "仅在本机播放"],
        ] as const
      ).map(([key, label, hint]) => (
        <div className="flex items-center gap-3 px-3.5 py-3" key={key}>
          <div className="min-w-0 flex-1 text-[13px]">
            {label}
            <p className="text-[11px] text-muted-foreground">
              {key !== "sound" && !supported ? "当前浏览器不支持系统通知" : hint}
            </p>
          </div>
          <Switch
            aria-label={label}
            checked={
              preferences[key] && (key === "sound" || Boolean(desktop) || permission === "granted")
            }
            disabled={
              busy ||
              (key !== "sound" && !supported) ||
              (key === "sound" && typeof AudioContext === "undefined")
            }
            onCheckedChange={(enabled) => void toggle(key, enabled)}
          />
        </div>
      ))}
      {desktop ? (
        <div className="flex items-center gap-3 px-3.5 py-3">
          <div className="min-w-0 flex-1 text-[13px]">
            开机自动启动<p className="text-[11px] text-muted-foreground">仅本机桌面端</p>
          </div>
          <Switch
            aria-label="开机自动启动"
            checked={autostart ?? false}
            disabled={autostart === null || busy}
            onCheckedChange={(enabled) => {
              setBusy(true)
              void desktop.connector
                .saveSettings({ openAtLogin: enabled })
                .then(() => setAutostart(enabled))
                .catch(() => toast.error("保存开机启动设置失败"))
                .finally(() => setBusy(false))
            }}
          />
        </div>
      ) : null}
    </div>
  )
}
