"use client"
import * as React from "react"
import {Button} from "@/components/ui/button"
import {Input} from "@/components/ui/input"
import {Dialog,DialogContent,DialogHeader,DialogTitle,DialogDescription,DialogFooter} from "@/components/ui/dialog"
import {reviewApi,type ReviewState} from "@/features/review-loop/api"

export function ReviewLoopControls({token,sessionId}:{token:string;sessionId:string}) {
 const [data,setData]=React.useState<ReviewState|null>(null),[command,setCommand]=React.useState(""),[reviewer,setReviewer]=React.useState(""),[rounds,setRounds]=React.useState(3),[limit,setLimit]=React.useState(10),[timeout,setTimeoutValue]=React.useState(120),[decision,setDecision]=React.useState(""),[busy,setBusy]=React.useState(false),[error,setError]=React.useState(""),[restore,setRestore]=React.useState<string|null>(null)
 const ops=React.useRef(new Map<string,string>()),generation=React.useRef(0)
 const refresh=React.useCallback(async()=>{const g=generation.current;const value=await reviewApi.get(token,sessionId);if(g===generation.current)setData(value)},[token,sessionId])
 React.useEffect(()=>{++generation.current;ops.current.clear();setData(null);setError("");setBusy(false);setRestore(null);let cancelled=false;const poll=()=>{if(!cancelled)void refresh().catch(e=>{if(!cancelled)setError(e.message)})};poll();const timer=setInterval(poll,5000);return()=>{cancelled=true;++generation.current;clearInterval(timer)}},[refresh])
 async function run(key:string,fn:(op:string)=>Promise<unknown>){if(busy)return;const g=generation.current;setBusy(true);setError("");const op=ops.current.get(key)??crypto.randomUUID();ops.current.set(key,op);try{const result=await fn(op);if(g!==generation.current)return;if(!(result&&typeof result==="object"&&"status" in result&&result.status==="partial"))ops.current.delete(key);if(result&&typeof result==="object"&&"message" in result&&typeof result.message==="string")setError(result.message);await refresh()}catch(e){if(g===generation.current)setError(e instanceof Error?e.message:"审核操作失败，请核查后重试")}finally{if(g===generation.current)setBusy(false)}}
 const loop=data?.loop,selected=data?.reviewers.find(row=>row.runtimeId===reviewer)
 const control=(action:string)=>void run(action,op=>reviewApi.control(token,sessionId,{operationId:op,action,...(action==="upgrade"?{reviewer:{runtime:(selected??data?.reviewers.find(r=>r.runtime!=="dsh"))?.runtime,runtimeId:(selected??data?.reviewers.find(r=>r.runtime!=="dsh"))?.runtimeId,selections:{}}}:{}),...(action==="decide"?{decision}:{})}))
 return <section className="rounded-lg border p-3 text-xs" aria-label="自动审核"><details><summary>自动审核 · {loop?.outcome==="pass"?"PASS（未合并）":data?.states[loop?.state??""]??"未开启"}</summary>
 <p>跨 AI 审核会实际执行测试并产生用量；PASS 永不自动合并。</p>
 <label>审核方<select aria-label="审核方" value={reviewer} onChange={e=>setReviewer(e.target.value)}><option value="">自动选择其他 AI</option>{data?.reviewers.map(row=><option key={row.runtimeId} value={row.runtimeId}>{row.label}</option>)}</select></label>
 {!loop?.enabled&&<><Input aria-label="受影响测试命令" placeholder="受影响测试命令（缓存及输出用临时目录）" value={command} onChange={e=>setCommand(e.target.value)}/>
 <label>测试超时秒<Input type="number" min={1} max={600} value={timeout} onChange={e=>setTimeoutValue(Number(e.target.value))}/></label>
 <label>审核轮数<Input type="number" min={1} max={10} value={rounds} onChange={e=>setRounds(Number(e.target.value))}/></label>
 <label>连续自动往返上限<Input type="number" min={1} max={10} value={limit} onChange={e=>setLimit(Number(e.target.value))}/></label>
 {(!loop||loop.outcome==="pass")&&<Button disabled={busy||!command.trim()} onClick={()=>void run("enable",op=>reviewApi.enable(token,sessionId,{operationId:op,tests:[{command,timeoutSeconds:timeout}],maxRounds:rounds,maxExchanges:limit,...(selected?{reviewer:{runtime:selected.runtime,runtimeId:selected.runtimeId,selections:{}}}:{})}))}>开启自动审核</Button>}</>}
 {loop&&<><p>连续完整轮数 {loop.segmentRounds??0} · 连续自动往返 {loop.exchanges} · 本周期轮次序号 {loop.round}</p>{loop.error&&<p>{loop.error}</p>}
 {loop.enabled?<Button disabled={busy} onClick={()=>control("stop")}>停止自动审核</Button>:loop.outcome!=="pass"&&<><p>{loop.question}</p><Input aria-label="争议裁决" value={decision} onChange={e=>setDecision(e.target.value)} placeholder="对合并后的一个争议问题作出裁决"/><Button disabled={busy||!decision.trim()} onClick={()=>control("decide")}>提交裁决并继续</Button>{loop.reviewer.runtime==="dsh"&&<Button disabled={busy||!(selected??data?.reviewers.find(r=>r.runtime!=="dsh"))||selected?.runtime==="dsh"} onClick={()=>control("upgrade")}>换更强一家继续</Button>}<Button disabled={busy} onClick={()=>control("resume")}>明确继续本次审核</Button></>}
 {loop.history.map(round=><article className="border-t py-2" key={round.round}><p>第 {round.round} 轮 · {round.report?.verdict} · {round.summary}</p>{round.report?.issues.map(issue=><p key={issue.id}>{issue.file}:{issue.line} · {issue.summary}<br/>{issue.evidence}<br/>{issue.reproduce}</p>)}<p>共识：{JSON.stringify(round.consensus)}</p><p>争议（不阻塞）：{JSON.stringify(round.disputes)}</p><Button disabled={busy} onClick={()=>setRestore(round.checkpointId)}>回退本轮文件</Button></article>)}</>}
 </details>{error&&<p role="status">{error}</p>}
 <Dialog open={!!restore} onOpenChange={open=>{if(!open)setRestore(null)}}><DialogContent><DialogHeader><DialogTitle>回退审核轮次文件</DialogTitle><DialogDescription>恢复文件、删除之后新增的非忽略文件；全部对话保留，并给 AI 发送系统提示。</DialogDescription></DialogHeader><DialogFooter><Button onClick={()=>setRestore(null)}>取消</Button><Button disabled={busy} onClick={()=>{const point=restore;if(point){setRestore(null);void run("restore:"+point,op=>reviewApi.restore(token,sessionId,point,op))}}}>确认回退</Button></DialogFooter></DialogContent></Dialog>
 </section>
}
