"use client"

import * as React from "react"
import { useTranslations } from "next-intl"
import { toast } from "sonner"
import { Boxes, Search, Plus, ChevronDown } from "lucide-react"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"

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
import { ApiError, apiClient } from "@/lib/api"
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
}: {
  token: string
  connectors: ConnectorView[]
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
  activeTarget.current = `${token}|${target}`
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

  React.useEffect(() => { setSkills(null); setListError(null); void loadSkills() }, [loadSkills])

  const resolve = async (value = text.trim()) => {
    if (!value) return
    if (installSection.current) installSection.current.open = true
    setText(value)
    setChoices(null)
    setResolved(null)
    setBusy("resolve")
    try {
      const result = await apiClient.post<ResolveResponse>("/skills/resolve", { text: value }, { token })
      setResolved(result)
      requestAnimationFrame(() => installSection.current?.scrollIntoView({block:"nearest"}))
    } catch (error) {
      toast.error(errorText(error))
    } finally {
      setBusy(null)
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
        await loadSkills()
      }
    } catch (error) {
      toast.error(errorText(error))
    } finally {
      setBusy(null)
    }
  }

  const setDefault = async (skill: InstalledSkill, isDefault: boolean) => {
    setBusy(skill.name)
    setSkills((list) => list?.map((s) => (s.name === skill.name ? { ...s, isDefault } : s)) ?? list)
    try {
      await apiClient.patch(`/skills/${enc(skill.name)}`, { connectorId, runtimeId, isDefault }, { token })
      publishSkillChange({ connectorId, runtimeId, name: skill.name, action: "default_changed" })
      toast.success(t(isDefault ? "defaultOnToast" : "defaultOffToast", { name: skill.name }))
    } catch (error) {
      setSkills((list) => list?.map((s) => (s.name === skill.name ? { ...s, isDefault: !isDefault } : s)) ?? list)
      toast.error(errorText(error))
    } finally {
      setBusy(null)
    }
  }

  const remove = async (skill: InstalledSkill) => {
    setBusy(skill.name)
    try {
      const result = await apiClient.delete<{ scope?: string }>(`/skills/${enc(skill.name)}?${target}`, { token })
      setSkills((list) => list?.filter((item) => item.name !== skill.name) ?? list)
      publishSkillChange({ connectorId, runtimeId: result?.scope === "device" ? null : runtimeId, name: skill.name, action: "deleted" })
      toast.success(t("deletedToast", { name: skill.name }))
      await loadSkills()
    } catch (error) {
      toast.error(errorText(error))
    } finally {
      setBusy(null)
    }
  }

  const installSection = React.useRef<HTMLDetailsElement>(null)
  const installedNames = new Set((skills ?? []).map((s) => s.name))
  const candidateRows = choices ?? resolved?.candidates ?? []

  return (
    <div className="flex h-full min-h-0 flex-col gap-4 text-sm">
      <div className="grid grid-cols-[minmax(0,3fr)_minmax(0,2fr)] gap-3">
        <label className="grid min-w-0 gap-1.5"><span className="text-xs text-muted-foreground">{t("device")}</span>
        <select aria-label={t("device")} className="h-9 w-full min-w-0 rounded-xl border bg-background px-2.5 text-[13px]" value={connectorId} disabled={busy !== null} onChange={(e) => { setRuntimeId(""); setRuntimes([]); setConnectorId(e.target.value) }}>
          {deviceList.map((c) => <option key={c.id} value={c.id}>{c.name}{c.status === "online" ? "" : t("offline")}</option>)}
        </select>
        </label>
        <label className="grid min-w-0 gap-1.5"><span className="text-xs text-muted-foreground">{t("runtime")}</span>
        <select aria-label={t("runtime")} className="h-9 w-full min-w-0 rounded-xl border bg-background px-2.5 text-[13px]" value={runtimeId} onChange={(e) => setRuntimeId(e.target.value)} disabled={busy !== null || !runtimes.length}>
          {runtimes.length ? runtimes.map((r) => <option key={r.runtimeId} value={r.runtimeId}>{r.displayName}</option>) : <option value="">{t("noRuntime")}</option>}
        </select>
        </label>
      </div>
      <Tabs defaultValue="search" className="min-h-0 flex-1 flex-col gap-4">
        <TabsList aria-label={t("management")} className="w-full rounded-xl bg-muted p-1 group-data-horizontal/tabs:h-10">
          <TabsTrigger value="search" className="rounded-[9px] data-active:shadow-sm"><Search />{t("searchTab")}</TabsTrigger>
          <TabsTrigger value="installed" className="rounded-[9px] data-active:shadow-sm"><Boxes />{t("installedTab")}
            {skills && <span className="rounded-md bg-foreground/5 px-1.5 py-px text-xs">{skills.length}</span>}
          </TabsTrigger>
        </TabsList>
        <TabsContent forceMount value="search" className="min-h-0 space-y-4 overflow-y-auto px-0.5 data-[state=inactive]:hidden">
        <details ref={installSection} className="group/source space-y-2">
          <summary className="flex cursor-pointer list-none items-center gap-1.5 text-[13px] font-medium"><Plus size={16}/>{t("importSource")}<ChevronDown className="ml-auto text-muted-foreground group-open/source:rotate-180" size={16}/></summary>
        <Textarea
          aria-label={t("sourceLabel")}
          disabled={busy !== null}
          rows={3}
          value={text}
          onChange={(e) => { setText(e.target.value); setResolved(null); setChoices(null) }}
          placeholder={t("placeholder")}
        />
        <div className="flex justify-end"><Button size="sm" onClick={() => void resolve()} disabled={busy !== null || !text.trim() || !runtimeId}>{t("identify")}</Button></div>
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
        </details>
        <SkillsSearch token={token} disabled={busy !== null || !runtimeId} onSelect={resolve} />
        </TabsContent>
        <TabsContent forceMount value="installed" className="min-h-0 space-y-3 overflow-y-auto px-0.5 data-[state=inactive]:hidden">
          <p className="text-[13px] leading-5 text-muted-foreground">{t("defaultHelp")}</p>
        {listError ? <p className="text-xs text-destructive">{listError}</p> : null}
        {skills && skills.length === 0 ? <p className="text-xs text-muted-foreground">{t("noSkills")}</p> : null}
        {skills && skills.length ? (
          <div className="rounded-xl border bg-card">
            {skills.map((s) => (
              <div key={s.name} className="flex items-center gap-3 border-b px-3 py-2.5 last:border-b-0">
                <div className="min-w-0 flex-1">
                  <code className="text-[13px] font-semibold">/{s.name}</code>
                  {s.description ? <div className="truncate text-xs text-muted-foreground">{s.description}</div> : null}
                  {s.source && s.source!=="device" && <div className="truncate text-xs text-muted-foreground">{shortSource(s.source)}</div>}
                </div>
                <span className="text-xs text-muted-foreground">{s.isDefault ? t("onLabel") : t("offLabel")}</span>
                <Switch disabled={busy !== null} aria-label={t("defaultOnAria", { name: s.name })} checked={s.isDefault} onCheckedChange={(v) => void setDefault(s, v)} />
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
        </TabsContent>
      </Tabs>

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

type SearchPage = {
  skills: { id: string; name: string; author?: string; description?: string; githubUrl?: string | null }[]
  pagination: { page: number; hasNext: boolean }
}

function SkillsSearch({ token, disabled, onSelect }: {
  token: string
  disabled: boolean
  onSelect: (url: string) => void
}) {
  const t = useTranslations("pages.settings.skills")
  const [query, setQuery] = React.useState("")
  const [results, setResults] = React.useState<SearchPage | null>(null)
  const [loading, setLoading] = React.useState(false)
  const [error, setError] = React.useState("")
  const search = async (page: number) => {
    if (loading || !query.trim()) return
    setLoading(true)
    setError("")
    try {
      const data = await apiClient.get<SearchPage>(
        `/skills/search?q=${enc(query.trim())}&page=${page}&limit=10`, { token },
      )
      setResults(data)
    } catch (err) {
      setError(t(err instanceof ApiError && err.status === 429 ? "searchLimited" : "searchError"))
    } finally {
      setLoading(false)
    }
  }

  return (
    <section aria-label={t("searchTitle")} className="space-y-2">
      <h3 className="sr-only">{t("searchTitle")}</h3>
      <form className="flex gap-2" onSubmit={e => { e.preventDefault(); void search(1) }}>
        <Input aria-label={t("searchTitle")} placeholder={t("mpPlaceholder")} value={query}
          disabled={loading} maxLength={200} onChange={e => {
            setQuery(e.target.value)
            setResults(null)
            setError("")
          }} />
        <Button type="submit" disabled={loading || !query.trim()}>{t(loading ? "searching" : "search")}</Button>
      </form>
      {error && <p role="alert" className="text-xs text-destructive">{error}</p>}
      {results && !results.skills.length && <p role="status">{t("searchEmpty")}</p>}
      {results?.skills.map(skill => (
        <div key={skill.id} className="flex items-center gap-3 border-b py-3">
          <div className="min-w-0 flex-1">
            <div className="truncate font-semibold">{skill.name}{skill.author && <span className="text-xs font-normal text-muted-foreground"> · {skill.author}</span>}</div>
            <p className="mt-1 line-clamp-2 text-xs leading-[18px] text-muted-foreground">{skill.description}</p>
          </div>
          <Button size="sm" variant="outline" disabled={disabled || loading || !skill.githubUrl}
            onClick={() => { if (skill.githubUrl) onSelect(skill.githubUrl) }}>{t("selectResult")}</Button>
        </div>
      ))}
      {results && (results.pagination.hasNext || results.pagination.page > 1) && (
        <div className="flex items-center justify-center gap-2">
          <Button size="sm" variant="outline" disabled={loading || results.pagination.page <= 1}
            onClick={() => void search(results.pagination.page - 1)}>{t("prevPage")}</Button>
          <span>{t("pageLabel", { page: results.pagination.page })}</span>
          <Button size="sm" variant="outline" disabled={loading || !results.pagination.hasNext}
            onClick={() => void search(results.pagination.page + 1)}>{t("nextPage")}</Button>
        </div>
      )}
    </section>
  )
}
