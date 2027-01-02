"use client"

import { AiChoiceCard } from "@/components/ai-choice-card"
import { ProjectEditorDialog } from "@/components/sidebar/project-editor-dialog"
import * as React from "react"
import { Pencil, Trash2 } from "lucide-react"
import { useTranslations } from "next-intl"
import { toast } from "sonner"

import { AiMark } from "@/components/ai-mark"
import { useAuth } from "@/components/auth/auth-context"
import { useWorkspace } from "@/components/workspace-context"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import type { ConnectorView } from "@/lib/demo-api"
import type { DeviceRuntimeView, ProjectView } from "@/features/dashboard/types"
import {
  SCHEDULE_PRESETS,
  browserTimezone,
  buildPresetSchedule,
  jobDisplayName,
  jobSessionTarget,
  latestOccurrence,
  nextRunLabel,
  nextRunParts,
  occurrenceNeedsAttention,
  presetForSchedule,
  scheduleLabel,
  type JobSchedule,
  type SchedulePreset,
  type ScheduledJob,
} from "@/features/scheduled-jobs/model"
import { apiClient } from "@/lib/api"

function errorText(cause: unknown): string {
  return cause instanceof Error ? cause.message : String(cause)
}

function runtimeLabel(runtime: DeviceRuntimeView | undefined): string {
  if (!runtime) return ""
  return runtime.name?.trim() || runtime.displayName || runtime.typeDisplayName || runtime.runtimeType
}

function deviceLabel(project: ProjectView, connector: ConnectorView | undefined): string {
  const device = connector?.name?.trim() || project.connectorId
  return `${device} · ${project.name}`
}

function deviceName(job: ScheduledJob, connectors: ConnectorView[], projects: ProjectView[]): string {
  const connector = connectors.find((item) => item.id === job.connectorId)
  if (connector) return connector.name
  const project = projects.find((item) => item.id === job.projectId)
  return project?.name ?? job.connectorId ?? ""
}

type DialogMode = { kind: "new" } | { kind: "edit"; job: ScheduledJob }

type DeviceOption = {
  project: ProjectView
  connector: ConnectorView | undefined
  runtimes: DeviceRuntimeView[]
}

