"use client"

import * as React from "react"
import { Laptop, Plus } from "lucide-react"
import { useTranslations } from "next-intl"

import { SessionAgentIcon } from "@/components/sidebar/session-agent-icon"
import { useWorkspace } from "@/components/workspace-context"
import { apiClient } from "@/lib/api"
import { useAuth } from "@/components/auth/auth-context"
import type { DeviceRuntimeListResponse, DeviceRuntimeView } from "@/features/dashboard/types"

const osLabel = (os: string | null | undefined) =>
  os === "windows" ? "Windows" : os === "macos" ? "macOS" : os === "linux" ? "Linux" : ""

export function DevicesPage() {
  const t = useTranslations("pages.devices")
  const { connectors, navigateToDevice, openPairDeviceDialog, isLoading } = useWorkspace()
  const { session } = useAuth()
  const token = session?.accessToken
  const [runtimes, setRuntimes] = React.useState<Record<string, DeviceRuntimeView[]>>({})

  React.useEffect(() => {
    if (!token) return
    let alive = true
    const online = connectors.filter((connector) => connector.status === "online")
    void Promise.all(
      online.map(async (connector) => {
        try {
          const data = await apiClient.get<DeviceRuntimeListResponse>(`/connectors/${encodeURIComponent(connector.id)}/runtimes`, { token })
          return [connector.id, (data.runtimes ?? []).filter((runtime) => runtime.present !== false)] as const
        } catch {
          return [connector.id, []] as const
        }
      }),
    ).then((rows) => { if (alive) setRuntimes(Object.fromEntries(rows)) })
    return () => { alive = false }
  }, [connectors, token])

  return (
    <div className="mx-auto w-full max-w-[900px] px-6 py-5 pb-20">
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="flex-1">
          <h1 className="text-[15px] font-semibold">{t("title")}</h1>
          <div className="text-xs text-muted-foreground">{t("subtitle")}</div>
        </div>
        <button className="inline-flex h-8 items-center gap-1 rounded-lg bg-primary px-3 text-[13px] text-primary-foreground" onClick={openPairDeviceDialog}>
          <Plus className="size-4" />{t("add")}
        </button>
      </div>

      {isLoading && !connectors.length ? <p className="text-xs text-muted-foreground">{t("loading")}</p> : null}
      {!isLoading && !connectors.length ? (
        <div className="rounded-xl border bg-card p-8 text-center">
          <Laptop className="mx-auto mb-2 size-6 text-muted-foreground" />
          <p className="text-sm">{t("empty")}</p>
          <button className="mt-3 text-xs text-primary" onClick={openPairDeviceDialog}>{t("add")}</button>
        </div>
      ) : null}

      <div className="space-y-2">
        {connectors.map((connector) => {
          const online = connector.status === "online"
          const list = runtimes[connector.id] ?? []
          return (
            <button
              key={connector.id}
              className="flex w-full items-center gap-3 rounded-xl border bg-card px-4 py-3 text-left hover:border-[#d6d6cf]"
              onClick={() => navigateToDevice(connector.id)}
            >
              <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground">
                <Laptop className="size-[18px]" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate font-medium">{connector.name}</span>
                <span className="block text-xs text-muted-foreground">
                  {[osLabel(connector.deviceOs), connector.lastSeenAt ? t("lastSeen", { time: new Date(connector.lastSeenAt).toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false }) }) : null].filter(Boolean).join(" · ")}
                </span>
              </span>
              {list.length ? (
                <span className="hidden items-center gap-1 sm:flex">
                  {list.slice(0, 3).map((runtime) => (
                    <span key={runtime.runtimeId} className="flex size-6 items-center justify-center rounded-full border bg-background">
                      <SessionAgentIcon runtime={runtime.runtimeId} runtimeType={runtime.runtimeType} colored />
                    </span>
                  ))}
                </span>
              ) : null}
              <span className={`inline-flex items-center gap-1.5 text-xs ${online ? "text-emerald-700" : "text-muted-foreground"}`}>
                <span className={`size-1.5 rounded-full ${online ? "bg-emerald-600" : "bg-muted-foreground/50"}`} />
                {online ? t("online") : t("offline")}
              </span>
            </button>
          )
        })}
      </div>
    </div>
  )
}
