"use client"
import * as React from "react"
import { Monitor, Pencil, Plus } from "lucide-react"
import { toast } from "sonner"
import { SessionAgentIcon } from "@/components/sidebar/session-agent-icon"
import { useWorkspace } from "@/components/workspace-context"
import { apiClient } from "@/lib/api"
import { useAuth } from "@/components/auth/auth-context"
import { DesignDrawer } from "@/components/design-drawer"
import { DeviceEnrollment } from "./device-enrollment"
import { DeviceMobileCard } from "./device-mobile-card"
import { gigabytes, type DeviceSystem } from "@/features/devices/model"
import type {
  ConnectorView,
  DeviceRuntimeListResponse,
  DeviceRuntimeView,
} from "@/features/dashboard/types"
import {
  ContextMenu,
  ContextMenuContent,
  ContextMenuItem,
  ContextMenuTrigger,
  ContextMenuSeparator,
} from "@/components/ui/context-menu"
import { Dialog, DialogContent, DialogTitle, DialogDescription } from "@/components/ui/dialog"
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogCancel,
  AlertDialogAction,
} from "@/components/ui/alert-dialog"

type Device = Pick<ConnectorView, "id" | "name" | "status">
type ServiceStatus = {
  version: string
  health: string
  healthStatus?: number
  online: number
  total: number
  canBackup: boolean
  lastBackup: { completedAt: string; sizeBytes: number } | null
}
const button = "rounded-lg border bg-card px-2.5 py-1 text-xs disabled:opacity-40 hover:bg-muted"
function Status({ online }: { online: boolean }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-[10px] py-[2px] text-xs ${online ? "bg-[#e9f6ef] text-[#17794a] dark:bg-emerald-950 dark:text-emerald-200" : "bg-muted text-muted-foreground"}`}
    >
      <span
        className={`size-[7px] rounded-full ${online ? "bg-emerald-600" : "bg-muted-foreground/50"}`}
      />
      {online ? "在线" : "离线"}
    </span>
  )
}

export function DevicesPage() {
  const { connectors, refreshData, isLoading } = useWorkspace()
  const { session } = useAuth()
  const token = session?.accessToken ?? ""
  const [runtimes, setRuntimes] = React.useState<Record<string, DeviceRuntimeView[]>>({}),
    [systems, setSystems] = React.useState<Record<string, DeviceSystem>>({})
  const [service, setService] = React.useState<ServiceStatus | null>(null),
    [serviceFailed, setServiceFailed] = React.useState(false),
    [serviceBusy, setServiceBusy] = React.useState(false),
    [backupBusy, setBackupBusy] = React.useState(false)
  const [selected, setSelected] = React.useState<string | null>(null),
    [addOpen, setAddOpen] = React.useState(false),
    [renaming, setRenaming] = React.useState<Device | null>(null),
    [name, setName] = React.useState("")
  const [removing, setRemoving] = React.useState<Device | null>(null),
    [removed, setRemoved] = React.useState<string[]>([]),
    [names, setNames] = React.useState<Record<string, string>>({}),
    [busy, setBusy] = React.useState(false)
  const [runtimeBusy, setRuntimeBusy] = React.useState<string | null>(null)
  const loadService = React.useCallback(async () => {
    if (!token) return
    setServiceBusy(true)
    try {
      setService(await apiClient.get<ServiceStatus>("/service/status", { token, signal: AbortSignal.timeout(8000) }))
      setServiceFailed(false)
    } catch {
      setServiceFailed(true)
    } finally {
      setServiceBusy(false)
    }
  }, [token])
  React.useEffect(() => {
    void loadService()
  }, [loadService])
  // Heartbeat updates replace the array even when the online set is unchanged.
  const onlineKey = JSON.stringify(connectors.filter(d => d.status === "online").map(d => d.id).sort())
  const [resourceRevision, setResourceRevision] = React.useState(0)
  const [reading, setReading] = React.useState(false)
  React.useEffect(() => {
    if (!token) return
    const controller = new AbortController()
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(10000)])
    setRuntimes({})
    for (const id of JSON.parse(onlineKey) as string[]) {
      void apiClient.get<DeviceRuntimeListResponse>(`/connectors/${encodeURIComponent(id)}/runtimes`, { token, signal })
        .then(({ runtimes }) => {
          if (!signal.aborted) setRuntimes(current => ({
            ...current, [id]: (runtimes ?? []).filter(item => item.present !== false),
          }))
        }).catch(() => { /* The system panel remains independently available. */ })
    }
    return () => controller.abort()
  }, [onlineKey, token])
  const selectedStatus = connectors.find(item => item.id === selected)?.status
  React.useEffect(() => {
    if (!token || !selected) return
    const controller = new AbortController()
    setReading(true)
    void apiClient.get<DeviceSystem>(`/connectors/${encodeURIComponent(selected)}/system`, {
      token, signal: AbortSignal.any([controller.signal, AbortSignal.timeout(12000)]),
    }).then(data => {
      if (!controller.signal.aborted) setSystems(current => ({ ...current, [selected]: data }))
    }).catch(() => {
      if (!controller.signal.aborted) setSystems(current => ({
        ...current, [selected]: { ...current[selected], stale: true, status: current[selected]?.sampledAt ? "cached" : "unavailable" },
      }))
    }).finally(() => { if (!controller.signal.aborted) setReading(false) })
    return () => controller.abort()
  }, [selected, selectedStatus, token, resourceRevision])
  const list = connectors
    .filter((item) => !removed.includes(item.id))
    .map((item) => ({ ...item, name: names[item.id] ?? item.name }))
  const device = list.find((item) => item.id === selected)
  const system = device ? systems[device.id] : null
  const rename = (connector: Device) => {
    setName(connector.name)
    setRenaming(connector)
  }
  const saveName = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!renaming || !name.trim() || busy) return
    setBusy(true)
    try {
      await apiClient.patch(
        `/connectors/${encodeURIComponent(renaming.id)}`,
        { name: name.trim() },
        { token },
      )
      setNames((current) => ({ ...current, [renaming.id]: name.trim() }))
      setRenaming(null)
      await refreshData()
    } catch {
      toast.error("重命名失败，请重试")
    } finally {
      setBusy(false)
    }
  }
  const remove = async () => {
    if (!removing || busy) return
    const id = removing.id
    setBusy(true)
    try {
      await apiClient.delete(`/connectors/${encodeURIComponent(id)}`, {
        token,
      })
      setRemoved((current) => [...current, id])
      setSelected(null)
      setRemoving(null)
      await refreshData()
      await loadService()
      toast.success("已移除")
    } catch {
      toast.error("移除失败，请重试")
    } finally {
      setBusy(false)
    }
  }
  const backup = async () => {
    if (backupBusy) return
    setBackupBusy(true)
    try {
      await apiClient.post("/service/backups", {}, { token })
      await loadService()
      toast.success("备份已完成")
    } catch {
      toast.error("备份失败，请检查服务器配置后重试")
    } finally {
      setBackupBusy(false)
    }
  }
  const restart = async (runtime: DeviceRuntimeView) => {
    if (!device || runtimeBusy) return
    setRuntimeBusy(runtime.runtimeId)
    const path = `/connectors/${encodeURIComponent(device.id)}/runtimes/${encodeURIComponent(runtime.runtimeId)}/active`
    try {
      await apiClient.put(path, { active: false }, { token })
      await apiClient.put(path, { active: true }, { token })
      const data = await apiClient.get<DeviceRuntimeListResponse>(
        `/connectors/${encodeURIComponent(device.id)}/runtimes`,
        { token },
      )
      setRuntimes((current) => ({
        ...current,
        [device.id]: data.runtimes ?? [],
      }))
      toast.success("已重启连接器")
    } catch {
      toast.error("重启未完成，请检查设备连接状态")
    } finally {
      setRuntimeBusy(null)
    }
  }
  return (
    <div data-slot="devices-page" className="block5-page mx-auto w-full max-w-[900px] px-6 py-5 pb-20 text-sm">
      <div className="mb-4 flex items-center gap-3">
        <div className="min-w-0 flex-1">
          <div className="text-xs text-muted-foreground">点设备看连接器和资源占用</div>
        </div>
        <button
          className="inline-flex h-8 items-center gap-1 rounded-lg bg-primary px-3 text-[13px] text-primary-foreground"
          onClick={() => setAddOpen(true)}
        >
          <Plus className="size-3.5" />
          添加设备
        </button>
      </div>
      {!list.length ? (
        <p className="rounded-xl border bg-card p-8 text-center text-xs text-muted-foreground">
          {isLoading ? "加载中…" : "暂无设备，添加设备后即可连接 AI"}
        </p>
      ) : null}
      <div className="space-y-2">
        {list.map((connector) => {
          const info = systems[connector.id],
            online = connector.status === "online"
          return (
            <ContextMenu key={connector.id}>
              <ContextMenuTrigger asChild>
                <button
                  className="flex w-full items-center gap-3 rounded-xl border bg-card px-4 py-3 text-left hover:border-[#d6d6cf]"
                  onClick={() => setSelected(connector.id)}
                >
                  <span className="flex size-9 shrink-0 items-center justify-center rounded-[10px] bg-muted text-muted-foreground">
                    <Monitor className="size-[18px]" />
                  </span>
                  <span className="min-w-0 flex-1">
                    <b className="block truncate text-sm font-semibold">{connector.name}</b>
                    <span className="block truncate text-xs text-muted-foreground">
                      {[
                        info?.os ?? connector.deviceOs,
                        info?.architecture,
                        info?.cpuCount ? `${info.cpuCount} 核` : null,
                        info?.memory ? gigabytes(info.memory.total) : null,
                      ]
                        .filter(Boolean)
                        .join(" · ") || "等待设备信息"}
                    </span>
                  </span>
                  <span className="mr-1.5 hidden items-center -space-x-1 min-[821px]:flex">
                    {(runtimes[connector.id] ?? []).slice(0, 3).map((runtime) => (
                      <span
                        key={runtime.runtimeId}
                        className="flex size-[22px] items-center justify-center rounded-full border bg-card"
                      >
                        <SessionAgentIcon
                          runtime={runtime.runtimeId}
                          runtimeType={runtime.runtimeType}
                          colored
                        />
                      </span>
                    ))}
                  </span>
                  <span className="shrink-0 text-right">
                    <Status online={online} />
                    <span className="block text-[11px] text-muted-foreground">
                      {info?.connectorVersion ? `连接器 ${info.connectorVersion}` : ""}
                    </span>
                  </span>
                </button>
              </ContextMenuTrigger>
              <ContextMenuContent className="z-[85]">
                <ContextMenuItem onSelect={() => rename(connector)}>重命名</ContextMenuItem>
                <ContextMenuSeparator />
                <ContextMenuItem
                  className="text-destructive"
                  onSelect={() => setRemoving(connector)}
                >
                  移除设备
                </ContextMenuItem>
              </ContextMenuContent>
            </ContextMenu>
          )
        })}
      </div>
      <section aria-label="中枢服务" className="mt-3 rounded-xl border bg-card p-4">
        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`size-1.5 rounded-full ${serviceFailed || !service ? "bg-muted-foreground" : service.health === "ok" ? "bg-emerald-600" : "bg-red-600"}`}
          />
          <b className="text-sm">中枢服务</b>
          <span className="min-w-0 truncate text-[11px] text-muted-foreground">
            {typeof window === "undefined" ? "" : window.location.host}
          </span>
          <button
            disabled={serviceBusy}
            className={`${button} ml-auto`}
            onClick={() => void loadService()}
          >
            {serviceBusy ? "读取中…" : "刷新"}
          </button>
        </div>
        <div className="mt-3 grid grid-cols-2 gap-2.5 text-[13px] min-[821px]:grid-cols-4">
          <div>
            <div className="text-[11px] text-muted-foreground">版本</div>
            {service?.version ?? "—"}
          </div>
          <div>
            <div className="text-[11px] text-muted-foreground">健康检查</div>
            <span
              className={
                serviceFailed || service?.health === "error"
                  ? "text-destructive"
                  : "text-emerald-700"
              }
            >
              {serviceFailed
                ? "读取失败"
                : service
                  ? `${service.health === "ok" ? "正常" : "异常"} · ${service.healthStatus ?? 200}`
                  : "读取中…"}
            </span>
          </div>
          <div>
            <div className="text-[11px] text-muted-foreground">在线连接器</div>
            {service ? `${service.online} / ${service.total}` : "—"}
          </div>
          <div>
            <div className="text-[11px] text-muted-foreground">上次备份</div>
            <span className="text-[11px]">
              {service?.lastBackup
                ? new Date(service.lastBackup.completedAt).toLocaleString("zh-CN")
                : "暂无记录"}
            </span>
            {service?.canBackup ? (
              <button
                className="ml-1 text-xs text-[#3b5bdb] disabled:opacity-40"
                disabled={backupBusy}
                onClick={() => void backup()}
              >
                {backupBusy ? "备份中…" : "立即备份"}
              </button>
            ) : null}
          </div>
        </div>
      </section>
      {token ? <DeviceMobileCard token={token} /> : null}
      <DeviceEnrollment
        token={token}
        open={addOpen}
        onOpenChange={setAddOpen}
        onComplete={() => {
          void refreshData()
          void loadService()
        }}
      />
      <DesignDrawer
        open={Boolean(device)}
        onOpenChange={(open) => {
          if (!open) setSelected(null)
        }}
        title={device?.name ?? "设备"}
      >
        {device ? (
          <div className="space-y-4">
            <div className="flex items-center">
              <Status online={device.status === "online"} />
              <button
                className={`${button} ml-auto inline-flex items-center gap-1`}
                onClick={() => rename(device)}
              >
                <Pencil className="size-3" />
                重命名
              </button>
            </div>
            <h2 className="text-xs text-muted-foreground">连接器</h2>
            <div className="divide-y rounded-xl border">
              {(runtimes[device.id] ?? []).map((runtime) => (
                <div key={runtime.runtimeId} className="flex items-center gap-2.5 px-3 py-2.5">
                  <span className="flex size-6 shrink-0 items-center justify-center rounded-full border bg-background [&>svg]:size-[62%]">
                    <SessionAgentIcon
                      runtime={runtime.runtimeId}
                      runtimeType={runtime.runtimeType}
                      colored
                    />
                  </span>
                  <div className="min-w-0 flex-1">
                    <span className="text-[13px]">
                      {runtime.displayName.replace(/^DSH$/, "DeepSeek Harness")}
                    </span>
                    <div className="text-[11px] text-muted-foreground">
                      {device.status === "offline"
                        ? "连接器离线"
                        : runtime.status === "running"
                          ? "已连接"
                          : runtime.status === "error"
                            ? "出错"
                            : "未启动"}
                    </div>
                  </div>
                  <button
                    className={`${button} shrink-0`}
                    disabled={device.status === "offline" || Boolean(runtimeBusy)}
                    onClick={() => void restart(runtime)}
                  >
                    {runtimeBusy === runtime.runtimeId ? "重启中…" : "重启"}
                  </button>
                </div>
              ))}
              {!runtimes[device.id]?.length ? (
                <p className="p-3 text-xs text-muted-foreground">尚未检测到 AI 连接器</p>
              ) : null}
            </div>
            <div className="flex items-center justify-between">
              <h2 className="text-xs text-muted-foreground">资源占用</h2>
              <button type="button" className="text-xs" disabled={reading} onClick={() => setResourceRevision(n => n + 1)}>
                {reading ? "正在读取资源…" : "刷新资源"}
              </button>
            </div>
            {system?.stale ? (
              <p className="text-[11px] text-amber-700">
                {system.sampledAt
                  ? `上次读取：${new Date(system.sampledAt).toLocaleString("zh-CN")} · 数据已过期`
                  : device.status === "online" ? "未取得资源数据，请检查连接器版本和连接状态" : "设备离线，暂无缓存"}
              </p>
            ) : null}
            <div className="divide-y rounded-xl border">
              {[
                {
                  label: "CPU",
                  value: system?.cpuPercent,
                  text: system?.cpuPercent == null ? "—" : `${system.cpuPercent}%`,
                },
                {
                  label: "内存",
                  value: system?.memory?.percent,
                  text: system?.memory
                    ? `${gigabytes(system.memory.used)} / ${gigabytes(system.memory.total)}`
                    : "—",
                },
                {
                  label: "磁盘",
                  value: system?.disk?.percent,
                  text: system?.disk
                    ? `${system.disk.percent}% · 剩余 ${gigabytes(system.disk.free)}`
                    : "—",
                },
              ].map((row) => (
                <div className="px-3 py-2.5" key={row.label}>
                  <div className="mb-1.5 flex justify-between text-[13px]">
                    <span>{row.label}</span>
                    <span className="text-[11px] text-muted-foreground">{row.text}</span>
                  </div>
                  <div className="h-1.5 rounded-full bg-muted">
                    <div
                      className="h-full rounded-full bg-[#3b5bdb]"
                      style={{ width: `${row.value ?? 0}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
            <button className={`${button} text-destructive`} onClick={() => setRemoving(device)}>
              移除设备
            </button>
          </div>
        ) : null}
      </DesignDrawer>
      <Dialog
        open={Boolean(renaming)}
        onOpenChange={(open) => {
          if (!open && !busy) setRenaming(null)
        }}
      >
        <DialogContent
          className="block5-dialog z-[81]"
          overlayClassName="block5-dialog-overlay z-[80]"
        >
          <DialogTitle className="text-[15px]">重命名设备</DialogTitle>
          <DialogDescription className="sr-only">修改设备显示名称</DialogDescription>
          <form onSubmit={(event) => void saveName(event)} className="space-y-4">
            <input
              autoFocus
              onFocus={(e) => e.target.select()}
              aria-label="设备名称"
              className="w-full rounded-lg border bg-background px-3 py-2 text-sm"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                className={button}
                disabled={busy}
                onClick={() => setRenaming(null)}
              >
                取消
              </button>
              <button
                className={`${button} bg-primary text-primary-foreground`}
                disabled={busy || !name.trim()}
              >
                保存
              </button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
      <AlertDialog
        open={Boolean(removing)}
        onOpenChange={(open) => {
          if (!open && !busy) setRemoving(null)
        }}
      >
        <AlertDialogContent
          className="block5-dialog z-[81]"
          overlayClassName="block5-dialog-overlay z-[80]"
        >
          <AlertDialogHeader>
            <AlertDialogTitle>移除「{removing?.name}」？</AlertDialogTitle>
            <AlertDialogDescription>
              连接器会被注销，设备上的文件不受影响；新建会话里也不再出现它。
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={busy}>取消</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              disabled={busy}
              onClick={(event) => {
                event.preventDefault()
                void remove()
              }}
            >
              {busy ? "移除中…" : "移除"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}
