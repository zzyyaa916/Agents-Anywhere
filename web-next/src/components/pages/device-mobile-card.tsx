"use client"
import * as React from "react"
import QRCode from "qrcode"
import { authApi } from "@/features/auth/api"
import type { MobileLoginQrCreateResponse, MobileLoginStatusResponse } from "@/features/auth/types"
import { mobileLoginQrPayload } from "./mobile-signin-panel"

export function DeviceMobileCard({ token }: { token: string }) {
  const [qr, setQr] = React.useState<MobileLoginQrCreateResponse | null>(null),
    [image, setImage] = React.useState("")
  const [status, setStatus] = React.useState<MobileLoginStatusResponse | null>(null),
    [busy, setBusy] = React.useState(false),
    [error, setError] = React.useState("")
  const [connectedDevices, setConnectedDevices] = React.useState<string[]>([])
  React.useEffect(() => {
    setConnectedDevices([])
  }, [token])
  React.useEffect(() => {
    if (status?.status === "consumed")
      setConnectedDevices((current) => [...new Set([...current, status.deviceName ?? "手机"])])
  }, [status])
  const generation = React.useRef(0)
  const generate = React.useCallback(async () => {
    const current = ++generation.current
    setBusy(true)
    setError("")
    setStatus(null)
    setImage("")
    setQr(null)
    try {
      const next = await authApi.createMobileLoginQr(token)
      const image = await QRCode.toDataURL(JSON.stringify(mobileLoginQrPayload(next)), {
        margin: 1,
        width: 136,
      })
      if (current === generation.current) {
        setQr(next)
        setImage(image)
      }
    } catch {
      if (current === generation.current) setError("二维码生成失败，请重试")
    } finally {
      if (current === generation.current) setBusy(false)
    }
  }, [token])
  React.useEffect(() => {
    void generate()
    return () => {
      generation.current++
    }
  }, [generate])
  React.useEffect(() => {
    if (!qr || ["consumed", "rejected", "expired"].includes(status?.status ?? "")) return
    let active = true,
      timer: ReturnType<typeof setTimeout>
    const poll = async () => {
      try {
        const next = await authApi.mobileLoginStatus(token, qr.loginToken)
        if (active) setStatus(next)
      } catch {
        /* Keep the QR available during a transient connection failure. */
      }
      if (active) timer = setTimeout(() => void poll(), 1600)
    }
    void poll()
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [qr, token, status?.status])
  const confirm = async (approved: boolean) => {
    if (!qr || busy) return
    const current = generation.current
    setBusy(true)
    try {
      const next = await authApi.confirmMobileLogin(token, qr.loginToken, approved)
      if (current === generation.current) setStatus(next)
    } catch {
      setError("确认失败，请重试")
    } finally {
      if (current === generation.current) setBusy(false)
    }
  }
  return (
    <section
      aria-label="手机连接"
      className="mt-3 flex flex-wrap items-center gap-[18px] rounded-xl border bg-card p-4"
    >
      <div className="flex size-[136px] shrink-0 items-center justify-center rounded-[10px] border bg-white p-2">
        {image && status?.status !== "expired" ? (
          <img src={image} width={120} height={120} alt="手机连接二维码" />
        ) : (
          <span className="text-xs text-muted-foreground">{busy ? "生成中…" : "二维码已失效"}</span>
        )}
      </div>
      <div className="min-w-[180px] flex-1">
        <b className="text-sm">手机连接</b>
        <p className="mt-[3px] text-xs text-muted-foreground">
          用手机打开 Agents Anywhere，扫码即可连接
        </p>
        <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
          <button
            className="rounded-lg border px-2 py-1 text-xs disabled:opacity-40"
            disabled={busy}
            onClick={() => void generate()}
          >
            刷新二维码
          </button>
          {connectedDevices.map((name) => (
            <span
              key={name}
              className="rounded-full bg-[#e9f6ef] px-2.5 py-0.5 text-xs text-[#17794a]"
            >
              ● {name} · 已连接
            </span>
          ))}
        </div>
        {status?.status === "pending_web_confirm" ? (
          <div className="mt-2 text-xs">
            <p>确认连接「{status.deviceName ?? "新设备"}」？</p>
            <button
              disabled={busy}
              className="mr-3 mt-1 text-[#3b5bdb]"
              onClick={() => void confirm(true)}
            >
              确认连接
            </button>
            <button disabled={busy} onClick={() => void confirm(false)}>
              拒绝
            </button>
          </div>
        ) : null}
        {error ? (
          <p role="alert" className="mt-2 text-xs text-destructive">
            {error}
          </p>
        ) : null}
      </div>
    </section>
  )
}