export function TasksPage() {
  const t = useTranslations("tasks")
  const tr = React.useCallback(
    (key: string, values?: Record<string, string | number>) => t(key as never, values as never),
    [t],
  )
  const { session } = useAuth()
  const { projects, runtimes, connectors, openSession } = useWorkspace()
  const token = session?.accessToken ?? ""
  const [jobs, setJobs] = React.useState<ScheduledJob[]>([])
  const [loading, setLoading] = React.useState(true)
  const [error, setError] = React.useState("")
  const [busyJob, setBusyJob] = React.useState<string | null>(null)
  const [dialog, setDialog] = React.useState<DialogMode | null>(null)
  const [deleteTarget, setDeleteTarget] = React.useState<ScheduledJob | null>(null)
  const generation = React.useRef(0)

  const refresh = React.useCallback(async () => {
    if (!token) {
      setJobs([])
      setLoading(false)
      return
    }
    const turn = ++generation.current
    try {
      const rows = await apiClient.get<{ jobs: ScheduledJob[] }>("/scheduled-jobs", { token })
      if (turn === generation.current) {
        setJobs(Array.isArray(rows.jobs) ? rows.jobs : [])
        setError("")
      }
    } catch (cause) {
      if (turn === generation.current) setError(errorText(cause))
    } finally {
      if (turn === generation.current) setLoading(false)
    }
  }, [token])

  React.useEffect(() => {
    void refresh()
    const timer = window.setInterval(() => {
      void refresh()
    }, 15_000)
    return () => window.clearInterval(timer)
  }, [refresh])

  const runNow = async (job: ScheduledJob) => {
    if (busyJob) return
    setBusyJob(job.id)
    try {
      await apiClient.post(`/scheduled-jobs/${encodeURIComponent(job.id)}/run`, {}, { token })
      toast.success(tr("row.runQueued", { name: jobDisplayName(job) }))
      await refresh()
    } catch (cause) {
      toast.error(errorText(cause))
    } finally {
      setBusyJob(null)
    }
  }

  const toggleEnabled = async (job: ScheduledJob) => {
    if (busyJob) return
    setBusyJob(job.id)
    try {
      await apiClient.patch(`/scheduled-jobs/${encodeURIComponent(job.id)}`, { enabled: !job.enabled }, { token })
      toast.success(job.enabled ? tr("row.pausedToast") : tr("row.enabledToast"))
      await refresh()
    } catch (cause) {
      toast.error(errorText(cause))
    } finally {
      setBusyJob(null)
    }
  }

  const removeJob = async (job: ScheduledJob) => {
    if (busyJob) return
    setBusyJob(job.id)
    try {
      await apiClient.delete(`/scheduled-jobs/${encodeURIComponent(job.id)}`, { token })
      setDeleteTarget(null)
      toast.success(tr("row.deletedToast"))
      await refresh()
    } catch (cause) {
      toast.error(errorText(cause))
    } finally {
      setBusyJob(null)
    }
  }

  return (
    <div
      data-slot="tasks-page"
      className="flex min-h-0 flex-1 flex-col overflow-auto bg-[#f7f7f5] pb-14 max-[820px]:pb-[calc(56px+env(safe-area-inset-bottom))] min-[821px]:pb-0"
    >
      <div className="mx-auto w-full max-w-[900px] px-6 pb-10 pt-5 max-[820px]:px-3 max-[820px]:pb-6 max-[820px]:pt-3.5">
        <header className="mb-4 flex flex-wrap items-end gap-3">
          <div className="min-w-0 flex-1">
            <h1 className="text-[15px] font-semibold text-[#1c1c1a]">{t("title")}</h1>
            <p className="mt-0.5 text-[12px] text-[#85857e]">{t("description")}</p>
          </div>
          <button
            type="button"
            data-slot="tasks-new"
            className="inline-flex h-8 items-center justify-center rounded-lg border border-[#1c1c1a] bg-[#1c1c1a] px-3 text-[13px] font-medium text-white hover:bg-black"
            onClick={() => setDialog({ kind: "new" })}
          >
            {t("new")}
          </button>
        </header>

        {error ? (
          <p role="alert" className="mb-3 rounded-lg border border-[#f3c9c9] bg-[#fdeeee] px-3 py-2 text-[12px] text-[#b42b2b]">
            {error}
          </p>
        ) : null}

        <div data-slot="tasks-list" className="overflow-hidden rounded-xl border border-[#e6e6e1] bg-white">
          {loading && jobs.length === 0 ? (
            <p role="status" className="px-4 py-10 text-center text-[12px] text-[#85857e]">
              {t("loading")}
            </p>
          ) : jobs.length === 0 ? (
            <p className="px-4 py-10 text-center text-[12px] text-[#85857e]">{t("empty")}</p>
          ) : (
            jobs.map((job) => {
              const runtime = runtimes.find((item) => item.runtimeId === job.runtimeId && item.connectorId === job.connectorId)
              const when = scheduleLabel(job.schedule, tr)
              const next = nextRunParts(job.nextRunAt, job.schedule.timezone)
              const nextText = job.enabled
                ? next
                  ? t("row.next", { time: nextRunLabel(next, tr) })
                  : t("row.noNext")
                : t("row.paused")
              const device = deviceName(job, connectors, projects) || t("row.unknownDevice")
              const latest = latestOccurrence(job)
              const attention = latest && occurrenceNeedsAttention(latest.state) ? latest : null
              const busy = busyJob === job.id
              return (
                <div
                  key={job.id}
                  data-slot="task-row"
                  data-job-id={job.id}
                  className="flex w-full items-center gap-3 border-b border-[#e6e6e1] px-4 py-3 last:border-b-0"
                >
                  <AiMark
                    runtimeId={job.runtimeId ?? null}
                    runtimeType={job.runtime ?? runtime?.runtimeType ?? null}
                    size={30}
                  />
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-[14px] font-medium text-[#1c1c1a]" data-slot="task-name">
                      {jobDisplayName(job)}
                    </div>
                    <div className="mt-0.5 flex min-w-0 items-center gap-1.5 text-[12px] text-[#85857e]">
                      <span className="min-w-0 truncate" data-slot="task-meta">
                        {when} · {device} · {nextText}
                      </span>
                      {attention ? (
                        <span
                          data-slot="task-attention"
                          className="inline-flex shrink-0 items-center gap-1 rounded-full bg-[#fdeeee] px-[7px] py-0.5 text-[11px] leading-[16px] text-[#b42b2b]"
                        >
                          <span className="size-[6px] rounded-full bg-[#d93b3b]" aria-hidden="true" />
                          {tr(`occurrence.${attention.state}`)}
                        </span>
                      ) : null}
                    </div>
                    {attention?.error && <p className="break-words text-xs text-destructive">{attention.error}</p>}
                    {latest?.sessionId && <button type="button" className="text-xs text-primary" onClick={() => openSession(latest.sessionId!)}>打开执行会话</button>}
                  </div>

                  <button
                    type="button"
                    data-slot="task-run"
                    className="inline-flex h-7 shrink-0 items-center justify-center rounded-lg border border-transparent px-2.5 text-[12px] text-[#1c1c1a] hover:bg-[#f2f2ef] disabled:opacity-40"
                    disabled={busy}
                    onClick={() => void runNow(job)}
                  >
                    {busy ? t("row.running") : t("row.run")}
                  </button>

                  <button
                    type="button"
                    role="switch"
                    aria-checked={job.enabled}
                    aria-label={job.enabled ? t("row.disable") : t("row.enable")}
                    data-slot="task-switch"
                    data-enabled={job.enabled ? "true" : "false"}
                    disabled={busy}
                    className={`relative h-[22px] w-[38px] shrink-0 rounded-full transition-colors disabled:opacity-40 ${
                      job.enabled ? "bg-[#1f9d55]" : "bg-[#d8d8d2]"
                    }`}
                    onClick={() => void toggleEnabled(job)}
                  >
                    <span
                      className={`absolute top-[3px] size-4 rounded-full bg-white shadow-[0_1px_2px_rgba(0,0,0,0.2)] transition-all ${
                        job.enabled ? "left-[19px]" : "left-[3px]"
                      }`}
                    />
                  </button>

                  <DropdownMenu>
                    <DropdownMenuTrigger asChild>
                      <button
                        type="button"
                        aria-label={t("row.menu")}
                        data-slot="task-menu"
                        className="inline-flex size-8 shrink-0 items-center justify-center rounded-lg text-[#85857e] hover:bg-[#f2f2ef] hover:text-[#1c1c1a]"
                      >
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                          <circle cx="5" cy="12" r="1.6" />
                          <circle cx="12" cy="12" r="1.6" />
                          <circle cx="19" cy="12" r="1.6" />
                        </svg>
                      </button>
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="end" className="w-[150px] rounded-xl border border-[#e6e6e1] bg-white p-1 shadow-[0_12px_36px_rgba(0,0,0,0.14)]">
                      <DropdownMenuItem
                        data-slot="task-edit"
                        className="flex h-8 items-center gap-2 rounded-lg px-2 text-[13px]"
                        onSelect={() => setDialog({ kind: "edit", job })}
                      >
                        <Pencil className="size-3.5 text-[#85857e]" />
                        {t("row.edit")}
                      </DropdownMenuItem>
                      <DropdownMenuSeparator className="my-1 h-px bg-[#e6e6e1]" />
                      <DropdownMenuItem
                        variant="destructive"
                        data-slot="task-delete"
                        className="flex h-8 items-center gap-2 rounded-lg px-2 text-[13px] text-[#b42b2b]"
                        onSelect={() => setDeleteTarget(job)}
                      >
                        <Trash2 className="size-3.5" />
                        {t("row.delete")}
                      </DropdownMenuItem>
                    </DropdownMenuContent>
                  </DropdownMenu>
                </div>
              )
            })
          )}
        </div>
      </div>

      {dialog ? (
        <TaskDialog
          mode={dialog}
          token={token}
          projects={projects}
          runtimes={runtimes}
          connectors={connectors}
          onClose={() => setDialog(null)}
          onSaved={async () => {
            setDialog(null)
            await refresh()
          }}
        />
      ) : null}

      {deleteTarget ? (
        <ConfirmDelete
          job={deleteTarget}
          busy={busyJob === deleteTarget.id}
          onCancel={() => setDeleteTarget(null)}
          onConfirm={() => void removeJob(deleteTarget)}
        />
      ) : null}
    </div>
  )
}

function TaskDialog({
  mode,
  token,
  projects,
  runtimes,
  connectors,
  onClose,
  onSaved,
}: {
  mode: DialogMode
  token: string
  projects: ProjectView[]
  runtimes: DeviceRuntimeView[]
  connectors: ConnectorView[]
  onClose: () => void
  onSaved: () => Promise<void>
}) {
  const t = useTranslations("tasks")
  const tr = React.useCallback(
    (key: string, values?: Record<string, string | number>) => t(key as never, values as never),
    [t],
  )
  const timezone = React.useMemo(() => browserTimezone(), [])
  const editing = mode.kind === "edit" ? mode.job : null
  const sessionBound = jobSessionTarget(editing)
  const { createProject, updateProject } = useWorkspace()
  const [adding, setAdding] = React.useState(false)

  const deviceOptions = React.useMemo<DeviceOption[]>(() => {
    return projects
      .map((project) => {
        const connector = connectors.find((item) => item.id === project.connectorId)
        const available = runtimes.filter((item) => item.connectorId === project.connectorId)
        return { project, connector, runtimes: available }
      })
      .filter((option) => option.runtimes.length > 0)
  }, [connectors, projects, runtimes])

  const matchingPreset = editing ? presetForSchedule(editing.schedule) : null
  const initialProject = deviceOptions.find((option) => option.project.id === editing?.projectId) ?? deviceOptions[0]
  const initialRuntime =
    initialProject?.runtimes.find((item) => item.runtimeId === editing?.runtimeId) ??
    initialProject?.runtimes[0]
  const [name, setName] = React.useState(editing ? jobDisplayName(editing) : "")
  const [content, setContent] = React.useState(editing?.content ?? "")
  const [projectId, setProjectId] = React.useState(initialProject?.project.id ?? "")
  const [runtimeId, setRuntimeId] = React.useState(initialRuntime?.runtimeId ?? "")
  const [presetKey, setPresetKey] = React.useState<string>(
    matchingPreset ?? (editing ? "current" : "daily-0900"),
  )
  const [error, setError] = React.useState("")
  const [saving, setSaving] = React.useState(false)
  const nameRef = React.useRef<HTMLInputElement | null>(null)

  React.useEffect(() => {
    nameRef.current?.focus()
  }, [])

  React.useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !saving && !adding) onClose()
    }
    window.addEventListener("keydown", handler)
    return () => window.removeEventListener("keydown", handler)
  }, [onClose, saving, adding])

  const selectedProject = deviceOptions.find((option) => option.project.id === projectId)
  const runtimeOptions = selectedProject?.runtimes ?? []
  const currentSchedule = editing?.schedule
  const currentLabel = currentSchedule ? scheduleLabel(currentSchedule, tr) : ""

  const changeProject = (nextId: string) => {
    setProjectId(nextId)
    const option = deviceOptions.find((item) => item.project.id === nextId)
    if (option && !option.runtimes.some((item) => item.runtimeId === runtimeId)) {
      setRuntimeId(option.runtimes[0]?.runtimeId ?? "")
    }
  }

  const save = async () => {
    if (saving) return
    if (!name.trim()) {
      setError(t("dialog.requiredName"))
      nameRef.current?.focus()
      return
    }
    if (!content.trim()) {
      setError(t("dialog.requiredInstruction"))
      return
    }
    if (!sessionBound && (!projectId || !runtimeOptions.some(r => r.runtimeId === runtimeId))) {
      setError(t("dialog.requiredTarget"))
      return
    }
    const preset = SCHEDULE_PRESETS.find((item) => item.key === presetKey)
    const schedule: JobSchedule = sessionBound && presetKey === "current" && currentSchedule
      ? currentSchedule
      : preset
        ? buildPresetSchedule(preset, currentSchedule?.timezone ?? timezone)
        : currentSchedule ?? buildPresetSchedule(SCHEDULE_PRESETS[0] as SchedulePreset, timezone)
    setSaving(true)
    setError("")
    try {
      const body = {
        name: name.trim() || null,
        content: content.trim(),
        schedule,
        ...(sessionBound
          ? { sessionId: editing?.sessionId }
          : { projectId, runtimeId, selections: projectId === editing?.projectId && runtimeId === editing?.runtimeId ? editing.selections ?? {} : {} }),
      }
      if (editing) {
        await apiClient.put(`/scheduled-jobs/${encodeURIComponent(editing.id)}`, body, { token })
      } else {
        await apiClient.post("/scheduled-jobs", body, { token })
      }
      toast.success(tr("dialog.saved"))
      await onSaved()
    } catch (cause) {
      setError(errorText(cause))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div
      data-slot="task-dialog-mask"
      className="fixed inset-0 z-[45] flex items-center justify-center bg-[rgba(20,20,18,0.32)] p-4"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !saving) onClose()
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="task-dialog-title"
        data-slot="task-dialog"
        className="w-[420px] max-h-[92dvh] overflow-y-auto max-w-full rounded-[14px] bg-white p-[20px] shadow-[0_20px_50px_rgba(0,0,0,0.2)] max-[820px]:w-full"
      >
        <h2 id="task-dialog-title" className="text-[15px] font-semibold text-[#1c1c1a]">
          {editing ? t("dialog.editTitle") : t("dialog.newTitle")}
        </h2>

        <div className="mt-3">
          <label className="mb-3 block">
            <span className="mb-1 block text-[12px] text-[#85857e]">{t("dialog.name")}</span>
            <input
              ref={nameRef}
              data-slot="task-name-input"
              value={name}
              maxLength={120}
              placeholder={t("dialog.namePlaceholder")}
              onChange={(event) => setName(event.target.value)}
              className="h-[34px] w-full rounded-lg border border-[#d6d6cf] bg-white px-2.5 text-[13px] outline-none focus:border-[#3b5bdb]"
            />
          </label>

          {sessionBound ? (
            <div className="mb-3 rounded-lg border border-[#e6e6e1] bg-[#f7f7f5] px-3 py-2 text-[12px] leading-[1.5] text-[#85857e]" data-slot="task-session-target">
              {t("dialog.sessionTarget")}
            </div>
          ) : (
            <>
              <div className="mb-3">
                <span className="mb-1 block text-[12px] text-[#85857e]">{t("dialog.ai")}</span>
                <div className="grid grid-cols-3 gap-2" data-slot="task-ai-select">
                  {runtimeOptions.map(r => <AiChoiceCard key={r.runtimeId} runtime={r.runtimeType}
                    id={r.runtimeId} label={runtimeLabel(r)} selected={runtimeId===r.runtimeId}
                    onSelect={() => setRuntimeId(r.runtimeId)} />)}
                </div>
              </div>
              <button type="button" className="float-right text-xs text-primary" onClick={() => setAdding(true)}>＋ 新建项目</button>
              {adding && <ProjectEditorDialog editor={{mode:"create"}} connectors={connectors} projects={projects}
                preferredConnectorId={selectedProject?.connector?.id} onOpenChange={setAdding} onUpdate={updateProject}
                onCreate={async payload => {
                  const p = await createProject(payload)
                  if (p) {
                    setProjectId(p.id)
                    setRuntimeId(runtimes.find(r => r.connectorId === p.connectorId)?.runtimeId ?? "")
                  }
                  return p
                }} />}
              <label className="mb-3 block">
                <span className="mb-1 block text-[12px] text-[#85857e]">{t("dialog.device")}</span>
                <select
                  data-slot="task-device-select"
                  value={projectId}
                  onChange={(event) => changeProject(event.target.value)}
                  className="h-[34px] w-full rounded-lg border border-[#d6d6cf] bg-white px-2 text-[13px] outline-none focus:border-[#3b5bdb]"
                >
                  {deviceOptions.length === 0 ? <option value="">{t("dialog.noTargets")}</option> : null}
                  {deviceOptions.map((option) => (
                    <option key={option.project.id} value={option.project.id}>
                      {deviceLabel(option.project, option.connector)}
                    </option>
                  ))}
                </select>
              </label>
            </>
          )}

          <label className="mb-3 block">
            <span className="mb-1 block text-[12px] text-[#85857e]">{t("dialog.time")}</span>
            <select
              data-slot="task-time-select"
              value={presetKey}
              onChange={(event) => setPresetKey(event.target.value)}
              className="h-[34px] w-full rounded-lg border border-[#d6d6cf] bg-white px-2 text-[13px] outline-none focus:border-[#3b5bdb]"
            >
              {editing && !matchingPreset ? (
                <option value="current">{t("dialog.presetCurrent", { label: currentLabel })}</option>
              ) : null}
              {SCHEDULE_PRESETS.map((preset) => (
                <option key={preset.key} value={preset.key}>
                  {scheduleLabel(buildPresetSchedule(preset, currentSchedule?.timezone ?? timezone), tr)}
                </option>
              ))}
            </select>
          </label>

          <label className="mb-1 block">
            <span className="mb-1 block text-[12px] text-[#85857e]">{t("dialog.instruction")}</span>
            <textarea
              data-slot="task-instruction-input"
              value={content}
              rows={3}
              placeholder={t("dialog.instructionPlaceholder")}
              onChange={(event) => setContent(event.target.value)}
              className="min-h-[76px] w-full resize-y rounded-lg border border-[#d6d6cf] bg-white px-2.5 py-2 text-[13px] outline-none focus:border-[#3b5bdb]"
            />
          </label>
        </div>

        {error ? (
          <p role="alert" data-slot="task-dialog-error" className="mt-2 rounded-lg border border-[#f3c9c9] bg-[#fdeeee] px-3 py-2 text-[12px] text-[#b42b2b]">
            {error}
          </p>
        ) : null}

        <div className="mt-[18px] flex justify-end gap-2">
          <button
            type="button"
            data-slot="task-dialog-cancel"
            className="inline-flex h-8 items-center justify-center rounded-lg border border-[#d6d6cf] bg-white px-3 text-[13px] hover:bg-[#f2f2ef]"
            onClick={onClose}
            disabled={saving}
          >
            {t("dialog.cancel")}
          </button>
          <button
            type="button"
            data-slot="task-dialog-save"
            className="inline-flex h-8 items-center justify-center rounded-lg border border-[#1c1c1a] bg-[#1c1c1a] px-3 text-[13px] font-medium text-white hover:bg-black disabled:opacity-35"
            onClick={() => void save()}
            disabled={saving || (!sessionBound && deviceOptions.length === 0)}
          >
            {saving ? t("dialog.saving") : t("dialog.save")}
          </button>
        </div>
      </div>
    </div>
  )
}

