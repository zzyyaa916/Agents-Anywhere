"use client"
import * as React from "react"
import { toast } from "sonner"
import { apiClient } from "@/lib/api"
import { Switch } from "@/components/ui/switch"
import { Dialog, DialogContent, DialogTitle, DialogDescription } from "@/components/ui/dialog"
import type { ConnectorView } from "@/features/dashboard/types"

type Mcp = {
  key: string
  id: string
  connectorId: string
  enabled?: boolean
  commandConfigured: boolean
  urlConfigured: boolean
}
export function McpTab({
  token,
  connectors,
}: {
  token: string
  connectors: Pick<ConnectorView, "id" | "name" | "status">[]
}) {
  const [servers, setServers] = React.useState<Mcp[]>([]),
    [open, setOpen] = React.useState(false),
    [error, setError] = React.useState("")
  const [name, setName] = React.useState(""),
    [kind, setKind] = React.useState("stdio"),
    [value, setValue] = React.useState(""),
    [connector, setConnector] = React.useState(""),
    [busy, setBusy] = React.useState(false)
  const load = React.useCallback(async () => {
    try {
      const data = await apiClient.get<{ servers: Mcp[] }>("/extensions/mcp", { token })
      setServers(data.servers)
      setError("")
    } catch {
      setError("无法读取 MCP 服务器")
    }
  }, [token])
  React.useEffect(() => {
    void load()
  }, [load])
  const toggle = async (server: Mcp, enabled: boolean) => {
    try {
      await apiClient.patch(
        `/extensions/mcp/${encodeURIComponent(server.key)}`,
        { enabled },
        { token },
      )
      await load()
    } catch {
      toast.error("保存 MCP 设置失败")
    }
  }
  const add = async (event: React.FormEvent) => {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    setError("")
    try {
      await apiClient.post(
        "/extensions/mcp",
        {
          id: name,
          connectorId: connector || connectors[0]?.id,
          ...(kind === "stdio" ? { commandText: value } : { url: value }),
        },
        { token },
      )
      setOpen(false)
      setName("")
      setValue("")
      await load()
    } catch {
      setError("保存失败，请检查名称、命令或 HTTPS 地址")
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <div className="divide-y rounded-xl border bg-card">
        {servers.map((server) => (
          <div key={server.key} className="flex items-center gap-3 px-3.5 py-3">
            <div className="min-w-0 flex-1">
              <span className="text-[13px]">{server.id}</span>
              <p className="text-[11px] text-muted-foreground">
                {server.urlConfigured ? "URL（HTTP）" : "命令（stdio）"} ·{" "}
                {connectors.find((c) => c.id === server.connectorId)?.name ?? "设备"}
              </p>
            </div>
            <Switch
              checked={server.enabled !== false}
              aria-label={`${server.id} 启用`}
              onCheckedChange={(enabled) => void toggle(server, enabled)}
            />
          </div>
        ))}
        <div className="px-3.5 py-3">
          <button className="rounded-lg border px-2.5 py-1 text-xs" onClick={() => setOpen(true)}>
            ＋ 添加 MCP
          </button>
          <p className="mt-2 text-[11px] text-muted-foreground">变更在运行时下次启动时生效</p>
        </div>
      </div>
      {error ? (
        <p role="alert" className="mt-2 text-xs text-destructive">
          {error}
        </p>
      ) : null}
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent
          className="block5-dialog z-[81]"
          overlayClassName="block5-dialog-overlay z-[80]"
        >
          <DialogTitle className="text-[15px]">添加 MCP 服务器</DialogTitle>
          <DialogDescription className="sr-only">配置设备上的 MCP 服务器</DialogDescription>
          <form onSubmit={(event) => void add(event)} className="space-y-3 text-[13px]">
            <label className="block">
              名称
              <input
                required
                aria-label="MCP 名称"
                className="mt-1 w-full rounded-lg border bg-background p-2"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </label>
            <label className="block">
              设备
              <select
                aria-label="MCP 设备"
                className="mt-1 w-full rounded-lg border bg-background p-2"
                value={connector || connectors[0]?.id || ""}
                onChange={(e) => setConnector(e.target.value)}
              >
                {connectors.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              类型
              <select
                aria-label="MCP 类型"
                className="mt-1 w-full rounded-lg border bg-background p-2"
                value={kind}
                onChange={(e) => setKind(e.target.value)}
              >
                <option value="stdio">命令（stdio）</option>
                <option value="http">URL（HTTP）</option>
              </select>
            </label>
            <label className="block">
              {kind === "stdio" ? "命令" : "HTTPS 地址"}
              <input
                required
                aria-label="MCP 命令或地址"
                className="mt-1 w-full rounded-lg border bg-background p-2"
                value={value}
                placeholder={
                  kind === "stdio" ? "npx -y @modelcontextprotocol/server-…" : "https://…"
                }
                onChange={(e) => setValue(e.target.value)}
              />
            </label>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                className="rounded-lg border px-3 py-1.5"
                onClick={() => setOpen(false)}
              >
                取消
              </button>
              <button
                disabled={busy || !connectors.length}
                className="rounded-lg bg-primary px-3 py-1.5 text-primary-foreground"
              >
                {busy ? "保存中…" : "添加"}
              </button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </>
  )
}
