"use client";
import * as React from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from "@/components/ui/dialog";
import { SessionHeaderPanel } from "@/components/session/session-header-panel";
import { checkpointsApi, type Checkpoint, type CheckpointTarget } from "@/features/session-checkpoints/api";
export function SessionCheckpoints({ token, sessionId, idle, target, onFork }: {
    token: string;
    sessionId: string;
    idle: boolean;
    target: CheckpointTarget | null;
    onFork?: (id: string) => void;
}) {
    const [points, setPoints] = React.useState<Checkpoint[]>([]);
    const [name, setName] = React.useState("");
    const [names, setNames] = React.useState<Record<string, string>>({});
    const [busy, setBusy] = React.useState(false);
    const [message, setMessage] = React.useState("");
    const [open, setOpen] = React.useState(false);
    const [confirm, setConfirm] = React.useState<{
        action: "restore" | "fork" | "delete";
        point: Checkpoint;
    } | null>(null);
    const operations = React.useRef(new Map<string, string>());
    const generation = React.useRef(0);
    const reload = React.useCallback(async () => {
        const turn = generation.current;
        const result = await checkpointsApi.list(token, sessionId);
        if (turn === generation.current)
            setPoints(Array.isArray(result?.checkpoints) ? result.checkpoints : []);
    }, [token, sessionId]);
    React.useEffect(() => { ++generation.current; operations.current.clear(); setPoints([]); setNames({}); setBusy(false); setMessage(""); setConfirm(null); const turn = generation.current; void reload().catch(error => { if (turn === generation.current)
        setMessage(error.message); }); return () => { ++generation.current; }; }, [reload]);
    async function run(key: string, action: (operation: string, live: () => boolean) => Promise<boolean | void>) {
        if (busy)
            return;
        const turn = generation.current;
        setBusy(true);
        setMessage("");
        const operation = operations.current.get(key) ?? crypto.randomUUID();
        operations.current.set(key, operation);
        try {
            const done = await action(operation, () => turn === generation.current);
            if (turn !== generation.current)
                return;
            if (done !== false)
                operations.current.delete(key);
            await reload();
        }
        catch (error) {
            if (turn === generation.current)
                setMessage(error instanceof Error ? error.message : "检查点操作失败，请刷新后核查再重试");
        }
        finally {
            if (turn === generation.current)
                setBusy(false);
        }
    }
    return <section className="contents" aria-label="会话检查点">
   <button type="button" aria-label="检查点" title={`检查点 · ${points.length}`} data-slot="session-checkpoints-trigger" onClick={() => setOpen(true)}
     className="flex size-8 shrink-0 items-center justify-center rounded-lg text-muted-foreground hover:bg-secondary hover:text-foreground">
     <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M12 3v6M12 15v6"/></svg>
   </button>
   <SessionHeaderPanel open={open} onClose={() => setOpen(false)} title="检查点" side="right">
   <div className="space-y-2 text-xs">
    <p className="mb-3 text-xs leading-relaxed text-muted-foreground">AI 每完成一轮自动存一个快照。回退会把文件恢复到那一轮结束时的样子，对话记录保留。</p>
    <p className="mb-3 text-xs text-muted-foreground">上限：每点 64 MiB、每会话 256 MiB / 50 点；忽略文件不存档。</p>
    {!idle && <p className="mb-3 text-xs text-[#9a6a08]">请等待本轮结束后打点、回退或分叉。</p>}
    <div className="mb-3 flex gap-2"><Input aria-label="检查点名称" value={name} maxLength={120} placeholder="可选名称" className="h-[34px] rounded-lg border-[#d6d6cf] bg-card shadow-none" onChange={e => setName(e.target.value)}/>
      <Button size="sm" className="h-7 px-2.5 text-xs" disabled={busy || !idle} onClick={() => void run("create", async (op, live) => { await checkpointsApi.create(token, sessionId, op, name); if (live())
        setName(""); })}>打检查点</Button>
      <Button size="sm" variant="outline" className="h-7 px-2.5 text-xs" disabled={busy} onClick={() => void reload().catch(error => setMessage(error.message))}>刷新</Button></div>
    {points.map(point => <article key={point.id} className="mb-2 space-y-1 rounded-xl border border-border bg-card p-3">
      <div className="flex items-center gap-2">
        <b className="min-w-0 flex-1 truncate text-[13px] font-semibold">{point.name}</b>
        <span className="shrink-0 rounded-full bg-[#e9f6ef] px-2 py-0.5 text-[11px] text-[#17794a]">快照</span>
      </div>
      <p className="text-[11px] text-[#a8a8a0]">{point.createdAt} · {point.bytes} B · 时间线 {point.position?.orderSeq ?? "空"}</p>
      <Input aria-label={`检查点 ${point.id} 名称`} maxLength={120} value={names[point.id] ?? point.name} onChange={e => setNames({ ...names, [point.id]: e.target.value })} className="h-8 rounded-lg border-[#d6d6cf] bg-card shadow-none" />
      <div className="flex flex-wrap gap-2 pt-1"><Button size="sm" variant="outline" className="h-7 px-2.5 text-xs" disabled={busy || !(names[point.id] ?? point.name).trim()} onClick={() => void run(`rename:${point.id}`, async () => { await checkpointsApi.rename(token, sessionId, point.id, (names[point.id] ?? point.name).trim()); })}>改名</Button>
       <Button size="sm" variant="outline" className="h-7 px-2.5 text-xs" disabled={busy || !idle} onClick={() => setConfirm({ action: "restore", point })}>回退文件</Button>
       <Button size="sm" variant="outline" className="h-7 px-2.5 text-xs" disabled={busy || !idle || !target} onClick={() => setConfirm({ action: "fork", point })}>从此点分叉</Button>
       <Button size="sm" variant="outline" className="h-7 px-2.5 text-xs" disabled={busy || !idle} onClick={() => setConfirm({ action: "delete", point })}>删除检查点</Button></div>
    </article>)}
   </div>
   {message && <p role="status" className="break-all">{message}</p>}
   <Dialog open={confirm !== null} onOpenChange={open => { if (!open && !busy)
        setConfirm(null); }}><DialogContent showCloseButton={false} className="gap-4 rounded-[14px] p-5 sm:max-w-[420px]"><DialogHeader>
    <DialogTitle className="text-[15px] font-semibold">{confirm?.point.name}</DialogTitle><DialogDescription className="text-xs leading-relaxed text-muted-foreground">{confirm?.action === "restore" ? "将恢复检查点内的文件，删除之后新增的非忽略文件；全部对话保留。随后给 AI 发一条系统提示，启动一轮仅知悉、不修改文件的回复。" : confirm?.action === "fork" ? "使用当前 AI 从该点文件及该点之前的冻结上下文创建并启动独立会话，原会话不变。" : "只删除这个检查点，不删除会话和其他检查点。"}</DialogDescription></DialogHeader>
    <DialogFooter className="mt-[18px] gap-2"><Button variant="outline" className="h-8 px-[13px] text-[13px]" disabled={busy} onClick={() => setConfirm(null)}>取消</Button><Button className="h-8 bg-foreground px-[13px] text-[13px] text-background hover:bg-black" disabled={busy} onClick={() => {
            const pending = confirm;
            if (!pending)
                return;
            setConfirm(null);
            void run(`${pending.action}:${pending.point.id}`, async (op, live) => {
                if (pending.action === "restore") {
                    const result = await checkpointsApi.restore(token, sessionId, pending.point.id, op);
                    if (live())
                        setMessage(result.message);
                    return result.status === "complete";
                }
                if (pending.action === "delete") {
                    await checkpointsApi.delete(token, sessionId, pending.point.id);
                    return;
                }
                if (target) {
                    const group = await checkpointsApi.fork(token, sessionId, pending.point.id, op, target);
                    const candidate = group.candidates[0];
                    if (!live())
                        return false;
                    if (candidate?.phase === "sent" && candidate.sessionId) {
                        setMessage("已创建独立会话 " + candidate.sessionId);
                        onFork?.(candidate.sessionId);
                    }
                    else {
                        setMessage("分叉投递待确认，请在任务组中核查，勿重复启动");
                        return false;
                    }
                }
            });
        }}>确认</Button></DialogFooter>
   </DialogContent></Dialog>
   </SessionHeaderPanel>
 </section>;
}
