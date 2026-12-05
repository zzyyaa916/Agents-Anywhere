"use client"
import * as React from "react"
import { toast } from "sonner"
import { apiClient } from "@/lib/api"
import { DesignDrawer } from "@/components/design-drawer"
import { enrollmentCommand, type Enrollment, type EnrollmentStatus } from "@/features/devices/model"

export function DeviceEnrollment({
  token,
  open,
  onOpenChange,
  onComplete,
}: {
  token: string
  open: boolean
  onOpenChange: (open: boolean) => void
  onComplete: () => void
}) {
  return (
    <DesignDrawer open={open} onOpenChange={onOpenChange} title="添加设备">
      {open ? (
        <EnrollmentForm
          token={token}
          onComplete={() => {
            onComplete()
            onOpenChange(false)
          }}
        />
      ) : null}
    </DesignDrawer>
  )
}
function EnrollmentForm({ token, onComplete }: { token: string; onComplete: () => void }) {
  const [mode, setMode] = React.useState<"pc" | "server">("pc"),
    [user, setUser] = React.useState("ubuntu"),
    [host, setHost] = React.useState("")
  const [enrollment, setEnrollment] = React.useState<Enrollment | null>(null),
    [status, setStatus] = React.useState<EnrollmentStatus | null>(null),
    [name, setName] = React.useState("")
  const [error, setError] = React.useState(""),
    [busy, setBusy] = React.useState(false),
    [revision, setRevision] = React.useState(0)
  const nameInput = React.useRef<HTMLInputElement>(null)
  React.useEffect(() => {
    let active = true
    setEnrollment(null)
    setStatus(null)
    setError("")
    apiClient
      .post<Enrollment>("/connectors/enrollment-tokens", {}, { token })
      .then((data) => {
        if (active) setEnrollment(data)
      })
      .catch(() => {
        if (active) setError("无法生成安装命令，请确认服务端已配置连接器安装包")
      })
    return () => {
      active = false
    }
  }, [token, revision])
  React.useEffect(() => {
    if (!enrollment) return
    let active = true,
      timer: ReturnType<typeof setTimeout>
    const poll = async () => {
      if (Date.parse(enrollment.expiresAt) <= Date.now()) {
        if (active) setStatus({ status: "expired" })
        return
      }
      try {
        const next = await apiClient.get<EnrollmentStatus>(
          `/connectors/enrollment-tokens/${encodeURIComponent(enrollment.enrollmentId)}`,
          { token },
        )
        if (!active) return
        setStatus(next)
        if (next.status === "expired" || (next.status === "registered" && next.online)) return
      } catch {
        /* A temporary disconnect must not issue another enrollment token. */
      }
      if (active) timer = setTimeout(() => void poll(), 1800)
    }
    void poll()
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [enrollment, token])
  const connected = status?.status === "registered" && status.online
  React.useEffect(() => {
    if (connected) {
      setName(host || "new-server")
      setTimeout(() => {
        nameInput.current?.focus()
        nameInput.current?.select()
      }, 0)
    }
  }, [connected])
  const command = enrollment ? enrollmentCommand(enrollment.installCommand, mode, user, host) : null
  const finish = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!status?.connectorId || !name.trim() || busy) return
    setBusy(true)
    try {
      await apiClient.patch(
        `/connectors/${encodeURIComponent(status.connectorId)}`,
        { name: name.trim() },
        { token },
      )
      toast.success(`「${name.trim()}」已加入`)
      onComplete()
    } catch {
      setError("保存设备名称失败，请重试")
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="device-enrollment space-y-4">
      <p className="text-xs leading-relaxed text-muted-foreground">
        把一台服务器上的 AI
        接进来。在你自己电脑的终端里粘贴一行命令即可，装好后设备会自动出现在列表里。
      </p>
      <div className="inline-flex rounded-[9px] bg-muted p-[3px]">
        {(
          [
            ["pc", "电脑"],
            ["server", "服务器"],
          ] as const
        ).map(([value, label]) => (
          <button
            key={value}
            className={`rounded-[7px] px-3 py-1 text-[13px] ${mode === value ? "bg-card font-semibold shadow-sm" : ""}`}
            onClick={() => setMode(value)}
          >
            {label}
          </button>
        ))}
      </div>
      {mode === "pc" ? (
        <div className="space-y-2">
          <div className="text-[13px]">① 填服务器的登录信息</div>
          <div className="flex gap-1.5">
            <input
              aria-label="服务器用户名"
              className="min-w-0 w-1/3 rounded-md border bg-background px-2 py-1.5"
              value={user}
              onChange={(e) => setUser(e.target.value)}
              placeholder="用户名"
            />
            <input
              aria-label="服务器地址"
              className="min-w-0 flex-1 rounded-md border bg-background px-2 py-1.5"
              value={host}
              onChange={(e) => setHost(e.target.value)}
              placeholder="服务器 IP 或域名"
            />
          </div>
        </div>
      ) : null}
      <div className="space-y-2">
        <div className="text-[13px]">
          {mode === "pc"
            ? "② 打开终端（Windows 用 PowerShell，Mac 用「终端」），粘贴回车："
            : "① 在服务器终端里粘贴："}
        </div>
        <div className="flex items-start gap-2 rounded-lg border bg-muted/50 p-2.5">
          <code className="min-w-0 flex-1 whitespace-pre-wrap break-all text-xs">
            {command ?? (enrollment ? "请填写有效的用户名和服务器地址" : "正在生成安装命令…")}
          </code>
          <button
            className="shrink-0 text-xs text-[#3b5bdb] disabled:opacity-40"
            disabled={!command || status?.status === "expired"}
            onClick={() => {
              if (command)
                void navigator.clipboard
                  .writeText(command)
                  .then(() => toast.success("已复制，去终端粘贴"))
                  .catch(() => setError("复制失败，请手动选择命令复制"))
            }}
          >
            复制
          </button>
        </div>
        {mode === "pc" ? (
          <p className="text-[11px] text-muted-foreground">
            会先通过 SSH
            登录服务器，再在服务器上安装连接器；中途要输一次服务器密码（配了密钥就不用）
          </p>
        ) : null}
      </div>
      <div className="text-[13px]">{mode === "pc" ? "③" : "②"} 等它自动注册</div>
      {connected ? (
        <form onSubmit={(event) => void finish(event)} className="space-y-2">
          <p className="text-[13px] text-emerald-700">● 已连上</p>
          <div className="flex gap-1.5">
            <input
              ref={nameInput}
              aria-label="新设备名称"
              className="min-w-0 flex-1 rounded-md border bg-background px-2 py-1.5"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <button
              type="submit"
              className="rounded-lg bg-primary px-3 text-primary-foreground disabled:opacity-40"
              disabled={!name.trim() || busy}
            >
              {busy ? "保存中…" : "完成"}
            </button>
          </div>
          <p className="text-[11px] text-muted-foreground">
            给它起个好认的名字，以后也能在设备详情里改
          </p>
        </form>
      ) : status?.status === "expired" ? (
        <div role="status" className="text-xs text-amber-700">
          口令已过期{" "}
          <button className="text-[#3b5bdb]" onClick={() => setRevision((value) => value + 1)}>
            重新生成
          </button>
        </div>
      ) : (
        <p className="text-xs text-muted-foreground">● 正在等待新设备… · 口令 10 分钟内有效</p>
      )}
      {error ? (
        <p role="alert" className="text-xs text-destructive">
          {error}{" "}
          {!enrollment ? (
            <button onClick={() => setRevision((value) => value + 1)}>重试</button>
          ) : null}
        </p>
      ) : null}
    </div>
  )
}
