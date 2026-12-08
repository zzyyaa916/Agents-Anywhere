"use client"

import * as React from "react"
import { FolderLock, Plus, X } from "lucide-react"
import { useTranslations } from "next-intl"

import { Button } from "@/components/ui/button"
import { dashboardApi, type FileGrant, type FileGrantList } from "@/features/dashboard/api"
import { ApiError } from "@/lib/api/errors"
import "./runtime-panel.css"

/**
 * A-12: shows which directories the file panel may access for this session,
 * and lets the user explicitly grant the working directory or another
 * directory, or revoke a grant. Nothing here is ever triggered by file
 * content, Markdown links or AI output; only these buttons create grants.
 */
export function FileAccessGrants({ token, sessionId, onChanged }: {
  token: string | null
  sessionId: string | null
  onChanged?: () => void
}) {
  const t = useTranslations("dashboard.panels.files.access")
  const [state, setState] = React.useState<FileGrantList | null>(null)
  const [adding, setAdding] = React.useState(false)
  const [draft, setDraft] = React.useState("")
  const [error, setError] = React.useState<string | null>(null)
  const [pendingBroad, setPendingBroad] = React.useState<{ kind: "workdir" | "extra"; root: string } | null>(null)

  const load = React.useCallback(async () => {
    if (!token || !sessionId) return
    try {
      setState(await dashboardApi.listFileGrants(token, sessionId))
    } catch {
      setState(null)
    }
  }, [sessionId, token])

  React.useEffect(() => {
    void load()
  }, [load])

  if (!token || !sessionId || !state) return null

  const grant = async (kind: "workdir" | "extra", root: string, confirmBroad = false) => {
    setError(null)
    try {
      await dashboardApi.createFileGrant(token, sessionId, { kind, root, confirmBroad })
      setPendingBroad(null)
      setAdding(false)
      setDraft("")
      await load()
      onChanged?.()
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 428) {
        setPendingBroad({ kind, root })
        return
      }
      setError(cause instanceof ApiError ? cause.detail : t("failed"))
    }
  }

  const revoke = async (item: FileGrant) => {
    setError(null)
    try {
      await dashboardApi.revokeFileGrant(token, sessionId, item.id)
      await load()
      onChanged?.()
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.detail : t("failed"))
    }
  }

  return (
    <div className="aa-fs-access" data-slot="file-access-grants">
      <div className="aa-fs-access-head">
        <FolderLock className="size-3.5" aria-hidden />
        <span>{t("title")}</span>
        <Button className="aa-rt-iconbtn ml-auto" variant="ghost" size="icon-sm" type="button"
          title={t("add")} aria-label={t("add")} onClick={() => setAdding((v) => !v)}>
          <Plus className="size-3.5" />
        </Button>
      </div>
      {!state.workdirAuthorized && state.sessionCwd ? (
        <div className="aa-fs-access-row" data-slot="file-access-workdir-missing">
          <span className="min-w-0 flex-1 truncate" title={state.sessionCwd}>{t("workdirMissing", { path: state.sessionCwd })}</span>
          <Button size="sm" variant="outline" type="button" onClick={() => void grant("workdir", state.sessionCwd!)}>
            {t("authorizeWorkdir")}
          </Button>
        </div>
      ) : null}
      {!state.sessionCwd && !state.grants.length ? (
        <div className="aa-fs-access-row text-muted-foreground">{t("noWorkdir")}</div>
      ) : null}
      {state.grants.map((item) => (
        <div key={item.id} className="aa-fs-access-row" data-slot="file-access-grant">
          <span className="min-w-0 flex-1 truncate" title={item.root}>
            {item.kind === "workdir" ? t("workdirLabel") : t("extraLabel")} · {item.root}
          </span>
          <Button className="aa-rt-iconbtn" variant="ghost" size="icon-sm" type="button"
            title={t("revoke")} aria-label={t("revoke")} onClick={() => void revoke(item)}>
            <X className="size-3.5" />
          </Button>
        </div>
      ))}
      {adding ? (
        <form className="aa-fs-access-row" onSubmit={(event) => {
          event.preventDefault()
          if (draft.trim()) void grant("extra", draft.trim())
        }}>
          <input className="aa-fs-access-input min-w-0 flex-1" value={draft} autoFocus
            placeholder={t("placeholder")} aria-label={t("placeholder")} onChange={(e) => setDraft(e.target.value)} />
          <Button size="sm" type="submit" disabled={!draft.trim()}>{t("confirm")}</Button>
        </form>
      ) : null}
      {pendingBroad ? (
        <div className="aa-fs-access-warning" role="alertdialog" data-slot="file-access-broad">
          <p>{t("broadWarning", { path: pendingBroad.root })}</p>
          <div className="flex gap-2">
            <Button size="sm" variant="destructive" type="button"
              onClick={() => void grant(pendingBroad.kind, pendingBroad.root, true)}>{t("broadConfirm")}</Button>
            <Button size="sm" variant="outline" type="button" onClick={() => setPendingBroad(null)}>{t("cancel")}</Button>
          </div>
        </div>
      ) : null}
      {error ? <div className="aa-fs-access-error" role="alert">{error}</div> : null}
    </div>
  )
}
