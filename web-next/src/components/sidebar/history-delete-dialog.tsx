"use client"

import { toast } from "sonner"
import * as React from "react"
import { useTranslations } from "next-intl"
import { useWorkspace } from "@/components/workspace-context"
import { isApiError } from "@/lib/api/errors"
import { Input } from "@/components/ui/input"
import { Button } from "@/components/ui/button"
import {
  AlertDialog, AlertDialogCancel, AlertDialogContent, AlertDialogDescription,
  AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog"

type Props = {
  open: boolean
  onOpenChange: (open: boolean) => void
  id: string
  name: string
  project?: boolean
}

export function HistoryDeleteDialog({ open, onOpenChange, id, name, project = false }: Props) {
  const t = useTranslations("dashboard.historyDelete")
  const common = useTranslations("common")
  const { connectors = [], sessions = [], deleteProject, deleteSession, projectDeletionCount, abandonHistoryCleanup } = useWorkspace()
  const [count, setCount] = React.useState<number | null>(null)
  const [confirmation, setConfirmation] = React.useState("")
  const [pending, setPending] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)
  const [forceStop, setForceStop] = React.useState(false)
  const [cleanupFailed, setCleanupFailed] = React.useState(false)
  const [abandonConfirmed, setAbandonConfirmed] = React.useState(false)
  const [revision, setRevision] = React.useState(0)
  const submitting = React.useRef(false)
  const background = React.useRef(false)

  React.useEffect(() => {
    if (!open) return
    setForceStop(false)
    let cancelled = false
    setError(null)
    setCleanupFailed(false)
    setAbandonConfirmed(false)
    setCount(null)
    setConfirmation("")
    if (project) {
      void projectDeletionCount(id).then((value) => {
        if (!cancelled) setCount(value)
      }).catch(() => {
        if (!cancelled) setError(t("previewFailed"))
      })
    }
    return () => { cancelled = true }
  }, [open, id, project, projectDeletionCount, revision, t])

  const submit = async () => {
    if (submitting.current || (project && (count === null || confirmation !== name))) return
    const ownerId = sessions.find(row => row.id === id)?.connectorId
    const device = connectors.find(item => item.id === ownerId)
    if (!project && device?.status === "offline") {
      setError(`${device.name} 已离线，请启动该设备的 Connector，待设备在线后重试。`)
      return
    }
    background.current = false
    submitting.current = true
    setPending(true)
    setError(null)
    try {
      if (project) {
        if (!await deleteProject(id, count!)) return
      } else {
        const timer = window.setTimeout(() => {
          if (background.current) return
          background.current = true
          onOpenChange(false)
          toast.info("设备清理仍在进行，结果将在后台通知", { id: `deleting-${id}` })
        }, 5000)
        try { await (forceStop ? deleteSession(id, true) : deleteSession(id)) } finally { window.clearTimeout(timer) }
        if (background.current) toast.success("会话已删除", { id: `deleting-${id}` })
      }
      if (!background.current) onOpenChange(false)
    } catch (cause) {
      if (background.current) {
        toast.error(isApiError(cause) && cause.status !== 0 && cause.detail || "删除未确认，请核对设备和清理任务后重试", { id: `deleting-${id}` })
        return
      }
      setCleanupFailed(isApiError(cause) && ["device_cleanup_incomplete", "deletion_cleanup_failed"].includes(cause.code ?? ""))
      if (isApiError(cause) && cause.code === "session_running") {
        const payload = cause.payload as { detail?: { sessionIds?: unknown } } | undefined
        const ids = payload?.detail?.sessionIds
        const blocked = Array.isArray(ids) ? ids.filter((value): value is string => typeof value === "string").join(", ") : ""
        setError(t("running") + (blocked ? ` (${blocked})` : ""))
      } else if (isApiError(cause) && cause.code === "deletion_count_changed") {
        setCount(null)
        setConfirmation("")
        setError(t("countChanged"))
      } else if (isApiError(cause) && ["device_cleanup_incomplete", "deletion_cleanup_failed"].includes(cause.code ?? "")) {
        setError(cause.detail || t("failed"))
      } else {
        setError(isApiError(cause) && cause.status === 0
          ? "请求超时或连接中断，删除结果未确认，请刷新核对或重试"
          : isApiError(cause) && cause.detail || t("failed"))
      }
    } finally {
      submitting.current = false
      setPending(false)
    }
  }

  const abandon = async () => {
    if (submitting.current) return
    if (!abandonConfirmed) { setAbandonConfirmed(true); return }
    submitting.current = true
    setPending(true)
    try {
      await abandonHistoryCleanup(id, project)
      onOpenChange(false)
    } catch { setError(t("abandonFailed")) }
    finally { submitting.current = false; setPending(false) }
  }

  return (
    <AlertDialog open={open} onOpenChange={(value) => { if (!pending) onOpenChange(value) }}>
      <AlertDialogContent className="flex max-h-[90dvh] flex-col overflow-y-auto">
        <AlertDialogHeader className="min-h-0 shrink overflow-y-auto [overflow-wrap:anywhere]">
          <AlertDialogTitle>{project ? t("projectTitle") : t("sessionTitle")}</AlertDialogTitle>
          <AlertDialogDescription>
            {project ? (count === null ? t("loading") : t("projectDescription", { name, count })) : t("sessionDescription", { name: name.length > 120 ? Array.from(name).slice(0, 120).join("") + "…" : name })}
          </AlertDialogDescription>
        </AlertDialogHeader>
        {project && <Input
          aria-label={t("confirmName")}
          placeholder={name}
          value={confirmation}
          onChange={(event) => setConfirmation(event.currentTarget.value)}
          disabled={pending || count === null}
          autoComplete="off"
        />}
        {!project && <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" disabled={pending} checked={forceStop} onChange={event => setForceStop(event.target.checked)} />
          强制终止并删除卡住的会话（设备未确认停止时保留数据）
        </label>}
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
        {abandonConfirmed && <p role="alert" className="text-sm text-destructive">{t("abandonWarning")}</p>}
        <AlertDialogFooter className="shrink-0 flex-wrap">
          {cleanupFailed && <Button variant="outline" disabled={pending} onClick={() => void abandon()}>{t(abandonConfirmed ? "abandonConfirm" : "abandon")}</Button>}
          {pending && !project ? (
            <Button variant="outline" onClick={() => { background.current = true; onOpenChange(false) }}>后台继续</Button>
          ) : <AlertDialogCancel disabled={pending}>{common("cancel")}</AlertDialogCancel>}
          {project && count === null && error && <Button variant="outline" onClick={() => setRevision((value) => value + 1)}>{t("reload")}</Button>}
          <Button variant="destructive" onClick={() => void submit()} disabled={pending || (project && (count === null || confirmation !== name))}>
            {pending ? t("deleting") : forceStop && !project ? "确认终止并删除" : t("confirm")}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
