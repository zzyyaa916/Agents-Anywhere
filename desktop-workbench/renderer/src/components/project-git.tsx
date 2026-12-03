"use client"

import * as React from "react"
import { toast } from "sonner"
import { useAuth } from "@/components/auth/auth-context"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from "@/components/ui/dialog"
import { projectGitApi, type ProjectGitStatus, type ArchivePreview, type ArchivePurpose } from "@/features/dashboard/project-git"

export function useProjectGitConsent() {
  const [draft, setDraft] = React.useState<{ token: string; projectId: string; preview?: ArchivePreview } | null>(null)
  const [busy, setBusy] = React.useState(false)
  const [error, setError] = React.useState("")
  const pending = React.useRef<((ok: boolean) => void) | null>(null)
  React.useEffect(() => () => { pending.current?.(false) }, [])
  function close(ok: boolean) { pending.current?.(ok); pending.current = null; setDraft(null) }
  function show(token: string, projectId: string, preview?: ArchivePreview) {
    if (pending.current) throw new Error("请先完成当前 Git 确认")
    setError(""); setDraft({ token, projectId, preview })
    return new Promise<boolean>(resolve => { pending.current = resolve })
  }
  async function previewArchive(token: string, projectId: string, purpose: ArchivePurpose) {
    return show(token, projectId, await projectGitApi.preview(token, projectId, purpose))
  }
  async function prepare(token: string, projectId: string, multiple: boolean): Promise<boolean | null> {
    try {
      let state = await projectGitApi.status(token, projectId)
      if (state.enabled && ((state.kind === "folder" && state.eligible) || (state.managed && state.needsBaseline))) {
        const confirmed = await previewArchive(token, projectId, "baseline")
        if (!confirmed) return multiple
        state = await projectGitApi.status(token, projectId)
      }
      if (multiple && state.kind === "folder") return await show(token, projectId) ? true : null
      return false
    } catch (failure) {
      console.warn("Git preparation unavailable; continuing in ordinary mode", failure instanceof Error ? failure.name : "unknown")
      // Several AIs still need an explicit no-isolation confirmation when Git state is unknown.
      return multiple ? (await show(token, projectId) ? true : null) : false
    }
  }
  const dialog = <Dialog open={draft !== null} onOpenChange={open => { if (!open && !busy) close(false) }}>
    <DialogContent className="max-h-[85dvh] overflow-y-auto">
      <DialogHeader><DialogTitle>{draft?.preview ? (draft.preview.purpose === "baseline" ? "会话基线存档" : "用户验收存档") : "退回会话模式"}</DialogTitle>
        <DialogDescription>{draft?.preview ? "确认后仅存档以下文件。大文件和敏感类型默认排除；仍请检查清单。跳过将继续普通会话，多个 AI 无文件隔离。每轮回复不会自动提交。" : "普通文件夹将退回会话模式（无文件隔离），不会复制项目文件。是否继续？"}</DialogDescription></DialogHeader>
      {draft?.preview && <><ul className="max-h-80 overflow-y-auto break-all font-mono text-xs" aria-label="将被存档的文件">{draft.preview.files.map(file => <li key={file.path}>{file.status} {file.path} · {file.bytes} B</li>)}</ul>
        {!draft.preview.files.length && <p>没有文件变化。</p>}
        {draft.preview.excluded.length > 0 && <details><summary>排除 {draft.preview.excluded.length} 个敏感文件、大文件、忽略项或链接</summary><ul>{draft.preview.excluded.map(file => <li key={file}>{file}</li>)}</ul></details>}</>}
      {error && <p role="alert" className="text-destructive">{error}</p>}
      <DialogFooter><Button variant="outline" disabled={busy} onClick={() => close(false)}>{draft?.preview ? "跳过存档" : "取消"}</Button><Button disabled={busy} onClick={async () => {
        if (!draft) return
        setBusy(true); setError("")
        try { if (draft.preview) await projectGitApi.archive(draft.token, draft.projectId, draft.preview); close(true) }
        catch (failure) { toast.error(failure instanceof Error ? failure.message : "Git 存档未完成"); close(false) }
        finally { setBusy(false) }
      }}>{busy ? "正在存档…" : draft?.preview ? "确认清单并存档" : "确认继续"}</Button></DialogFooter>
    </DialogContent>
  </Dialog>
  return { prepare, previewArchive, dialog }
}

export function ProjectGitControls({ projectId }: { projectId: string }) {
  const { session } = useAuth()
  const token = session?.accessToken
  const [state, setState] = React.useState<ProjectGitStatus | null>(null)
  const [error, setError] = React.useState("")
  const [open, setOpen] = React.useState(false)
  const [busy, setBusy] = React.useState(false)
  const consent = useProjectGitConsent()
  React.useEffect(() => {
    let active = true
    setState(null); setError("")
    if (token) projectGitApi.status(token, projectId).then(value => { if (active) setState(value) }).catch(() => { if (active) setError("Git 状态不可用") })
    return () => { active = false }
  }, [token, projectId])
  async function run(action: () => Promise<unknown>) {
    setBusy(true); setError("")
    try { await action(); if (token) setState(await projectGitApi.status(token, projectId)) }
    catch (failure) { toast.error(failure instanceof Error ? failure.message : "Git 操作失败") }
    finally { setBusy(false) }
  }
  return <>
    <button type="button" className="px-2 text-[11px] text-muted-foreground hover:underline" onClick={event => { event.stopPropagation(); setOpen(true) }}>
      {state ? (state.kind === "repository" ? "Git 仓库" : "普通文件夹") + (state.needsBaseline ? " · 待确认基线" : "") : error || "检测 Git…"}
    </button>
    <Dialog open={open} onOpenChange={setOpen}><DialogContent><DialogHeader><DialogTitle>项目 Git</DialogTitle><DialogDescription>普通目录默认 Git 化；已有仓库遵循你的 Git 流程。总开关对这台设备的全部项目生效。</DialogDescription></DialogHeader>
      <p className="break-all text-sm">{state?.root}</p>
      {error && <p role="alert">{error}</p>}
      {token && <Button disabled={busy} variant="outline" onClick={() => run(async () => {})}>刷新状态</Button>}
      {token && state && <div className="flex flex-wrap gap-2">
        <Button disabled={busy} variant="outline" onClick={() => run(() => projectGitApi.settings(token, projectId, !state.enabled))}>{state.enabled ? "关闭默认 Git 化与存档" : "开启默认 Git 化与存档"}</Button>
        {state.kind === "folder" && <Button disabled={busy || !state.eligible || !state.enabled} onClick={() => { setOpen(false); void run(() => consent.previewArchive(token, projectId, "baseline")) }}>初始化为 Git 仓库</Button>}
        {state.kind === "folder" && !state.eligible && <p>同步盘、媒体或应用数据等受保护目录默认不开启。</p>}
        {state.managed && state.enabled && <><Button disabled={busy} onClick={() => { setOpen(false); void run(() => consent.previewArchive(token, projectId, "baseline")) }}>预览会话基线</Button>
          <Button disabled={busy} onClick={() => { setOpen(false); void run(() => consent.previewArchive(token, projectId, "accepted")) }}>用户验收并存档</Button></>}
      </div>}
    </DialogContent></Dialog>{consent.dialog}
  </>
}