function ConfirmDelete({
  job,
  busy,
  onCancel,
  onConfirm,
}: {
  job: ScheduledJob
  busy: boolean
  onCancel: () => void
  onConfirm: () => void
}) {
  const t = useTranslations("tasks")
  React.useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !busy) onCancel()
    }
    window.addEventListener("keydown", handler)
    return () => window.removeEventListener("keydown", handler)
  }, [busy, onCancel])
  return (
    <div
      data-slot="task-delete-mask"
      className="fixed inset-0 z-[45] flex items-center justify-center bg-[rgba(20,20,18,0.32)] p-4"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !busy) onCancel()
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="task-delete-title"
        data-slot="task-delete-dialog"
        className="w-[420px] max-h-[92dvh] overflow-y-auto max-w-full rounded-[14px] bg-white p-[20px] shadow-[0_20px_50px_rgba(0,0,0,0.2)] max-[820px]:w-full"
      >
        <h2 id="task-delete-title" className="text-[15px] font-semibold text-[#1c1c1a]">
          {t("delete.title", { name: jobDisplayName(job) })}
        </h2>
        <p className="mt-2 text-[13px] leading-[1.6] text-[#85857e]">{t("delete.body")}</p>
        <div className="mt-[18px] flex justify-end gap-2">
          <button
            type="button"
            data-slot="task-delete-cancel"
            className="inline-flex h-8 items-center justify-center rounded-lg border border-[#d6d6cf] bg-white px-3 text-[13px] hover:bg-[#f2f2ef]"
            onClick={onCancel}
            disabled={busy}
          >
            {t("delete.cancel")}
          </button>
          <button
            type="button"
            data-slot="task-delete-confirm"
            className="inline-flex h-8 items-center justify-center rounded-lg border border-[#d93b3b] bg-[#d93b3b] px-3 text-[13px] font-medium text-white hover:bg-[#c22f2f] disabled:opacity-40"
            onClick={onConfirm}
            disabled={busy}
          >
            {busy ? t("delete.deleting") : t("delete.confirm")}
          </button>
        </div>
      </div>
    </div>
  )
}
