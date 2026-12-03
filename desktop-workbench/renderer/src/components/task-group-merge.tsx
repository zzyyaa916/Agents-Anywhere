"use client"

import * as React from "react"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from "@/components/ui/dialog"
import type { TaskGroup } from "@/features/task-groups/api"

export function TaskGroupMerge({ group, pending, onMerge, onOpenWinner }: { group: TaskGroup; pending: boolean; onMerge: () => void; onOpenWinner: () => void }) {
  const [confirm, setConfirm] = React.useState(false)
  if (group.base === "conversation") return <p className="text-xs text-muted-foreground">普通会话没有 Git 分支，无法合并。</p>
  if (group.selected === null) return null
  if (!group.baseBranch) return <p className="text-xs text-muted-foreground">未记录基线分支，请重新创建 Git 任务组。</p>
  const result = group.merge
  const completed = result?.status === "merged" && !result.cleanupPending
  return <div className="space-y-2 rounded-lg border p-3">
    <p className="break-all text-xs">胜出方案 {group.selected + 1} → {group.baseBranch}</p>
    {result && <><p role="status" className="break-all text-xs">{result.message}{result.commit ? ` · ${result.commit}` : ""}{result.mergedAt ? ` · ${result.mergedAt}` : ""}</p>
      {result.conflicts.map(path => <p key={path} className="break-all font-mono text-xs">{path}</p>)}
      {result.status === "conflict" && <Button variant="outline" onClick={onOpenWinner}>重开胜出会话</Button>}</>}
    <Button disabled={pending || completed} onClick={() => setConfirm(true)}>{completed ? "已合并" : result?.cleanupPending ? "重试落选清理" : "合并胜出方案"}</Button>
    <Dialog open={confirm} onOpenChange={setConfirm}><DialogContent><DialogHeader><DialogTitle>合并胜出方案</DialogTitle>
      <DialogDescription>将胜出方案合入 {group.baseBranch}。成功后删除全部落选工作区及分支（含未提交改动）；胜出工作区保留。正本不干净或发生冲突时停止，不自动 stash 或解决冲突。</DialogDescription></DialogHeader>
      <DialogFooter><Button variant="outline" onClick={() => setConfirm(false)}>取消</Button><Button disabled={pending} onClick={() => { setConfirm(false); onMerge() }}>确认合并并清理落选</Button></DialogFooter>
    </DialogContent></Dialog>
  </div>
}
