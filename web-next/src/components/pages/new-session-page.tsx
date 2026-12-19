"use client"

import * as React from "react"
import { useTranslations } from "next-intl"
import { ArrowUp, Check, ChevronRight, Folder, FolderGit2, Loader2 } from "lucide-react"
import { toast } from "sonner"

import { useAiPreferences } from "@/features/ai-preferences"
import { useAuth } from "@/components/auth/auth-context"
import { AiChoiceCard } from "@/components/ai-choice-card"
import { SessionAgentIcon } from "@/components/sidebar/session-agent-icon"
import { TeamEffortSlider } from "@/components/team/team-effort-slider"
import { newSessionStepList, projectEntryState } from "@/features/new-session/entry"
import { useWorkspace } from "@/components/workspace-context"
import { dashboardApi } from "@/features/dashboard/api"
import type { DeviceRuntimeView, FsEntry } from "@/features/dashboard/types"
import type { ProtocolModelItem } from "@/generated/protocol/v1_2/model-catalog-response"
import { catalogItemEnabled, selectionIdForModelCatalog } from "@/components/session/catalog-selection"
import { committeesApi } from "@/features/team/api"
import {
  SPEAK_MODES,
  speakModeDescriptionKey,
  speakModeLabel,
  type SpeakMode,
} from "@/features/team/model"
import { ApiError } from "@/lib/api/errors"

type Step = 1 | 2 | 3 | 4

type RuntimeInstance = { version?: string; connectorId: string; runtimeId: string; type: string }
type Candidate = { type: string; label: string; count: number; instances: RuntimeInstance[] }
type Catalog = { stale?: boolean; source?: string; fetchedAt?: string; models: ProtocolModelItem[]; error: string }
type AiConfig = { explicit?: boolean; model: string; effort: string; speakMode: SpeakMode }

const MAX_AI = 3

function pathSegments(path: string, windows: boolean): { label: string; path: string }[] {
  if (!path) return []
  if (windows) {
    const drive = /^([A-Za-z]:)[\\/]/.exec(path)
    if (drive) {
      const letter = drive[1] ?? ""
      const root = `${letter}\\`
      const rest = path.slice(drive[0].length).split(/[\\/]/).filter(Boolean)
      return [
        { label: letter, path: root },
        ...rest.map((label, index) => ({ label, path: `${root}${rest.slice(0, index + 1).join("\\")}` })),
      ]
    }
  }
  const parts = path.split("/").filter(Boolean)
  return [
    { label: "/", path: "/" },
    ...parts.map((label, index) => ({ label, path: `/${parts.slice(0, index + 1).join("/")}` })),
  ]
}

function parentPath(path: string, windows: boolean): string | null {
  const segments = pathSegments(path, windows)
  if (segments.length <= 1) return null
  return segments[segments.length - 2]?.path ?? null
}

function enabledReasoning(models: ProtocolModelItem[], modelId: string) {
  const model = models.find((item) => item.id === modelId)
  return (model?.reasoningItems ?? []).filter((item) => catalogItemEnabled(item) && item.selectionId)
}

function defaultConfig(models: ProtocolModelItem[], current?: AiConfig): AiConfig {
  const model = models.find((item) => item.default) ?? models[0]
  const reasoning = enabledReasoning(models, model?.id ?? "")
  return {
    model: model?.id ?? "",
    effort: reasoning.find((item) => item.default)?.id ?? reasoning[0]?.id ?? "",
    speakMode: current?.speakMode ?? "active",
  }
}

