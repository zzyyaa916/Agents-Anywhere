"use client"

import * as React from "react"
import { apiClient } from "@/lib/api"
import { useWorkspace } from "@/components/workspace-context"

type Card = { sessionId: string | null; id: string; kind: string; title: string; project: string; runtimes: string[]; lastActivityAt: string | null }
type Board = { projects: Record<string, string>; runtimes: string[]; columns: { state: string; label: string; sessions: number; groups: number; cards: Card[] }[] }

export function TaskBoard({ token, close }: { token: string; close: () => void }) {
  const { openSession } = useWorkspace()
  const [project, setProject] = React.useState("*")
  const [runtime, setRuntime] = React.useState("*")
  const [board, setBoard] = React.useState<Board>()
  const [error, setError] = React.useState("")
  React.useEffect(() => {
    let active = true
    let timer: ReturnType<typeof setTimeout>
    async function read() {
      try {
        const query = { ...(project === "*" ? {} : { projectId: project }), ...(runtime === "*" ? {} : { runtimeId: runtime }) }
        const result = await apiClient.get<Board>("/task-groups/board", { token, query })
        if (active) { setBoard(result); setError("") }
      } catch (e) { if (active) setError(String(e)) }
      if (active) timer = setTimeout(read, 5000)
    }
    setBoard(undefined)
    void read()
    return () => { active = false; clearTimeout(timer) }
  }, [token, project, runtime])
  return <section className="min-w-0 flex-1 overflow-auto p-4">
    <button onClick={close}>返回</button><h1 className="my-3 text-xl">任务看板</h1>
    <label>项目 <select value={project} onChange={e => setProject(e.target.value)}><option value="*">全部</option>
      {Object.entries(board?.projects ?? {}).map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label>
    <label className="ml-4">运行时 <select value={runtime} onChange={e => setRuntime(e.target.value)}><option value="*">全部</option>
      {board?.runtimes.map(id => <option key={id}>{id}</option>)}</select></label>
    {error && <p role="alert">{error}</p>}
    <div className="mt-4 flex gap-3 overflow-x-auto">{board?.columns.map(column =>
      <section key={column.state} className="w-60 shrink-0 rounded border p-2">
        <h2>{column.label}（{column.sessions} 会话 · {column.groups} 组）</h2>
        {column.cards.map(card => <article key={card.kind + card.id} className="mt-2 rounded border p-2">
          {card.sessionId ? <button className="text-left underline" onClick={() => openSession(card.sessionId!)}>{card.title}</button> : card.title}
          <p className="text-xs">{card.project} · {card.runtimes.join(", ")} · {card.lastActivityAt ?? "—"}</p>
        </article>)}
      </section>)}</div>
  </section>
}
