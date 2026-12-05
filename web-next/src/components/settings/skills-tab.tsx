"use client"

import * as React from "react"
import { useTranslations } from "next-intl"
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
import { publishSkillChange } from "@/features/skills/changes"
import { apiClient } from "@/lib/api"
import type { DeviceRuntimeListResponse, DeviceRuntimeView } from "@/features/dashboard/types"

type ConnectorView = { id: string; name: string; status: string }
import {
  selectionCandidate,
  shortSource,
  skillErrorKey,
  type InstallResponse,
  type InstalledSkill,
  type ResolveResponse,
  type SkillCandidate,
  type SkillListResponse,
} from "@/features/skills/model"

const enc = encodeURIComponent

/** 设置 → 技能管理。技能装在「设备 + AI」上，先选目标再管理。 */
export function SkillsTab({
  token,
  connectors,
  projectId,
}: {
  token: string
  connectors: ConnectorView[]
  /** 有项目上下文时传给推荐接口；没有就让它走通用推荐。 */
  projectId?: string | null
}) {
  const t = useTranslations("pages.settings.skills")
  const errorText = React.useCallback((error: unknown) => {
    const key = skillErrorKey(error)
    return key ? t(`errors.${key}`) : t("errors.generic")
  }, [t])
  // Settings may mount before the workspace inventory is ready; keep a local copy
  // and fetch it directly so the device picker is never blank.
  const [deviceList, setDeviceList] = React.useState<ConnectorView[]>(connectors)
  React.useEffect(() => {
    if (connectors.length) { setDeviceList(connectors); return }
    if (!token) return
    let alive = true
    apiClient
      .get<{ connectors: ConnectorView[] }>("/connectors", { token })
      .then((data) => { if (alive && Array.isArray(data.connectors)) setDeviceList(data.connectors) })
      .catch(() => undefined)
    return () => { alive = false }
  }, [connectors, token])
  const online = deviceList.filter((c) => c.status === "online")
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
    if (connectorId && deviceList.some((connector) => connector.id === connectorId)) return
    const next = deviceList.find((connector) => connector.status === "online")?.id ?? deviceList[0]?.id
    if (next) setConnectorId(next)
  }, [deviceList, connectorId])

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
  const activeTarget = React.useRef("")
  activeTarget.current = `${token}|${target}|${projectId ?? ""}`
  React.useEffect(() => () => { activeTarget.current = "" }, [])

  const loadSkills = React.useCallback(async () => {
    if (!token || !connectorId || !runtimeId) { setSkills(null); return }
    const requestTarget = activeTarget.current
    try {
      const data = await apiClient.get<SkillListResponse>(`/skills?${target}`, { token })
      if (activeTarget.current !== requestTarget) return
      setSkills(Array.isArray(data.skills) ? data.skills : [])
      setListError(null)
    } catch (error) {
      if (activeTarget.current !== requestTarget) return
      setSkills(null)
      setListError(errorText(error))
    }
  }, [token, connectorId, runtimeId, target])

  const loadRecs = React.useCallback(async () => {
    if (!token || !connectorId || !runtimeId) { setRecs(null); return }
    const requestTarget = activeTarget.current
    const query = projectId ? `${target}&projectId=${enc(projectId)}` : target
    try {
      const data = await apiClient.get<{ recommendations: SkillCandidate[] }>(`/skills/recommendations?${query}`, { token })
      if (activeTarget.current !== requestTarget) return
      setRecs(Array.isArray(data.recommendations) ? data.recommendations : [])
    } catch {
      if (activeTarget.current !== requestTarget) return
      setRecs([])
    }
  }, [token, connectorId, runtimeId, target, projectId])

  React.useEffect(() => { void loadSkills(); void loadRecs() }, [loadSkills, loadRecs])

  const resolve = async () => {
    const value = text.trim()
    if (!value) return
    setChoices(null)
    try {
      setResolved(await apiClient.post<ResolveResponse>("/skills/resolve", { text: value }, { token }))
    } catch (error) {
      toast.error(errorText(error))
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
        setChoices(result.candidates.map((c) => selectionCandidate(candidate, c)))
        toast.message(t("multiSelectToast"))
      } else {
        toast.success(t("installedToast", { name: result.skill?.name ?? candidate.name }))
        setResolved(null)
        setChoices(null)
        setText("")
        publishSkillChange({ connectorId, runtimeId, action: "installed" })
        await Promise.all([loadSkills(), loadRecs()])
      }
    } catch (error) {
      toast.error(errorText(error))
    } finally {
      setBusy(null)
    }
  }

  const setDefault = async (skill: InstalledSkill, isDefault: boolean) => {
    setSkills((list) => list?.map((s) => (s.name === skill.name ? { ...s, isDefault } : s)) ?? list)
    try {
      await apiClient.patch(`/skills/${enc(skill.name)}`, { connectorId, runtimeId, isDefault }, { token })
      publishSkillChange({ connectorId, runtimeId, name: skill.name, action: "default_changed" })
      toast.success(t(isDefault ? "defaultOnToast" : "defaultOffToast", { name: skill.name }))
    } catch (error) {
      setSkills((list) => list?.map((s) => (s.name === skill.name ? { ...s, isDefault: !isDefault } : s)) ?? list)
      toast.error(errorText(error))
    }
  }

  const remove = async (skill: InstalledSkill) => {
    setBusy(skill.name)
    try {
      const result = await apiClient.delete<{ scope?: string }>(`/skills/${enc(skill.name)}?${target}`, { token })
      setSkills((list) => list?.filter((item) => item.name !== skill.name) ?? list)
      publishSkillChange({ connectorId, runtimeId: result?.scope === "device" ? null : runtimeId, name: skill.name, action: "deleted" })
      toast.success(t("deletedToast", { name: skill.name }))
      await Promise.all([loadSkills(), loadRecs()])
    } catch (error) {
      toast.error(errorText(error))
    } finally {
      setBusy(null)
    }
  }

  const installedNames = new Set((skills ?? []).map((s) => s.name))
  const candidateRows = choices ?? resolved?.candidates ?? []

  return (
    <div className="max-w-2xl space-y-6 text-sm">
      <p className="text-muted-foreground">{t("intro")}</p>

      <div className="flex flex-wrap gap-2">
        <select aria-label={t("device")} className="h-9 rounded-lg border bg-background px-2" value={connectorId} disabled={busy !== null} onChange={(e) => setConnectorId(e.target.value)}>
          {deviceList.map((c) => <option key={c.id} value={c.id}>{c.name}{c.status === "online" ? "" : t("offline")}</option>)}
        </select>
        <select aria-label={t("runtime")} className="h-9 rounded-lg border bg-background px-2" value={runtimeId} onChange={(e) => setRuntimeId(e.target.value)} disabled={busy !== null || !runtimes.length}>
          {runtimes.length ? runtimes.map((r) => <option key={r.runtimeId} value={r.runtimeId}>{r.displayName}</option>) : <option value="">{t("noRuntime")}</option>}
        </select>
      </div>

      <section aria-label={t("installTitle")} className="space-y-2">
        <h3 className="text-[15px] font-semibold">{t("installTitle")}</h3>
        <Textarea
          aria-label={t("sourceLabel")}
          rows={3}
          value={text}
          onChange={(e) => { setText(e.target.value); setResolved(null); setChoices(null) }}
          placeholder={t("placeholder")}
        />
        <div className="flex justify-end"><Button size="sm" onClick={() => void resolve()} disabled={!text.trim() || !runtimeId}>{t("identify")}</Button></div>
        {resolved && !choices && resolved.kind === "none" ? (
          <p className="text-xs text-destructive">{t("unrecognized")}</p>
        ) : null}
        {candidateRows.length ? (
          <div className="rounded-xl border bg-card">
            <div className="px-3 pt-2 text-xs text-muted-foreground">{choices ? t("multiHint") : t("recognized")}</div>
            {candidateRows.map((c) => (
              <div key={`${c.source}|${c.directory ?? ""}|${c.name}`} className="flex items-center gap-3 border-b px-3 py-2.5 last:border-b-0">
                <div className="min-w-0 flex-1">
                  <code className="text-[13px]">/{c.name}</code>
                  <div className="truncate text-xs text-muted-foreground">{shortSource(c.source)}{c.directory ? `/${c.directory}` : ""}</div>
                </div>
                <Button size="sm" disabled={busy !== null || installedNames.has(c.name)} onClick={() => void install(c)}>
                  {installedNames.has(c.name) ? t("installed") : busy === c.name ? t("installing") : t("confirmInstall")}
                </Button>
              </div>
            ))}
            <div className="px-3 pb-2 pt-1 text-xs text-muted-foreground">{t("onlyFiles")}</div>
          </div>
        ) : null}
      </section>

      <section aria-label={t("searchTitle")} className="space-y-2">
        <h3 className="flex items-center gap-2 text-[15px] font-semibold">{t("searchTitle")} <BackendPending label={t("pending")} /></h3>
        <Input aria-label={t("searchTitle")} disabled placeholder={t("searchPlaceholder")} />
      </section>

      <section aria-label={t("recommendTitle")} className="space-y-2">
        <h3 className="text-[15px] font-semibold">{t("recommendTitle")}</h3>
        {recs === null ? null : recs.length === 0 ? (
          <p className="text-xs text-muted-foreground">{t("noRecommendations")}</p>
        ) : (
          <div className="rounded-xl border bg-card">
            {recs.map((c) => (
              <div key={`${c.source}|${c.name}`} className="flex items-center gap-3 border-b px-3 py-2.5 last:border-b-0">
                <div className="min-w-0 flex-1">
                  <code className="text-[13px]">/{c.name}</code>
                  {c.description ? <div className="text-xs text-muted-foreground">{c.description}</div> : null}
                  {c.reason ? <div className="text-xs text-blue-600">{t("recommendReason", { reason: c.reason.replace(/^推荐理由：/, "") })}</div> : null}
                </div>
                <Button size="sm" variant="outline" disabled={busy !== null} onClick={() => void install(c)}>{busy === c.name ? t("installing") : t("install")}</Button>
              </div>
            ))}
          </div>
        )}
        <div className="flex items-center gap-2 text-xs text-muted-foreground">{t("hot")} <BackendPending label={t("pending")} /></div>
      </section>

      <section aria-label={t("installedTitle")} className="space-y-2">
        <h3 className="text-[15px] font-semibold">{skills ? t("installedCount", { count: skills.length }) : t("installedTitle")}</h3>
        {listError ? <p className="text-xs text-destructive">{listError}</p> : null}
        {skills && skills.length === 0 ? <p className="text-xs text-muted-foreground">{t("noSkills")}</p> : null}
        {skills && skills.length ? (
          <div className="rounded-xl border bg-card">
            {skills.map((s) => (
              <div key={s.name} className="flex items-center gap-3 border-b px-3 py-2.5 last:border-b-0">
                <div className="min-w-0 flex-1">
                  <code className="text-[13px]">/{s.name}</code>
                  {s.description ? <div className="truncate text-xs text-muted-foreground">{s.description}</div> : null}
                  <div className="text-xs text-muted-foreground">{shortSource(s.source)}</div>
                </div>
                <span className="text-xs text-muted-foreground">{t("defaultOn")}</span>
                <Switch aria-label={t("defaultOnAria", { name: s.name })} checked={s.isDefault} onCheckedChange={(v) => void setDefault(s, v)} />
                {s.canDelete === false ? (
                  <span className="w-12 text-center text-xs text-muted-foreground" title={t("builtinTitle")}>{t("builtin")}</span>
                ) : (
                  <Button size="sm" variant="outline" className="text-destructive" disabled={busy !== null} onClick={() => setToDelete(s)}>
                    {busy === s.name ? t("deleting") : t("delete")}
                  </Button>
                )}
              </div>
            ))}
          </div>
        ) : null}
      </section>

      <AlertDialog open={toDelete !== null} onOpenChange={(open) => { if (!open) setToDelete(null) }}>
        <AlertDialogContent className="block5-dialog z-[81]" overlayClassName="block5-dialog-overlay z-[80]">
          <AlertDialogHeader>
            <AlertDialogTitle>{t("deleteTitle", { name: toDelete?.name ?? "" })}</AlertDialogTitle>
            <AlertDialogDescription>{t("deleteDescription")}</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{t("cancel")}</AlertDialogCancel>
            <AlertDialogAction variant="destructive" onClick={() => { const s = toDelete; setToDelete(null); if (s) void remove(s) }}>{t("delete")}</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}

function BackendPending({ label }: { label: string }) {
  return <span className="rounded-full bg-muted px-2 py-0.5 text-xs font-normal text-muted-foreground">{label}</span>
}
