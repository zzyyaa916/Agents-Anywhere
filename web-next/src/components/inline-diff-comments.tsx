"use client"

import * as React from "react"
import { Button } from "@/components/ui/button"
import { inlineCommentsApi, sendInlineBatch, type DiffAnchor, type InlineComment, type InlineRequest, type InlineView } from "@/features/inline-comments/api"

export function InlineDiffComments({ token, sessionId, initiallyOpen = false }: { token: string; sessionId: string; initiallyOpen?: boolean }) {
  const [open, setOpen] = React.useState(initiallyOpen)
  const [view, setView] = React.useState<InlineView | null>(null)
  const [anchor, setAnchor] = React.useState<DiffAnchor | null>(null)
  const [body, setBody] = React.useState("")
  const [drafts, setDrafts] = React.useState<InlineComment[]>([])
  const [attempt, setAttempt] = React.useState<InlineRequest | null>(null)
  const [busy, setBusy] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)
  const load = React.useCallback(async () => {
    try { setView(await inlineCommentsApi.view(token, sessionId)); setError(null) }
    catch (error) { setError(error instanceof Error ? error.message : "加载评论失败") }
  }, [token, sessionId])
  React.useEffect(() => {
    if (!open) return
    let active = true
    let timer: ReturnType<typeof setTimeout> | undefined
    const refresh = async () => {
      try { const next = await inlineCommentsApi.view(token, sessionId); if (active) setView(next) }
      catch (error) { if (active) setError(error instanceof Error ? error.message : "加载评论失败") }
      finally { if (active) timer = setTimeout(() => void refresh(), 5000) }
    }
    void refresh()
    return () => { active = false; clearTimeout(timer) }
  }, [open, token, sessionId])
  const send = async (request: InlineRequest) => {
    setBusy(true); setAttempt(request); setError(null)
    try {
      const result = await sendInlineBatch(token, sessionId, request)
      if (result.status !== "sent") { setError(result.message); return }
      setDrafts(previous => previous.filter(comment => !request.comments.some(sent => sent.id === comment.id)))
      setAttempt(null)
      await load()
    } catch (error) { setError(error instanceof Error ? error.message : "投递失败，请核对本批后重试") }
    finally { setBusy(false) }
  }
  return <section className="shrink-0 border-b p-2 text-sm" aria-label="Diff 行内评论">
    <Button size="sm" variant="ghost" onClick={() => setOpen(!open)} aria-expanded={open}>查看 diff / 行内评论</Button>
    {open && <div className="max-h-[45dvh] space-y-2 overflow-auto">
      {error && <p role="alert">{error}</p>}
      {!view ? <p>加载中…</p> : <>
        {!view.available && <p>{view.reason || "没有可评论的文本差异"}</p>}
        {!view.deliveryAvailable && <p>发送不可用：需先集成审核闭环回送入口，且会话可写。</p>}
        {view.diff.files.map(file => <details key={file.path} open><summary>{file.path}</summary>
          <div className="overflow-x-auto font-mono text-xs">{file.rows.map((row, index) => row.anchor ?
            <button type="button" className="block min-w-full whitespace-pre text-left hover:bg-muted" key={index}
              disabled={!view.available || busy || !!attempt} aria-label={`评论 ${row.anchor.path} ${row.anchor.side}:${row.anchor.line}`}
              onClick={() => setAnchor(row.anchor)}>{row.anchor.side}:{row.anchor.line} {row.text} · 评论</button>
            : <pre key={index}>{row.text}</pre>)}</div>
        </details>)}
        {anchor && <div><p>{anchor.path} · {anchor.side}:{anchor.line}</p><pre className="whitespace-pre-wrap">{anchor.originalLine}</pre>
          <textarea aria-label="评论正文" className="w-full rounded border p-2" maxLength={2000} value={body} onChange={event => setBody(event.target.value)} disabled={busy || !!attempt} />
          <Button size="sm" disabled={!body.trim() || busy || !!attempt || drafts.length >= 20} onClick={() => {
            setDrafts([...drafts, { id: crypto.randomUUID(), anchor, body }]); setAnchor(null); setBody("")
          }}>加入待发送</Button>
        </div>}
        {drafts.map(comment => <div className="rounded border p-2" key={comment.id}><p>{comment.anchor.path}:{comment.anchor.line} · {comment.body}</p>
          <Button size="sm" disabled={busy || !!attempt || !view.deliveryAvailable} onClick={() => void send({ operationId: crypto.randomUUID(), comments: [comment] })}>发送此条</Button>
          <Button size="sm" variant="ghost" disabled={busy || !!attempt} onClick={() => setDrafts(drafts.filter(item => item.id !== comment.id))}>移除</Button>
        </div>)}
        <Button size="sm" disabled={!drafts.length || busy || !!attempt || !view.deliveryAvailable} onClick={() => void send({ operationId: crypto.randomUUID(), comments: drafts })}>一次发回（{drafts.length}）</Button>
        {attempt && <Button size="sm" disabled={busy || !view.deliveryAvailable} onClick={() => void send(attempt)}>核对并重试本批</Button>}
        {view.batches.map(batch => <div className="rounded border p-2" key={batch.operationId}>
          {batch.comments.map(comment => <p key={comment.id}>{comment.anchor.path}:{comment.anchor.line} · {comment.expired ? "已过期 · " : ""}{comment.body} · {batch.status === "responded" ? "已回应" : "待处理"}<br />原行内容是 {comment.anchor.originalLine}</p>)}
          <p>投递：{batch.receipt ?? "prepared"}{batch.responseItemId && ` · 回应 ${batch.responseItemId}`}</p>
          {batch.receipt !== "sent" && <Button size="sm" disabled={busy || !view.deliveryAvailable} onClick={async () => {
            setBusy(true)
            try { const result = await inlineCommentsApi.send(token, sessionId, batch.feedback); if (result.status !== "sent") setError(result.message); await load() }
            catch (error) { setError(String(error)) } finally { setBusy(false) }
          }}>核对本批回执 / 重试</Button>}
        </div>)}
      </>}
    </div>}
  </section>
}
