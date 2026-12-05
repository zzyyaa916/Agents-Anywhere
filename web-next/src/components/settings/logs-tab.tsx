"use client"
import * as React from "react"
import { apiClient } from "@/lib/api"
type LogRecord = { time: string; level: string; name: string; message: string; exception?: string }
type LogPage = { items: LogRecord[]; level: string }
const format = (items: LogRecord[]) =>
  items
    .map(
      (row) =>
        `${row.time} ${row.level} ${row.name} ${row.message}${row.exception ? `\n${row.exception}` : ""}`,
    )
    .join("\n")
export function LogsTab({
  token,
  connectors,
}: {
  token: string
  connectors: { id: string; name: string; status: string }[]
}) {
  const [connector, setConnector] = React.useState(""),
    [page, setPage] = React.useState<LogPage | null>(null),
    [error, setError] = React.useState(""),
    [busy, setBusy] = React.useState(false)
  const target =
    connector || connectors.find((item) => item.status === "online")?.id || connectors[0]?.id || ""
  React.useEffect(() => {
    if (!target) return
    let active = true
    setPage(null)
    setError("")
    apiClient
      .get<LogPage>(`/connectors/${encodeURIComponent(target)}/logs`, { token })
      .then((data) => {
        if (active) setPage(data)
      })
      .catch(() => {
        if (active) setError("无法读取连接器日志，请确认设备在线且已升级")
      })
    return () => {
      active = false
    }
  }, [target, token])
  const level = async (value: string) => {
    setBusy(true)
    setError("")
    try {
      setPage(
        await apiClient.patch<LogPage>(
          `/connectors/${encodeURIComponent(target)}/logs`,
          { level: value },
          { token },
        ),
      )
    } catch {
      setError("日志级别保存失败")
    } finally {
      setBusy(false)
    }
  }
  const download = async () => {
    setBusy(true)
    setError("")
    try {
      const data = await apiClient.get<LogPage>(`/connectors/${encodeURIComponent(target)}/logs`, {
        token,
        query: { limit: 1000 },
      })
      const url = URL.createObjectURL(
          new Blob([format(data.items)], { type: "text/plain;charset=utf-8" }),
        ),
        anchor = document.createElement("a")
      anchor.href = url
      anchor.download = "connector-logs.txt"
      anchor.click()
      setTimeout(() => URL.revokeObjectURL(url), 0)
    } catch {
      setError("日志下载失败，请重试")
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <div className="divide-y rounded-xl border bg-card">
        <div className="flex items-center gap-3 px-3.5 py-3">
          <span className="flex-1 text-[13px]">设备</span>
          <select
            aria-label="日志设备"
            className="max-w-[65%] rounded-lg border bg-background p-1.5 text-xs"
            value={target}
            disabled={busy}
            onChange={(e) => setConnector(e.target.value)}
          >
            {connectors.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </div>
        <div className="flex items-center gap-3 px-3.5 py-3">
          <span className="flex-1 text-[13px]">日志级别</span>
          <select
            aria-label="日志级别"
            className="rounded-lg border bg-background p-1.5 text-xs"
            value={page?.level ?? "INFO"}
            disabled={!page || busy}
            onChange={(e) => void level(e.target.value)}
          >
            <option value="INFO">信息</option>
            <option value="DEBUG">调试</option>
            <option value="WARNING">警告</option>
          </select>
        </div>
        <div className="flex items-center gap-3 px-3.5 py-3">
          <div className="flex-1 text-[13px]">
            最近日志
            <p className="text-[11px] text-muted-foreground">连接器保留 7 天 · 下载最近 1000 条</p>
          </div>
          <button
            className="rounded-lg border px-2.5 py-1 text-xs disabled:opacity-40"
            disabled={!page || busy}
            onClick={() => void download()}
          >
            下载
          </button>
        </div>
      </div>
      {error ? (
        <p role="alert" className="mt-2 text-xs text-destructive">
          {error}
        </p>
      ) : null}
      <pre className="mt-2.5 max-h-80 overflow-auto whitespace-pre-wrap break-all rounded-lg border bg-muted/50 p-3 text-[11px]">
        {page ? format(page.items) || "暂无日志" : "读取中…"}
      </pre>
    </>
  )
}
