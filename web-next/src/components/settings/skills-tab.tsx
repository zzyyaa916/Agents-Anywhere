"use client"

import * as React from "react"
import { toast } from "sonner"

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Switch } from "@/components/ui/switch"
import { Textarea } from "@/components/ui/textarea"
import { apiClient } from "@/lib/api"
import type { DeviceRuntimeListResponse, DeviceRuntimeView } from "@/features/dashboard/types"

type ConnectorView = { id: string; name: string; status: string }
import {
  shortSource,
  skillErrorText,
  type InstallResponse,
  type InstalledSkill,
  type ResolveResponse,
  type SkillCandidate,
  type SkillListResponse,
} from "@/features/skills/model"

const enc = encodeURIComponent

/** 设置 → 技能管理。技能装在「设备 + AI」上，先选目标再管理。 */
export function SkillsTab({ token, connectors }: { token: string; connectors: ConnectorView[] }) {
  const online = connectors.filter((c) => c.status === "online")
  const [connectorId, setConnectorId] = React.useState(online[0]?.id ?? connectors[0]?.id ?? "")
  const [runtimes, setRuntimes] = React.useState<DeviceRuntimeView[]>([])
  const [runtimeId, setRuntimeId] = React.useState("")
  const [skills, setSkills] = React.useState<InstalledSkill[] | null>(null)
  const [listError, setListError] = React.useState<string | null>(null)
  const [recs, setRecs] = React.useState<SkillCandidate[] | null>(null)
  const [text, setText] = React.useState("")
  const [resolved, setResolved] = React.useState<ResolveResponse | null>(null)
  const [choices, setChoices] = React.useState<SkillCandidate[] | null>(null)
  const [busy, setBusy] = React.useState<string | null>(null)
  const [toDelete, setToDelete] = React.useState<InstalledSkill | null>(null)

  React.useEffect(() => {
    if (!token || !connectorId) return
    let alive = true
    apiClient
      .get<DeviceRuntimeListResponse>(`/connectors/${enc(connectorId)}/runtimes`, { token })
      .then((data) => {
        if (!alive) return
        const usable = (data.runtimes ?? []).filter((r) => r.present !== false)
        setRuntimes(usable)
        setRuntimeId((current) => (usable.some((r) => r.runtimeId === current) ? current : usable[0]?.runtimeId ?? ""))
      })
      .catch(() => { if (alive) { setRuntimes([]); setRuntimeId("") } })
    return () => { alive = false }
  }, [token, connectorId])

  const target = `connectorId=${enc(connectorId)}&runtimeId=${enc(runtimeId)}`

  const loadSkills = React.useCallback(async () => {
    if (!token || !connectorId || !runtimeId) { setSkills(null); return }
    try {
      const data = await apiClient.get<SkillListResponse>(`/skills?${target}`, { token })
      setSkills(Array.isArray(data.skills) ? data.skills : [])
      setListError(null)
    } catch (error) {
      setSkills(null)
      setListError(skillErrorText(error))
    }
  }, [token, connectorId, runtimeId, target])

  const loadRecs = React.useCallback(async () => {
    if (!token || !connectorId || !runtimeId) { setRecs(null); return }
    try {
      const data = await apiClient.get<{ recommendations: SkillCandidate[] }>(`/skills/recommendations?${target}`, { token })
      setRecs(Array.isArray(data.recommendations) ? data.recommendations : [])
    } catch {
      setRecs([])
    }
  }, [token, connectorId, runtimeId, target])

  React.useEffect(() => { void loadSkills(); void loadRecs() }, [loadSkills, loadRecs])

  const resolve = async () => {
    const value = text.trim()
    if (!value) return
    setChoices(null)
    try {
      setResolved(await apiClient.post<ResolveResponse>("/skills/resolve", { text: value }, { token }))
    } catch (error) {
      toast.error(skillErrorText(error))
    }
  }

  const install = async (candidate: SkillCandidate) => {
    if (busy) return
    setBusy(candidate.name)
    try {
      const result = await apiClient.post<InstallResponse>(
        "/skills/install",
        {
          connectorId,
          runtimeId,
          source: candidate.source,
          ...(candidate.skill ? { skill: candidate.skill } : {}),
          ...(candidate.ref ? { ref: candidate.ref } : {}),
          ...(candidate.directory ? { directory: candidate.directory } : {}),
        },
        { token },
      )
      if (result.status === "selection_required") {
        setChoices(result.candidates.map((c) => ({ ...c, source: c.source || candidate.source })))
        toast.message("这个仓库里有多个技能，请选择要装哪一个")
      } else {
        toast.success(`已安装 /${result.skill?.name ?? candidate.name}`)
        setResolved(null)
        setChoices(null)
        setText("")
        await Promise.all([loadSkills(), loadRecs()])
      }
    } catch (error) {
      toast.error(skillErrorText(error))
    } finally {
      setBusy(null)
    }
  }

  const setDefault = async (skill: InstalledSkill, isDefault: boolean) => {
    setSkills((list) => list?.map((s) => (s.name === skill.name ? { ...s, isDefault } : s)) ?? list)
    try {
      await apiClient.patch(`/skills/${enc(skill.name)}`, { connectorId, runtimeId, isDefault }, { token })
      toast.success(isDefault ? `/${skill.name} 已设为默认开启，新会话自动带上` : `/${skill.name} 不再默认开启`)
    } catch (error) {
      setSkills((list) => list?.map((s) => (s.name === skill.name ? { ...s, isDefault: !isDefault } : s)) ?? list)
      toast.error(skillErrorText(error))
    }
  }

  const remove = async (skill: InstalledSkill) => {
    setBusy(skill.name)
    try {
      await apiClient.delete(`/skills/${enc(skill.name)}?${target}`, { token })
      toast.success(`已删除 /${skill.name}，会话里也不再显示`)
      await Promise.all([loadSkills(), loadRecs()])
    } catch (error) {
      toast.error(skillErrorText(error))
    } finally {
      setBusy(null)
    }
  }

  const installedNames = new Set((skills ?? []).map((s) => s.name))
  const candidateRows = choices ?? resolved?.candidates ?? []

  return (
    <div className="max-w-2xl space-y-6 text-sm">
      <p className="text-muted-foreground">技能装在设备上的某个 AI 里，这台设备上这个 AI 的所有会话，「/」列表和「＋」菜单都会同步。</p>

      <div className="flex flex-wrap gap-2">
        <select aria-label="设备" className="h-9 rounded-lg border bg-background px-2" value={connectorId} onChange={(e) => setConnectorId(e.target.value)}>
          {connectors.map((c) => <option key={c.id} value={c.id}>{c.name}{c.status === "online" ? "" : "（离线）"}</option>)}
        </select>
        <select aria-label="AI" className="h-9 rounded-lg border bg-background px-2" value={runtimeId} onChange={(e) => setRuntimeId(e.target.value)} disabled={!runtimes.length}>
          {runtimes.length ? runtimes.map((r) => <option key={r.runtimeId} value={r.runtimeId}>{r.displayName}</option>) : <option value="">没有可用的 AI</option>}
        </select>
      </div>

      <section aria-label="安装新技能" className="space-y-2">
        <h3 className="text-[15px] font-semibold">安装新技能</h3>
        <Textarea
          aria-label="技能来源"
          rows={3}
          value={text}
          onChange={(e) => { setText(e.target.value); setResolved(null); setChoices(null) }}
          placeholder={"粘贴以下任意一种：\n· GitHub 地址，如 github.com/owner/repo/tree/main/skills/xxx\n· owner/repo 或 owner/repo@skill\n· 从 skillmp 复制的安装说明（整段粘贴即可）"}
        />
        <div className="flex justify-end"><Button size="sm" onClick={() => void resolve()} disabled={!text.trim() || !runtimeId}>识别</Button></div>
        {resolved && !choices && resolved.kind === "none" ? (
          <p className="text-xs text-destructive">没识别出技能：里面没有 GitHub 地址或 owner/repo。只写一个词的搜索在下面「搜索 skillmp」。</p>
        ) : null}
        {candidateRows.length ? (
          <div className="rounded-xl border bg-card">
            <div className="px-3 pt-2 text-xs text-muted-foreground">{choices ? "这个仓库里有多个技能，选一个" : "识别到"}</div>
            {candidateRows.map((c) => (
              <div key={`${c.source}|${c.directory ?? ""}|${c.name}`} className="flex items-center gap-3 border-b px-3 py-2.5 last:border-b-0">
                <div className="min-w-0 flex-1">
                  <code className="text-[13px]">/{c.name}</code>
                  <div className="truncate text-xs text-muted-foreground">{shortSource(c.source)}{c.directory ? `/${c.directory}` : ""}</div>
                </div>
                <Button size="sm" disabled={busy !== null || installedNames.has(c.name)} onClick={() => void install(c)}>
                  {installedNames.has(c.name) ? "已安装" : busy === c.name ? "安装中…" : "确认安装"}
                </Button>
              </div>
            ))}
            <div className="px-3 pb-2 pt-1 text-xs text-muted-foreground">只会下载技能文件，不会执行说明里的其他命令</div>
          </div>
        ) : null}
      </section>

      <section aria-label="搜索 skillmp" className="space-y-2">
        <h3 className="flex items-center gap-2 text-[15px] font-semibold">搜索 skillmp <BackendPending /></h3>
        <Input aria-label="搜索 skillmp" disabled placeholder="输入关键词搜索 skillmp 上的技能" />
      </section>

      <section aria-label="推荐" className="space-y-2">
        <h3 className="text-[15px] font-semibold">按你的项目和使用习惯推荐</h3>
        {recs === null ? null : recs.length === 0 ? (
          <p className="text-xs text-muted-foreground">暂时没有能说清理由的推荐</p>
        ) : (
          <div className="rounded-xl border bg-card">
            {recs.map((c) => (
              <div key={`${c.source}|${c.name}`} className="flex items-center gap-3 border-b px-3 py-2.5 last:border-b-0">
                <div className="min-w-0 flex-1">
                  <code className="text-[13px]">/{c.name}</code>
                  {c.description ? <div className="text-xs text-muted-foreground">{c.description}</div> : null}
                  {c.reason ? <div className="text-xs text-blue-600">{c.reason.startsWith("推荐理由") ? c.reason : `推荐理由：${c.reason}`}</div> : null}
                </div>
                <Button size="sm" variant="outline" disabled={busy !== null} onClick={() => void install(c)}>{busy === c.name ? "安装中…" : "安装"}</Button>
              </div>
            ))}
          </div>
        )}
        <div className="flex items-center gap-2 text-xs text-muted-foreground">skillmp 热门（按 stars） <BackendPending /></div>
      </section>

      <section aria-label="已安装技能" className="space-y-2">
        <h3 className="text-[15px] font-semibold">已安装{skills ? ` · ${skills.length} 个` : ""}</h3>
        {listError ? <p className="text-xs text-destructive">{listError}</p> : null}
        {skills && skills.length === 0 ? <p className="text-xs text-muted-foreground">还没有安装技能</p> : null}
        {skills && skills.length ? (
          <div className="rounded-xl border bg-card">
            {skills.map((s) => (
              <div key={s.name} className="flex items-center gap-3 border-b px-3 py-2.5 last:border-b-0">
                <div className="min-w-0 flex-1">
                  <code className="text-[13px]">/{s.name}</code>
                  {s.description ? <div className="truncate text-xs text-muted-foreground">{s.description}</div> : null}
                  <div className="text-xs text-muted-foreground">{shortSource(s.source)}</div>
                </div>
                <span className="text-xs text-muted-foreground">默认开启</span>
                <Switch aria-label={`/${s.name} 默认开启`} checked={s.isDefault} onCheckedChange={(v) => void setDefault(s, v)} />
                {s.canDelete === false ? (
                  <span className="w-12 text-center text-xs text-muted-foreground" title="系统自带，不能删除">自带</span>
                ) : (
                  <Button size="sm" variant="outline" className="text-destructive" disabled={busy !== null} onClick={() => setToDelete(s)}>
                    {busy === s.name ? "删除中…" : "删除"}
                  </Button>
                )}
              </div>
            ))}
          </div>
        ) : null}
      </section>

      <AlertDialog open={toDelete !== null} onOpenChange={(open) => { if (!open) setToDelete(null) }}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>删除技能 /{toDelete?.name}？</AlertDialogTitle>
            <AlertDialogDescription>会从设备上卸载，所有会话里都不能再用它，默认开启也会一起取消。</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>取消</AlertDialogCancel>
            <AlertDialogAction variant="destructive" onClick={() => { const s = toDelete; setToDelete(null); if (s) void remove(s) }}>删除</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}

function BackendPending() {
  return <span className="rounded-full bg-muted px-2 py-0.5 text-xs font-normal text-muted-foreground">后端接入中</span>
}
