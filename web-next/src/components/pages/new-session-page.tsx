"use client"

import * as React from "react"
import { useTranslations } from "next-intl"
import { toast } from "sonner"

import { useAiPreferences } from "@/features/ai-preferences"
import { useAuth } from "@/components/auth/auth-context"
import { SessionAgentIcon } from "@/components/sidebar/session-agent-icon"
import { useWorkspace } from "@/components/workspace-context"
import { dashboardApi } from "@/features/dashboard/api"
import type { DeviceRuntimeView } from "@/features/dashboard/types"
import type { ProtocolModelItem } from "@/generated/protocol/v1_2/model-catalog-response"
import { ApiError } from "@/lib/api/errors"

type Step = 1 | 2 | 3 | 4

const STEPS: Step[] = [1, 2, 3, 4]

export function NewSessionPage({ projectId }: { projectId?: string }) {
  const t = useTranslations("pages.newSession")
  const { connectors, projects, openSession, refreshData, navigate } = useWorkspace()
  const { session: authSession } = useAuth()
  const token = authSession?.accessToken ?? ""

  const { preferences } = useAiPreferences(token)
  const [step, setStep] = React.useState<Step>(1)
  const [runtimes, setRuntimes] = React.useState<Record<string, DeviceRuntimeView[]>>({})
  const [runtimeType, setRuntimeType] = React.useState<string | null>(null)
  const [connectorId, setConnectorId] = React.useState<string | null>(null)
  const [selectedProjectId, setSelectedProjectId] = React.useState<string | null>(projectId ?? null)
  const [models, setModels] = React.useState<ProtocolModelItem[]>([])
  const [model, setModel] = React.useState("")
  const [text, setText] = React.useState("")
  const [creating, setCreating] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)

  React.useEffect(() => {
    if (!token) return
    let alive = true
    void Promise.all(
      connectors.filter((connector) => connector.status === "online").map(async (connector) => {
        try {
          const data = await dashboardApi.getConnectorRuntimes(token, connector.id)
          return [connector.id, (data.runtimes ?? []).filter((runtime) => runtime.present !== false)] as const
        } catch {
          return [connector.id, []] as const
        }
      }),
    ).then((rows) => { if (alive) setRuntimes(Object.fromEntries(rows)) })
    return () => { alive = false }
  }, [connectors, token])

  const candidates = React.useMemo(() => {
    const seen = new Map<string, { type: string; label: string; count: number }>()
    for (const connector of connectors) {
      for (const runtime of runtimes[connector.id] ?? []) {
        const type = runtime.runtimeType || runtime.runtimeId
        const current = seen.get(type)
        if (current) current.count += 1
        else seen.set(type, { type, label: runtime.typeDisplayName || runtime.displayName || type, count: 1 })
      }
    }
    return [...seen.values()]
  }, [connectors, runtimes])

  React.useEffect(() => {
    if (preferences.defaultRuntime && candidates.some((candidate) => candidate.type === preferences.defaultRuntime)) setRuntimeType((current) => current ?? preferences.defaultRuntime)
  }, [preferences.defaultRuntime, candidates])

  const targetConnectors = React.useMemo(
    () => connectors.filter((connector) => (runtimes[connector.id] ?? []).some((runtime) => (runtime.runtimeType || runtime.runtimeId) === runtimeType)),
    [connectors, runtimes, runtimeType],
  )

  const targetProjects = React.useMemo(
    () => projects.filter((project) => project.connectorId === connectorId),
    [projects, connectorId],
  )

  const selectedRuntime = React.useMemo(() => {
    if (!connectorId || !runtimeType) return null
    return (runtimes[connectorId] ?? []).find((runtime) => (runtime.runtimeType || runtime.runtimeId) === runtimeType) ?? null
  }, [runtimes, connectorId, runtimeType])

  React.useEffect(() => {
    if (!token || !connectorId || !selectedRuntime) { setModels([]); setModel(""); return }
    let alive = true
    dashboardApi
      .getConnectorRuntimeModelCatalog(token, connectorId, selectedRuntime.runtimeId)
      .then((data) => {
        if (!alive) return
        const list = data.catalog?.models ?? []
        setModels(list)
        setModel((current) => current || list.find((item) => item.default)?.selectionId || list.find((item) => item.default)?.id || list[0]?.selectionId || list[0]?.id || "")
      })
      .catch(() => { if (alive) { setModels([]); setModel("") } })
    return () => { alive = false }
  }, [token, connectorId, selectedRuntime])

  React.useEffect(() => {
    if (projectId) setSelectedProjectId(projectId)
  }, [projectId])

  const canNext = step === 1 ? Boolean(runtimeType) : step === 2 ? Boolean(connectorId) : step === 3 ? Boolean(selectedProjectId) : Boolean(text.trim()) && !creating
  const next = () => {
    setError(null)
    if (step === 1 && runtimeType) {
      const first = connectors.find((connector) => (runtimes[connector.id] ?? []).some((runtime) => (runtime.runtimeType || runtime.runtimeId) === runtimeType))
      if (first) setConnectorId((current) => current ?? first.id)
    }
    setStep((current) => (current < 4 ? (current + 1) as Step : current))
  }
  const back = () => setStep((current) => (current > 1 ? (current - 1) as Step : current))

  const create = async () => {
    if (!token || !connectorId || !selectedRuntime || !selectedProjectId || !text.trim() || creating) return
    const project = projects.find((item) => item.id === selectedProjectId)
    if (!project) return
    setCreating(true)
    setError(null)
    try {
      const created = await dashboardApi.createAndStartSession(token, {
        connectorId,
        projectId: selectedProjectId,
        runtime: selectedRuntime.runtimeType || selectedRuntime.runtimeId,
        runtimeId: selectedRuntime.runtimeId,
        title: text.trim().slice(0, 40),
        cwd: project.workspacePath,
        content: text.trim(),
        clientMessageId: crypto.randomUUID(),
        ...(model ? { selections: { model } } : {}),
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

  return (
    <div className="mx-auto w-full max-w-[760px] px-6 py-5 pb-20">
      <div className="mb-4 flex items-center gap-2">
        <button className="text-sm text-muted-foreground hover:text-foreground" onClick={() => navigate("home")}>{t("back")}</button>
        <h1 className="text-[15px] font-semibold">{t("title")}</h1>
      </div>

      <div className="mb-5 flex items-center justify-center gap-1.5 text-xs text-muted-foreground">
        {STEPS.map((item, index) => (
          <React.Fragment key={item}>
            <span className={`flex items-center gap-1.5 ${step === item ? "text-foreground" : step > item ? "text-emerald-700" : ""}`}>
              <span className={`flex size-5 items-center justify-center rounded-full ${step === item ? "bg-foreground text-background" : step > item ? "bg-emerald-600 text-white" : "bg-muted"}`}>{step > item ? "✓" : item}</span>
              <span className="hidden sm:inline">{t(`step${item}`)}</span>
            </span>
            {index < STEPS.length - 1 ? <span className="h-px w-6 bg-border" /> : null}
          </React.Fragment>
        ))}
      </div>

      {step === 1 ? (
        <section>
          <h2 className="mb-1 text-sm font-semibold">{t("chooseAi")}</h2>
          <p className="mb-3 text-xs text-muted-foreground">{t("chooseAiHint")}</p>
          <div className="grid gap-3 sm:grid-cols-3">
            {candidates.map((candidate) => (
              <button
                key={candidate.type}
                className={`flex flex-col items-center gap-2 rounded-xl border p-4 ${runtimeType === candidate.type ? "border-blue-600 bg-blue-50/60" : "bg-card hover:border-[#d6d6cf]"}`}
                onClick={() => { setRuntimeType(candidate.type); setConnectorId(null); setSelectedProjectId(null) }}
              >
                <span className="flex size-14 items-center justify-center [&>svg]:size-11">
                  <SessionAgentIcon runtime={candidate.type} runtimeType={candidate.type} colored />
                </span>
                <span className="font-medium">{candidate.label}</span>
                <span className="text-xs text-muted-foreground">{t("deviceCount", { count: candidate.count })}</span>
              </button>
            ))}
          </div>
          {candidates.length === 0 ? <p className="text-xs text-muted-foreground">{t("noAgents")}</p> : null}
        </section>
      ) : null}

      {step === 2 ? (
        <section>
          <h2 className="mb-1 text-sm font-semibold">{t("chooseDevice")}</h2>
          <p className="mb-3 text-xs text-muted-foreground">{t("chooseDeviceHint")}</p>
          <div className="grid gap-2 sm:grid-cols-2">
            {targetConnectors.map((connector) => (
              <button
                key={connector.id}
                className={`flex items-center gap-2 rounded-xl border p-3 text-left ${connectorId === connector.id ? "border-blue-600 bg-blue-50/60" : "bg-card"}`}
                onClick={() => { setConnectorId(connector.id); setSelectedProjectId(null) }}
              >
                <span className={`size-2 rounded-full ${connector.status === "online" ? "bg-emerald-600" : "bg-muted-foreground/40"}`} />
                <span className="min-w-0 flex-1 truncate">{connector.name}</span>
              </button>
            ))}
          </div>
          {targetConnectors.length === 0 ? <p className="text-xs text-muted-foreground">{t("noDevices")}</p> : null}
        </section>
      ) : null}

      {step === 3 ? (
        <section>
          <h2 className="mb-1 text-sm font-semibold">{t("chooseFolder")}</h2>
          <p className="mb-3 text-xs text-muted-foreground">{t("chooseFolderHint")}</p>
          <div className="overflow-hidden rounded-xl border bg-card">
            {targetProjects.map((project) => (
              <button
                key={project.id}
                className={`flex w-full items-center gap-2 border-b px-3 py-2.5 text-left text-[13px] last:border-b-0 ${selectedProjectId === project.id ? "bg-blue-50/60" : "hover:bg-muted"}`}
                onClick={() => setSelectedProjectId(project.id)}
              >
                <span className="min-w-0 flex-1 truncate">{project.name}</span>
                <span className="max-w-[55%] truncate text-xs text-muted-foreground">{project.workspacePath}</span>
              </button>
            ))}
          </div>
          {targetProjects.length === 0 ? <p className="text-xs text-muted-foreground">{t("noFolders")}</p> : null}
        </section>
      ) : null}

      {step === 4 ? (
        <section className="space-y-3">
          <div>
            <h2 className="mb-1 text-sm font-semibold">{t("modelTitle")}</h2>
            <select className="h-9 w-full rounded-lg border bg-background px-2 text-[13px]" value={model} onChange={(event) => setModel(event.target.value)}>
              {models.map((item) => <option key={item.id} value={item.selectionId ?? item.id}>{item.displayName}</option>)}
            </select>
          </div>
          <div>
            <h2 className="mb-1 text-sm font-semibold">{t("messageTitle")}</h2>
            <textarea
              className="min-h-32 w-full rounded-xl border bg-card px-3 py-2 text-sm outline-none focus:border-ring"
              placeholder={t("messagePlaceholder")}
              value={text}
              onChange={(event) => setText(event.target.value)}
            />
          </div>
          {error ? <p className="text-xs text-destructive">{error}</p> : null}
        </section>
      ) : null}

      <div className="mt-5 flex items-center justify-between">
        <button className="text-[13px] text-muted-foreground disabled:opacity-40" disabled={step === 1 || creating} onClick={back}>{t("previous")}</button>
        {step < 4 ? (
          <button className="rounded-lg bg-primary px-4 py-2 text-[13px] text-primary-foreground disabled:opacity-40" disabled={!canNext} onClick={next}>{t("next")}</button>
        ) : (
          <button className="rounded-lg bg-primary px-4 py-2 text-[13px] text-primary-foreground disabled:opacity-40" disabled={!canNext} onClick={() => void create()}>{creating ? t("creating") : t("create")}</button>
        )}
      </div>
    </div>
  )
}