export function NewSessionPage({ projectId, fromTeam = false }: { projectId?: string; fromTeam?: boolean }) {
  const t = useTranslations("pages.newSession")
  const tTeam = useTranslations("team")
  const { connectors, projects, runtimes, openSession, refreshData, navigate, createProject, resolveProject } = useWorkspace()
  const { session: authSession } = useAuth()
  const token = authSession?.accessToken ?? ""

  const { preferences } = useAiPreferences(token)
  const [step, setStep] = React.useState<Step>(1)
  const [selectedTypes, setSelectedTypes] = React.useState<string[]>([])
  const [connectorId, setConnectorId] = React.useState<string | null>(null)
  const [catalogs, setCatalogs] = React.useState<Record<string, Catalog>>({})
  const [configs, setConfigs] = React.useState<Record<string, AiConfig>>({})
  const [inventory, setInventory] = React.useState<DeviceRuntimeView[]>([])
  const [text, setText] = React.useState("")
  const [creating, setCreating] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)

  const [browsePath, setBrowsePath] = React.useState("")
  const [entries, setEntries] = React.useState<FsEntry[]>([])
  const [selectedPath, setSelectedPath] = React.useState<string | null>(null)
  const [dirLoading, setDirLoading] = React.useState(true)
  const [dirError, setDirError] = React.useState<string | null>(null)
  const [gitDirs, setGitDirs] = React.useState<Record<string, boolean>>({})
  const [currentIsGit, setCurrentIsGit] = React.useState(false)

  // 「换位置」drops the project shortcut and returns to the full four-step flow.
  const [relocated, setRelocated] = React.useState(false)
  const fixedProject = projectId && !relocated ? projects.find((project) => project.id === projectId) ?? null : null
  const fixedProjectEntry = projectEntryState(fixedProject, connectors)
  const fixedProjectIssue = fixedProjectEntry.issue
  const fixedConnectorId = fixedProject?.connectorId ?? null
  const effectiveConnectorId = fixedConnectorId ?? connectorId
  const activeConnector = connectors.find((connector) => connector.id === effectiveConnectorId) ?? null

  // The dashboard socket carries runtime inventory asynchronously; the new
  // session page also reads it directly so the first render has real AIs.
  React.useEffect(() => {
    if (!token) return
    let alive = true
    const targets = connectors.filter((connector) => connector.status === "online")
    void Promise.all(
      targets.map(async (connector) => {
        try {
          const data = await dashboardApi.getConnectorRuntimes(token, connector.id)
          return (data.runtimes ?? [])
            .filter((runtime) => runtime.present !== false)
            .map((runtime) => ({ ...runtime, connectorId: runtime.connectorId || connector.id }))
        } catch {
          return []
        }
      }),
    ).then((rows) => { if (alive) setInventory(rows.flat()) })
    return () => { alive = false }
  }, [connectors, token])

  const allRuntimes = React.useMemo(() => {
    const merged = new Map<string, DeviceRuntimeView>()
    for (const runtime of [...runtimes, ...inventory]) {
      merged.set(`${runtime.connectorId}:${runtime.runtimeId}`, runtime)
    }
    return [...merged.values()]
  }, [inventory, runtimes])

  const candidates = React.useMemo(() => {
    const seen = new Map<string, Candidate>()
    for (const connector of connectors) {
      for (const runtime of allRuntimes.filter((item) => item.connectorId === connector.id)) {
        const type = runtime.runtimeType || runtime.runtimeId
        if (!type) continue
        const current: Candidate = seen.get(type) ?? {
          type,
          label: runtime.typeDisplayName || runtime.displayName || type,
          count: 0,
          instances: [],
        }
        if (!current.instances.some((item) => item.connectorId === connector.id && item.runtimeId === runtime.runtimeId)) {
          current.instances.push({ connectorId: connector.id, runtimeId: runtime.runtimeId, type, version: runtime.updatedAt })
          current.count = new Set(current.instances.map((item) => item.connectorId)).size
        }
        seen.set(type, current)
      }
    }
    return [...seen.values()]
  }, [allRuntimes, connectors])

  const visibleCandidates = React.useMemo(() => {
    if (!fixedConnectorId) return candidates
    return candidates
      .map((candidate) => ({
        ...candidate,
        instances: candidate.instances.filter((instance) => instance.connectorId === fixedConnectorId),
        count: candidate.instances.filter((instance) => instance.connectorId === fixedConnectorId).length,
      }))
      .filter((candidate) => candidate.instances.length > 0)
  }, [candidates, fixedConnectorId])

  const defaultPrefilled = React.useRef(false)
  React.useEffect(() => {
    if (fromTeam || defaultPrefilled.current || !preferences.defaultRuntime) return
    if (!visibleCandidates.some((candidate) => candidate.type === preferences.defaultRuntime)) return
    defaultPrefilled.current = true
    setSelectedTypes((current) => current.length ? current : [preferences.defaultRuntime!])
  }, [fromTeam, preferences.defaultRuntime, visibleCandidates])

  // The discussion entry starts with all available AIs selected (the design's
  // "默认全选"), capped at the 3-AI committee limit.
  const teamPrefilled = React.useRef(false)
  React.useEffect(() => {
    if (!fromTeam || teamPrefilled.current || visibleCandidates.length === 0) return
    teamPrefilled.current = true
    setSelectedTypes(visibleCandidates.slice(0, MAX_AI).map((candidate) => candidate.type))
  }, [fromTeam, visibleCandidates])

  React.useEffect(() => {
    setStep(1)
    setRelocated(false)
  }, [projectId, fromTeam])

  React.useEffect(() => {
    if (fixedConnectorId) return
    if (selectedTypes.length === 0) {
      setConnectorId(null)
      return
    }
    if (!connectorId) return
    const supported = selectedTypes.every((type) =>
      candidates.some((candidate) => candidate.type === type && candidate.instances.some((instance) => instance.connectorId === connectorId)),
    )
    if (!supported) setConnectorId(null)
  }, [candidates, connectorId, fixedConnectorId, selectedTypes])

  const targetConnectors = React.useMemo(() => {
    if (fixedConnectorId) return connectors.filter((connector) => connector.id === fixedConnectorId)
    if (selectedTypes.length === 0) return []
    return connectors.filter((connector) =>
      selectedTypes.every((type) =>
        candidates.some((candidate) => candidate.type === type && candidate.instances.some((instance) => instance.connectorId === connector.id)),
      ),
    )
  }, [candidates, connectors, fixedConnectorId, selectedTypes])

  const selectedInstances = React.useMemo(() => {
    if (!effectiveConnectorId) return []
    return selectedTypes.map((type) => {
      const instance = candidates
        .find((candidate) => candidate.type === type)
        ?.instances.find((item) => item.connectorId === effectiveConnectorId)
      return instance ? { type, instance } : null
    })
  }, [candidates, effectiveConnectorId, selectedTypes])
  const instancesReady = selectedTypes.length > 0 && selectedInstances.length === selectedTypes.length && selectedInstances.every(Boolean)

  const [revision, reloadModels] = React.useReducer((n: number) => n + 1, 0)
  const catalogCache = React.useMemo(() => new Map<string, Catalog>(), [token])
  React.useEffect(() => {
    if (!selectedTypes.length) return
    const timer = window.setInterval(() => { if (!document.hidden) reloadModels() }, 60000)
    window.addEventListener("online", reloadModels)
    return () => { window.clearInterval(timer); window.removeEventListener("online", reloadModels) }
  }, [selectedTypes.length])
  const targets = JSON.stringify(selectedTypes.map(type => {
    const list = (candidates.find(c => c.type === type)?.instances ?? [])
      .filter(i => connectors.some(c => c.id === i.connectorId && c.status === "online"))
    return { type, instance: effectiveConnectorId ? list.find(i => i.connectorId === effectiveConnectorId) : list[0] }
  }))
  React.useEffect(() => {
    setCatalogs({})
    if (!token) return
    const controller = new AbortController()
    for (const { type, instance } of JSON.parse(targets) as { type: string; instance?: RuntimeInstance }[]) {
      const key = JSON.stringify(instance)
      const cached = instance && catalogCache.get(key)
      if (cached) setCatalogs(current => ({ ...current, [type]: { ...cached, stale: true } }))
      const fail = (error: string) => {
        if (!controller.signal.aborted) setCatalogs(current => ({ ...current, [type]: { models: [], ...cached, stale: true, error } }))
      }
      if (!instance) { fail("设备离线"); continue }
      const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(15000)])
      const timedOut = () => fail("读取超时")
      signal.addEventListener("abort", timedOut, { once: true })
      void dashboardApi.getConnectorRuntimeModelCatalog(token, instance.connectorId, instance.runtimeId, signal)
        .then(({ catalog }) => {
          if (signal.aborted) return fail("读取超时")
          if (catalog?.runtime && catalog.runtime !== type) return fail("模型目录与 AI 不匹配")
          const models = (catalog?.models ?? []).filter(item =>
            catalogItemEnabled(item) && (item.selectionId || item.reasoningItems?.some(r => catalogItemEnabled(r) && r.selectionId)))

          const info = catalog as typeof catalog & { source?: string; fetchedAt?: string; stale?: boolean; status?: string }
          const status = info?.status
          const error = status === "unconfigured" ? "未配置 Provider" : status === "offline" ? "Provider 离线"
            : status === "failed" ? "部分模型读取失败" : status === "empty" ? "Provider 没有模型"
            : info?.stale ? "目录已过期，请刷新" : ""
          const entry = { models, error, source: info?.source, fetchedAt: info?.fetchedAt,
            stale: Boolean(info?.stale && status !== "failed") }
          catalogCache.set(key, entry)
          setCatalogs(current => ({ ...current, [type]: entry }))
          setConfigs(current => {
            const existing = current[type]
            if (existing && selectionIdForModelCatalog({ ...catalog, models }, existing.model, existing.effort)) return current
            if (existing?.explicit) return current
            return { ...current, [type]: defaultConfig(models, existing) }
          })
        })
        .catch(cause => fail(signal.aborted ? "读取超时" : cause instanceof Error ? cause.message : "读取失败"))
        .finally(() => signal.removeEventListener("abort", timedOut))
    }
    return () => controller.abort()
  }, [targets, revision, token, catalogCache])

  const toggleType = (type: string) => {
    defaultPrefilled.current = true
    setSelectedTypes((current) => {
      if (current.includes(type)) return current.filter((item) => item !== type)
      if (current.length >= MAX_AI) return current
      return [...current, type]
    })
    setError(null)
  }

  const isWindows = activeConnector?.deviceOs === "windows" || /^[A-Za-z]:[\\/]/.test(browsePath)
  const crumbs = React.useMemo(() => pathSegments(browsePath, isWindows), [browsePath, isWindows])
  const upPath = React.useMemo(() => parentPath(browsePath, isWindows), [browsePath, isWindows])

  // Reuse the same request for device prefetch, Git badges and navigation.
  const readDir = React.useMemo(() => {
    const cache = new Map<string, { until: number; request: ReturnType<typeof dashboardApi.connectorFsList> }>()
    return (device: string, root: string) => {
      const key = JSON.stringify([device, root])
      const prior = cache.get(key)
      if (prior && prior.until > Date.now()) return prior.request
      const request = dashboardApi.connectorFsList(token, device, { root, path: "." })
      cache.set(key, { until: Date.now() + 10000, request })
      if (cache.size > 48) cache.delete(cache.keys().next().value!)
      void request.catch(() => { if (cache.get(key)?.request === request) cache.delete(key) })
      return request
    }
  }, [token])
  React.useEffect(() => {
    if (step === 2 && token && effectiveConnectorId) void readDir(effectiveConnectorId, "~").catch(() => undefined)
  }, [step, token, effectiveConnectorId, readDir])
  const dirVersion = React.useRef(0)
  const gitChecks = React.useRef(new Set<string>())
  const checkGit = React.useCallback(async (entry: FsEntry) => {
    if (!token || !effectiveConnectorId || gitChecks.current.has(entry.path)) return
    gitChecks.current.add(entry.path)
    try {
      const response = await readDir(effectiveConnectorId, entry.path)
      if (dirConnector.current !== effectiveConnectorId) return
      const git = (response.result.entries ?? []).some((child) => child.name === ".git" && child.type === "directory")
      setGitDirs((current) => ({ ...current, [entry.path]: git }))
    } catch {
      gitChecks.current.delete(entry.path)
    }
  }, [effectiveConnectorId, token, readDir])

  const loadedKey = React.useRef("")
  const loadDir = React.useCallback(async (target: string) => {
    if (!token || !effectiveConnectorId) return
    const version = ++dirVersion.current
    setDirLoading(true)
    setDirError(null)
    try {
      const response = await readDir(effectiveConnectorId, target || "~")
      if (version !== dirVersion.current || dirConnector.current !== effectiveConnectorId) return
      const resolved = response.result.path || target
      const list = Array.isArray(response.result.entries) ? response.result.entries : []
      setBrowsePath(resolved)
      setEntries(list)
      const git = list.some((entry) => entry.name === ".git" && entry.type === "directory")
      setCurrentIsGit(git)
      setGitDirs((current) => ({ ...current, [resolved]: git }))
      loadedKey.current = `${effectiveConnectorId}:${resolved}`
      const pending = list.filter(item => item.type === "directory" && !item.name.startsWith(".")).slice(0, 30)
      const scan = async () => {
        while (pending.length && version === dirVersion.current) await checkGit(pending.shift()!)
      }
      for (let i = 0; i < 3; i++) void scan()
    } catch (cause) {
      if (version !== dirVersion.current) return
      setEntries([])
      setDirError(cause instanceof Error ? cause.message : t("folderLoadFailed"))
    } finally {
      if (version === dirVersion.current) setDirLoading(false)
    }
  }, [checkGit, effectiveConnectorId, readDir, t, token])

  const dirConnector = React.useRef<string | null>(null)
  React.useEffect(() => {
    if (step !== 3 || !effectiveConnectorId || !token) {
      dirVersion.current++
      if (dirLoading) loadedKey.current = ""
      return
    }
    if (dirConnector.current !== effectiveConnectorId) {
      dirConnector.current = effectiveConnectorId
      loadedKey.current = ""
      setBrowsePath("")
      setEntries([])
      setSelectedPath(null)
      setCurrentIsGit(false)
      gitChecks.current.clear()
      setGitDirs({})
      void loadDir("~")
      return
    }
    const key = `${effectiveConnectorId}:${browsePath || "~"}`
    if (loadedKey.current === key) return
    void loadDir(browsePath || "~")
  }, [browsePath, effectiveConnectorId, loadDir, step, token])

  const visibleSteps = React.useMemo<Step[]>(() => newSessionStepList(Boolean(fixedProject)) as Step[], [fixedProject])
  const stepPosition = visibleSteps.indexOf(step)

  const [folderName, setFolderName] = React.useState("")
  const [makingFolder, setMakingFolder] = React.useState(false)
  const [createdFolder, setCreatedFolder] = React.useState<Awaited<ReturnType<typeof createProject>>>(null)
  const goNext = async () => {
    setError(null)
    if (step === 1) {
      if (fixedProject) setStep(4)
      else setStep(2)
    } else if (step === 2) setStep(3)
    else if (step === 3) {
      const name = folderName.trim()
      if (name && selectedPath && effectiveConnectorId && !makingFolder) {
        if (/[/\\:]/.test(name) || name === "." || name === "..") return setError("请输入单个文件夹名称")
        if (projects.some(p => p.name === name)) return setError("项目名称已存在")
        setMakingFolder(true)
        try {
          const project = await createProject({ name, connectorId: effectiveConnectorId, workspacePath: selectedPath, manuallyCreated: true })
          if (!project) throw new Error("创建文件夹失败")
          dirVersion.current++
          loadedKey.current = ""
          setCreatedFolder(project)
          setSelectedPath(project.workspacePath)
          setFolderName("")
        } catch (cause) {
          setError(cause instanceof Error ? cause.message : "创建文件夹失败")
          return
        } finally {
          setMakingFolder(false)
        }
      }
      setStep(4)
    }
  }
  const changeLocation = () => {
    setRelocated(true)
    setError(null)
    setStep(selectedTypes.length > 0 ? 2 : 1)
  }

  const goBack = () => {
    if (makingFolder) return
    if (step === 4) setStep(fixedProject ? 1 : 3)
    else if (step === 3) setStep(2)
    else if (step === 2) setStep(1)
  }

  const canNext = !fixedProjectEntry.canProceed
    ? false
    : step === 1
    ? selectedTypes.length > 0 && (!fromTeam || selectedTypes.length >= 2) && (fixedProject ? visibleCandidates.length > 0 : true)
    : step === 2
      ? Boolean(connectorId) && instancesReady
      : step === 3
        ? Boolean(selectedPath) && !dirLoading && !dirError
        : Boolean(text.trim()) && !creating

  const selectedGit = selectedPath
    ? gitDirs[selectedPath] ?? (selectedPath === browsePath ? currentIsGit : false)
    : currentIsGit

  const create = async () => {
    if (fixedProjectIssue) {
      setError(t(fixedProjectIssue))
      return
    }
    if (!token || (!selectedPath && !fixedProject) || !text.trim() || creating) {
      if (!fixedProject && !selectedPath) setError(t("chooseFolderFirst"))
      return
    }
    if (!instancesReady) {
      setError(t("aiUnavailable"))
      return
    }
    setCreating(true)
    setError(null)
    try {
      for (const type of selectedTypes) {
        const config = configs[type]
        if (!config || !catalogs[type] || catalogs[type].stale || !selectionIdForModelCatalog(
          { models: catalogs[type].models } as never, config.model, config.effort,
        )) throw new Error("请返回第一步刷新并选择可用模型")
      }
      const project = fixedProject ?? (createdFolder && createdFolder.connectorId === effectiveConnectorId && createdFolder.workspacePath === selectedPath ? createdFolder : null) ?? await resolveProject({
        connectorId: effectiveConnectorId ?? "",
        workspacePath: selectedPath ?? "",
      })
      const instances = selectedInstances.filter((item): item is { type: string; instance: RuntimeInstance } => Boolean(item))
      if (instances.length !== selectedTypes.length || instances.length === 0) throw new Error(t("aiUnavailable"))

      if (instances.length > 1) {
        const committee = await committeesApi.create(token, {
          connectorId: project.connectorId,
          projectId: project.id,
          topic: text.trim().slice(0, 8000),
          members: instances.map(({ type, instance }) => ({
            connectorId: project.connectorId,
            runtimeId: instance.runtimeId,
            speakMode: configs[type]?.speakMode ?? "active",
            model: configs[type]?.model || null,
            effort: configs[type]?.effort || null,
          })),
        })
        await refreshData()
        setText("")
        navigate("team", `c:${committee.id}`)
        return
      }

      const { type, instance } = instances[0]!
      const config = configs[type]
      const catalog = catalogs[type]
      const selectionId = catalog && config
        ? selectionIdForModelCatalog({ models: catalog.models } as never, config.model, config.effort) : null
      if (!selectionId) throw new Error("请返回第一步刷新并选择可用模型")
      const created = await dashboardApi.createAndStartSession(token, {
        connectorId: project.connectorId,
        projectId: project.id,
        runtime: instance.type,
        runtimeId: instance.runtimeId,
        title: text.trim().slice(0, 40),
        cwd: project.workspacePath,
        content: text.trim(),
        clientMessageId: crypto.randomUUID(),
        ...(selectionId ? { selections: { model: selectionId } } : {}),
      })
      await refreshData()
      openSession(created.session.id)
      setText("")
    } catch (cause) {
      const message = cause instanceof ApiError ? cause.message : cause instanceof Error ? cause.message : t("createFailed")
      setError(message)
      toast.error(message)
    } finally {
      setCreating(false)
    }
  }

  const startFromParent = () => {
    setSelectedPath(null)
    setError(null)
    if (upPath) void loadDir(upPath)
  }

  return (
    <div className="mx-auto w-full max-w-[760px] px-6 py-5 pb-20">
      <div className="mb-4 flex items-center gap-2">
        <button className="text-sm text-muted-foreground hover:text-foreground" onClick={() => navigate("home")}>{t("back")}</button>
        <h1 className="text-[15px] font-semibold">{fromTeam ? t("titleDiscussion") : t("title")}</h1>
      </div>

      <div className="mb-5 flex items-center justify-center gap-1.5 text-xs text-muted-foreground" data-slot="new-session-steps">
        {visibleSteps.map((item, index) => (
          <React.Fragment key={item}>
            <span className={`flex items-center gap-1.5 ${step === item ? "text-foreground" : step > item ? "text-emerald-700 dark:text-emerald-400" : ""}`}>
              <span className={`flex size-5 items-center justify-center rounded-full ${step === item ? "bg-foreground text-background" : step > item ? "bg-emerald-600 text-white" : "bg-muted"}`}>{step > item ? "✓" : index + 1}</span>
              <span className="hidden sm:inline">{t(`step${item}`)}</span>
            </span>
            {index < visibleSteps.length - 1 ? <span className="h-px w-6 bg-border" /> : null}
          </React.Fragment>
        ))}
      </div>

      {fixedProjectIssue ? (
        <p role="alert" className="mb-3 text-xs text-destructive">
          {t(fixedProjectIssue)}
          <button type="button" className="ml-2 text-[#3b5bdb] underline-offset-2 hover:underline" onClick={changeLocation}>{t("changeLocation")}</button>
        </p>
      ) : null}

      {step === 1 ? (
        <section>
          <h2 className="mb-1 text-sm font-semibold">{t("chooseAi")}</h2>
          <p className="mb-3 text-xs text-muted-foreground" data-slot="new-session-ai-hint">
            {fromTeam
              ? selectedTypes.length < 2
                ? t("discussionNeedsTwo")
                : t("discussionSelected", { count: selectedTypes.length })
              : selectedTypes.length === 0
                ? t("chooseAiHint")
                : selectedTypes.length === 1
                  ? t("normalSelected", { name: visibleCandidates.find((candidate) => candidate.type === selectedTypes[0])?.label ?? selectedTypes[0] ?? "" })
                  : t("groupSelected", { count: selectedTypes.length })}
          </p>
          <div className="grid gap-3 sm:grid-cols-3">
            {visibleCandidates.map((candidate) => {
              const selected = selectedTypes.includes(candidate.type)
              return (
                <AiChoiceCard key={candidate.type} slot="new-session-ai" runtime={candidate.type}
                  id={candidate.type} label={candidate.label} selected={selected}
                  detail={t("deviceCount", { count: candidate.count })} onSelect={() => toggleType(candidate.type)} />
              )
            })}
          </div>
          {visibleCandidates.length === 0 && !fixedProjectIssue ? <p className="text-xs text-muted-foreground">{fixedProject ? t("noAgentsForProject") : t("noAgents")}</p> : null}

          {selectedTypes.length > 0 ? (
            <div className="mt-4" data-slot="new-session-config">
              <div className="mb-1.5 flex items-center gap-2 text-xs text-muted-foreground">
                <span>{t("modelAndEffort")}</span>
                {fromTeam ? <span className="text-[11px]">{t("modelAndEffortDiscussion")}</span> : null}
              </div>
              <div className="space-y-2">
                {selectedTypes.map((type) => {
                  const candidate = visibleCandidates.find((item) => item.type === type)
                  const catalog = catalogs[type]
                  const config = configs[type]
                  const invalidChoice = config?.explicit && catalog && !selectionIdForModelCatalog(
                    { models: catalog.models } as never, config.model, config.effort)
                  const reasoning = catalog && config ? enabledReasoning(catalog.models, config.model) : []
                  return (
                    <div key={type} data-slot="new-session-ai-config" data-ai={type} className="rounded-xl border bg-card px-3 py-2.5">
                      <div className="mb-1.5 flex items-center gap-2">
                        <span className="flex size-6 items-center justify-center [&>svg]:size-5">
                          <SessionAgentIcon runtime={type} runtimeType={type} colored />
                        </span>
                        <b className="min-w-0 truncate text-[13px] font-semibold">{candidate?.label ?? type}</b>
                        {invalidChoice ? <span className="text-xs text-destructive">已选模型或思考强度不可用，请重新选择</span> : null}
                        {catalog?.error ? <span className="ml-auto text-[11px] text-destructive">{t("catalogFailed")} · {catalog.error}</span> : null}
                        <button type="button" className="ml-auto text-xs text-primary" onClick={reloadModels}>刷新模型</button>
                      </div>
                      <div className="mt-1.5 flex flex-wrap items-center gap-2.5">
                        <span className="w-[60px] shrink-0 text-xs text-muted-foreground">{t("modelLabel")}</span>
                        <select
                          data-slot="new-session-model"
                          aria-label={`${candidate?.label ?? type} ${t("modelLabel")}`}
                          className="h-[30px] min-w-[180px] max-w-full rounded-lg border bg-background px-2 text-[13px] outline-none focus:border-[#3b5bdb] disabled:opacity-60"
                          onFocus={() => reloadModels()}
                          title={[catalog?.source, catalog?.fetchedAt, catalog?.stale ? "缓存待确认" : ""].filter(Boolean).join(" · ")}
                          value={invalidChoice ? "" : config?.model ?? ""}
                          disabled={!catalog || catalog.models.length === 0}
                          onChange={(event) => {
                            const modelId = event.target.value
                            const choices = enabledReasoning(catalog?.models ?? [], modelId)
                            setConfigs((current) => ({
                              ...current,
                              [type]: {
                                explicit: true,
                                model: modelId,
                                effort: choices.find((item) => item.default)?.id ?? choices[0]?.id ?? "",
                                speakMode: current[type]?.speakMode ?? "active",
                              },
                            }))
                          }}
                        >
                          {invalidChoice ? <option disabled value="">请重新选择模型</option> : null}
                          {!catalog ? <option value="">{t("loadingModels")}</option> : null}
                          {catalog && catalog.models.length === 0 ? <option value="">{t("noModels")}</option> : null}
                          {catalog?.models.map((item) => (
                            <option key={item.id} value={item.id} disabled={item.metadata?.enabled === false}>
                              {item.group?.displayName ? `${item.group.displayName} · ` : ""}{item.displayName || item.id}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div className="mt-1.5 flex flex-wrap items-center gap-2.5">
                        <span className="w-[60px] shrink-0 text-xs text-muted-foreground">{t("effortLabel")}</span>
                        {reasoning.length > 0 && config ? (
                          <TeamEffortSlider
                            values={reasoning.map((item) => ({ id: item.id, label: item.displayName || item.id }))}
                            value={config.effort}
                            ariaLabel={`${candidate?.label ?? type} ${t("effortLabel")}`}
                            onChange={(effort) => setConfigs((current) => ({
                              ...current,
                              [type]: { ...(current[type] ?? config), effort, explicit: true },
                            }))}
                          />
                        ) : (
                          <span className="text-xs text-muted-foreground">{catalog?.models.length ? t("noEffort") : "—"}</span>
                        )}
                      </div>
                      {fromTeam ? (
                        <div className="mt-1.5">
                          <div className="flex flex-wrap items-center gap-2.5">
                            <span className="w-[60px] shrink-0 text-xs text-muted-foreground">{t("speakModeLabel")}</span>
                            <div className="inline-flex rounded-lg bg-muted p-[3px]">
                              {SPEAK_MODES.map((mode) => (
                                <button
                                  key={mode}
                                  type="button"
                                  data-slot="new-session-speak-mode"
                                  data-mode={mode}
                                  title={tTeam(speakModeDescriptionKey(mode) as never)}
                                  className={`rounded-md px-2.5 py-[3px] text-xs ${config?.speakMode === mode ? "bg-background font-semibold text-foreground shadow-sm" : "text-muted-foreground"}`}
                                  onClick={() => setConfigs((current) => ({
                                    ...current,
                                    [type]: { ...(current[type] ?? defaultConfig(catalog?.models ?? [])), speakMode: mode },
                                  }))}
                                >
                                  {speakModeLabel(mode, (key) => tTeam(key as never))}
                                </button>
                              ))}
                            </div>
                          </div>
                          <p className="mt-1 pl-[70px] text-xs text-muted-foreground">
                            {tTeam(speakModeDescriptionKey(config?.speakMode ?? "active") as never)}
                          </p>
                        </div>
                      ) : null}
                    </div>
                  )
                })}
              </div>
            </div>
          ) : null}
        </section>
      ) : null}

      {step === 2 ? (
        <section>
          <h2 className="mb-1 text-sm font-semibold">{t("chooseDevice")}</h2>
          <p className="mb-3 text-xs text-muted-foreground">{t("chooseDeviceHint")}</p>
          <div className="grid gap-2 sm:grid-cols-2">
            {targetConnectors.map((connector) => {
              const online = connector.status === "online"
              return (
                <button
                  key={connector.id}
                  type="button"
                  data-slot="new-session-device"
                  data-connector={connector.id}
                  disabled={!online}
                  className={`flex items-center gap-2 rounded-xl border p-3 text-left disabled:cursor-not-allowed disabled:opacity-45 ${connectorId === connector.id ? "border-[#3b5bdb] bg-[#edf1fd] dark:border-[#6d8ef0] dark:bg-[#3b5bdb]/15" : "bg-card"}`}
                  onClick={() => { setConnectorId(connector.id); setSelectedPath(null) }}
                >
                  <span className={`size-2 rounded-full ${online ? "bg-emerald-600" : "bg-muted-foreground/40"}`} />
                  <span className="min-w-0 flex-1 truncate">{connector.name}</span>
                  {!online ? <span className="text-[11px] text-muted-foreground">{t("offline")}</span> : null}
                </button>
              )
            })}
          </div>
          {targetConnectors.length === 0 ? <p className="text-xs text-muted-foreground">{t("noDevices")}</p> : null}
        </section>
      ) : null}

      {step === 3 ? (
        <section>
          <h2 className="mb-1 text-sm font-semibold">{t("chooseFolder")}</h2>
          <p className="mb-3 text-xs text-muted-foreground">{t("chooseFolderHint")}</p>
          <div className="mb-1.5 flex flex-wrap items-center gap-1 text-xs text-muted-foreground" data-slot="folder-breadcrumb">
            {crumbs.map((crumb, index) => (
              <React.Fragment key={`${crumb.path}-${index}`}>
                {index > 0 ? <ChevronRight className="size-3" aria-hidden="true" /> : null}
                <button
                  type="button"
                  className="text-[#3b5bdb] hover:underline dark:text-[#8aa6f5]"
                  onClick={() => { setSelectedPath(null); void loadDir(crumb.path) }}
                >
                  {crumb.label}
                </button>
              </React.Fragment>
            ))}
          </div>
          <div className="overflow-hidden rounded-xl border bg-card" data-slot="folder-list">
            {upPath ? (
              <button type="button" data-slot="folder-up" className="flex w-full items-center gap-2 border-b px-3 py-2.5 text-left text-[13px] text-muted-foreground hover:bg-muted" onClick={startFromParent}>
                <ArrowUp className="size-4" aria-hidden="true" />
                {t("parentFolder")}
              </button>
            ) : null}
            {dirLoading || dirConnector.current !== effectiveConnectorId ? (
              <div className="flex items-center gap-2 px-3 py-4 text-xs text-muted-foreground"><Loader2 className="size-4 animate-spin" aria-hidden="true" />{t("loadingFolders")}</div>
            ) : dirError ? (
              <div role="alert" className="px-3 py-4 text-xs text-destructive">
                {dirError}
                <button type="button" className="ml-2 text-primary" onClick={() => void loadDir(browsePath || "~")}>重试</button>
              </div>
            ) : (
              <>
                {entries.filter((entry) => entry.type === "directory" && !entry.name.startsWith(".")).map((entry) => {
                  const git = gitDirs[entry.path] === true
                  return (
                    <button
                      key={entry.path}
                      type="button"
                      data-slot="folder-entry"
                      data-path={entry.path}
                      data-git={git ? "true" : "false"}
                      className={`flex w-full items-center gap-2 border-b px-3 py-2.5 text-left text-[13px] last:border-b-0 ${selectedPath === entry.path ? "bg-[#edf1fd] dark:bg-[#3b5bdb]/15" : "hover:bg-muted"}`}
                      onClick={() => setSelectedPath(entry.path)}
                      onDoubleClick={() => { setSelectedPath(entry.path); void loadDir(entry.path) }}
                    >
                      {git ? <FolderGit2 className="size-4 shrink-0 text-[#e8590c]" aria-hidden="true" /> : <Folder className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />}
                      <span className="min-w-0 flex-1 truncate">{entry.name}</span>
                      {git ? <span className="text-[11px] text-[#e8590c]">{t("gitRepo")}</span> : null}
                    </button>
                  )
                })}
                {entries.filter((entry) => entry.type === "directory" && !entry.name.startsWith(".")).length === 0 ? (
                  <p className="px-3 py-4 text-xs text-muted-foreground">{t("noSubfolders")}</p>
                ) : null}
                <button
                  type="button"
                  data-slot="folder-use-current"
                  className="flex w-full items-center gap-2 px-3 py-2.5 text-left text-[13px] text-[#3b5bdb] hover:bg-muted dark:text-[#8aa6f5]"
                  onClick={() => setSelectedPath(browsePath)}
                >
                  <Check className="size-4" aria-hidden="true" />
                  {t("useCurrentFolder")}
                </button>
              </>
            )}
          </div>
          <label className="mt-3 block text-xs">新建文件夹名称
            <input className="mt-1 block w-full rounded-lg border bg-background p-2" disabled={makingFolder}
              value={folderName} onChange={event => setFolderName(event.target.value)} placeholder="可选，留空使用所选目录" />
          </label>
          {error ? <p role="alert" className="text-xs text-destructive">{error}</p> : null}
          <p className="mt-1.5 text-[11px] text-muted-foreground" data-slot="folder-note">
            {!selectedPath
              ? t("folderClickHint")
              : selectedGit
                ? selectedTypes.length > 1 ? t("gitGroupNote") : t("gitSingleNote")
                : selectedTypes.length > 1 ? t("plainGroupNote") : t("plainSingleNote")}
          </p>
          {selectedPath ? <p className="mt-0.5 text-[11px] text-muted-foreground">{selectedPath}</p> : null}
        </section>
      ) : null}

      {step === 4 ? (
        <section className="space-y-3">
          <div>
            <h2 className="mb-1 text-sm font-semibold">
              {t("messageTitle")}
              {fixedProject ? <span className="ml-2 text-xs font-normal text-muted-foreground">{t("projectFixed", { name: fixedProject.name })}</span> : null}
              {fixedProject ? (
                <button
                  type="button"
                  data-slot="new-session-change-location"
                  className="ml-2 text-xs font-normal text-[#3b5bdb] disabled:opacity-40"
                  disabled={creating}
                  onClick={changeLocation}
                >
                  {t("changeLocation")}
                </button>
              ) : null}
            </h2>
            <textarea
              data-slot="new-session-message"
              className="min-h-32 w-full rounded-xl border bg-card px-3 py-2 text-sm outline-none focus:border-ring"
              placeholder={t("messagePlaceholder")}
              value={text}
              onChange={(event) => setText(event.target.value)}
            />
          </div>
          <div className="rounded-xl border bg-card px-3 py-2 text-xs text-muted-foreground" data-slot="new-session-summary">
            {selectedTypes.map((type) => visibleCandidates.find((candidate) => candidate.type === type)?.label ?? type).join(" + ")}
            {fixedProject ? ` · ${fixedProject.name}` : selectedPath ? ` · ${selectedPath}` : ""}
          </div>
          {error ? <p className="text-xs text-destructive">{error}</p> : null}
        </section>
      ) : null}

      <div className="mt-5 flex items-center justify-between">
        <button className="text-[13px] text-muted-foreground disabled:opacity-40" disabled={stepPosition <= 0 || creating} onClick={goBack} aria-busy={makingFolder}>{t("previous")}</button>
        {step < 4 ? (
          <button className="rounded-lg bg-primary px-4 py-2 text-[13px] text-primary-foreground disabled:opacity-40" disabled={!canNext || makingFolder} onClick={goNext}>{t("next")}</button>
        ) : (
          <button className="rounded-lg bg-primary px-4 py-2 text-[13px] text-primary-foreground disabled:opacity-40" disabled={!canNext} onClick={() => void create()}>{creating ? t("creating") : t("create")}</button>
        )}
      </div>
    </div>
  )
}
