"use client"

import * as React from "react"
import { ArrowLeft, Loader2 } from "lucide-react"
import { useTranslations } from "next-intl"

import { useAuth } from "@/components/auth/auth-context"
import { useWorkspace } from "@/components/workspace-context"
import { committeesApi, groupsApi, type Committee, type ServerGroupEntry } from "@/features/team/api"
import type { TaskGroup } from "@/features/task-groups/api"
import {
  committeeSubtitle,
  runtimeDisplayName,
  type TeamConclusion,
} from "@/features/team/model"
import { TeamDiscussion } from "@/components/team/team-discussion"
import { TeamWork } from "@/components/team/team-work"
import { TeamMemberDrawerContent, TeamMemberDrawerStatus } from "@/components/team/team-member-drawer"
import { cn } from "@/lib/utils"

type Tab = "talk" | "work"

export function TeamGroupPage({ groupKey }: { groupKey: string }) {
  const t = useTranslations("team")
  const { session } = useAuth()
  const { projects, runtimes, navigate, sessions, openSession } = useWorkspace()
  const token = session?.accessToken ?? ""
  const [group, setGroup] = React.useState<ServerGroupEntry | null>(null)
  const [deleting, setDeleting] = React.useState(false)
  const [loading, setLoading] = React.useState(true)
  const [error, setError] = React.useState("")
  const [tab, setTab] = React.useState<Tab>("talk")
  const [tabError, setTabError] = React.useState("")
  const [provisioning, setProvisioning] = React.useState<"committee" | "task" | null>(null)
  const [membersOpen, setMembersOpen] = React.useState(false)
  const [membersFocus, setMembersFocus] = React.useState<string | null>(null)
  const committee: Committee | null = group?.committee ?? null
  const taskGroup: TaskGroup | null = group?.taskGroup ?? null
  const projectId = committee?.projectId ?? taskGroup?.projectId ?? null
  const project = projects.find((row) => row.id === projectId)
  const projectName = project?.name ?? t("list.noProject")
  const runtimeNames = React.useMemo(() => new Map(runtimes.map((runtime) => [runtime.runtimeId, runtime.name || runtime.displayName])), [runtimes])

  const reload = React.useCallback(async () => {
    if (!token || !groupKey) return null
    const next = await groupsApi.get(token, groupKey)
    setGroup(next)
    return next
  }, [groupKey, token])

  React.useEffect(() => {
    if (!token || !groupKey) {
      setLoading(false)
      return
    }
    let cancelled = false
    setLoading(true)
    setError("")
    setGroup(null)
    void groupsApi.get(token, groupKey)
      .then((result) => { if (!cancelled) {
        setTab(result.committee ? "talk" : "work")
        setTabError("")
        setMembersOpen(false)
        setGroup(result)
      } })
      .catch((cause) => { if (!cancelled) setError(cause instanceof Error ? cause.message : String(cause)) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [groupKey, token])

  const provision = React.useCallback(async (kind: "committee" | "task") => {
    if (!token || !group || provisioning) return
    setProvisioning(kind)
    setTabError("")
    try {
      if (kind === "committee") await groupsApi.ensureCommittee(token, group.key)
      else await groupsApi.ensureTaskGroup(token, group.key)
      await reload()
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : String(cause)
      setTabError(message.includes("committee.members")
        ? "该设备的连接器不支持讨论，请升级连接器。已有任务可在“干活”查看。"
        : message.includes("distinct runtime instances")
          ? "讨论需要不同的运行实例，请检查重复成员。已有任务可在“干活”查看。"
          : message)
    } finally {
      setProvisioning(null)
    }
  }, [group, provisioning, reload, token])

  const openMembers = React.useCallback((runtimeId?: string) => {
    setMembersFocus(runtimeId ?? null)
    setMembersOpen(true)
  }, [])

  // Opening the member drawer on a work-only legacy group creates its real
  // discussion face first, so the drawer reads speakMode from the committee
  // API instead of inventing a default.
  React.useEffect(() => {
    if (!membersOpen || committee || !group?.taskGroupId || provisioning || tabError) return
    void provision("committee")
  }, [committee, group?.taskGroupId, membersOpen, provision, provisioning, tabError])

  // Switching to a missing tab explicitly creates its face through the
  // server link API; no client-side link is fabricated.
  React.useEffect(() => {
    if (loading || !group || provisioning) return
    if (tab === "talk" && !group.committee && group.taskGroupId && !tabError) {
      void provision("committee")
    }
    if (tab === "work" && !group.taskGroup && group.committeeId && !tabError) {
      void provision("task")
    }
  }, [group, loading, provision, provisioning, tab, tabError])

  const tabStatus = committee?.status
  React.useEffect(() => {
    if (!token || !group || (!taskGroup && tabStatus !== "running")) return
    let cancelled = false
    const timer = window.setInterval(() => {
      void groupsApi.get(token, group.key).then((next) => {
        if (!cancelled) setGroup(next)
      }).catch(() => undefined)
    }, tabStatus === "running" ? 2500 : 5000)
    return () => { cancelled = true; window.clearInterval(timer) }
  }, [group, tabStatus, taskGroup, token])

  const title = committee?.topic ?? taskGroup?.request.content ?? group?.name ?? groupKey
  const subtitle = committee
    ? committeeSubtitle(projectName, committee.members, (key, values) => t(key as never, values as never))
    : taskGroup
      ? `${projectName} · ${taskGroup.request.candidates.map((candidate) => `${runtimeNames.get(candidate.runtimeId) ?? runtimeDisplayName(candidate.runtimeId, candidate.runtime)} ${candidate.selections.model ?? t("header.defaultModel")}·${candidate.selections.effort ?? t("header.defaultEffort")}`).join("、")}`
      : ""

  async function patchMember(runtimeId: string, patch: { model?: string | null; effort?: string | null; speakMode?: "silent" | "mention_only" | "active" }) {
    if (!committee || !token) return null
    await committeesApi.patchMember(token, committee.id, runtimeId, patch)
    // Re-read the group so the drawer always shows the persisted member data,
    // not just the PATCH response or a local guess.
    const next = await groupsApi.get(token, groupKey)
    setGroup(next)
    return next.committee?.members.find((member) => member.runtimeId === runtimeId) ?? null
  }

  async function convertToTask(_conclusion: TeamConclusion) {
    if (!group || !token) throw new Error(t("discussion.convertNeedsProject"))
    if (group.taskGroupId) {
      setTab("work")
      return
    }
    if (!group.committeeId) throw new Error(t("discussion.convertNeedsProject"))
    await groupsApi.ensureTaskGroup(token, group.key)
    await reload()
    setTab("work")
  }

  if (loading) {
    return <div className="flex h-full items-center justify-center bg-[#f7f7f5] text-xs text-[#85857e]" role="status">{t("common.loading")}</div>
  }
  if (error || !group) {
    return (
      <div className="flex h-full flex-col bg-[#f7f7f5] px-6 py-5">
        <button type="button" className="mb-4 inline-flex w-fit items-center gap-1 text-xs text-[#85857e] hover:text-[#1c1c1a]" onClick={() => navigate("joint")}>
          <ArrowLeft className="size-4" /> {t("common.back")}
        </button>
        <p role="alert" className="rounded-xl border border-[#f3c9c9] bg-[#fdeeee] px-4 py-3 text-sm text-[#b42b2b]">{error || t("group.notFound")}</p>
      </div>
    )
  }

  const memberButtonLabel = t("members.open")
  return (
    <div className="flex h-full min-h-0 flex-col bg-[#f7f7f5] max-[820px]:pb-[calc(56px+env(safe-area-inset-bottom))]" data-slot="team-group-page">
      <header className="flex shrink-0 items-center gap-2.5 border-b border-[#e6e6e1] bg-white px-[18px] py-2.5 max-[820px]:px-3" data-slot="team-group-header">
        <button type="button" aria-label={t("common.back")} data-slot="team-group-back" className="inline-flex size-8 shrink-0 items-center justify-center rounded-lg text-[#85857e] hover:bg-[#f2f2ef] hover:text-[#1c1c1a]" onClick={() => navigate("joint")}>
          <ArrowLeft className="size-[18px]" />
        </button>
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-[15px] font-semibold text-[#1c1c1a]" data-slot="team-group-title" title={title}>{title}</h1>
          <p className="truncate text-xs text-[#85857e]" data-slot="team-group-subtitle" title={subtitle}>{subtitle}</p>
        </div>
        <button type="button" disabled={deleting || !!provisioning}
          className="shrink-0 rounded-lg px-2 py-1.5 text-xs text-red-600 hover:bg-red-50 disabled:opacity-50"
          onClick={async () => {
            if (!window.confirm(`删除联立组「${Array.from(title).slice(0, 60).join("")}」？\n该组将从本账号所有设备的联立列表中移除。保留历史会话和项目文件，运行中的任务会继续执行。`)) return
            setDeleting(true)
            try {
              await groupsApi.remove(token, group.key)
              navigate("joint")
            } catch {
              window.alert("未能确认删除结果，请刷新联立列表后核对。")
            } finally {
              setDeleting(false)
            }
          }}>{deleting ? "删除中…" : "删除组"}</button>
        <button
          type="button"
          data-slot="team-members-open"
          className="inline-flex h-7 shrink-0 items-center gap-1 rounded-lg border border-[#d6d6cf] bg-white px-2 text-xs text-[#1c1c1a] hover:bg-[#f2f2ef]"
          onClick={() => openMembers()}
        >
          {memberButtonLabel}
        </button>
        <div className="inline-flex shrink-0 gap-0.5 rounded-[9px] bg-[#f2f2ef] p-[3px]" data-slot="team-tabs">
          {(["talk", "work"] as Tab[]).map((item) => (
            <button
              key={item}
              type="button"
              data-slot={`team-tab-${item}`}
              className={cn("rounded-[7px] px-2.5 py-1 text-xs", tab === item ? "bg-white font-semibold text-[#1c1c1a] shadow-sm" : "text-[#85857e]")}
              onClick={() => { setTab(item); setTabError("") }}
            >
              {item === "talk" ? t("tabs.talk") : t("tabs.work")}
            </button>
          ))}
        </div>
      </header>

      {tabError || provisioning ? (
        <div className={cn("mx-[18px] mt-2 flex items-center gap-2 rounded-lg px-3 py-2 text-xs max-[820px]:mx-3", tabError ? "border border-[#f3c9c9] bg-[#fdeeee] text-[#b42b2b]" : "border border-[#e6e6e1] bg-white text-[#85857e]")} data-slot="team-provision-state">
          {provisioning ? <Loader2 className="size-3.5 animate-spin" /> : null}
          <span className="min-w-0 flex-1">{tabError || (provisioning === "committee" ? t("group.linkingCommittee") : t("group.linkingTask"))}</span>
          {tabError ? (
            <button type="button" className="shrink-0 text-xs underline" onClick={() => void provision(tab === "talk" ? "committee" : "task")}>
              {t("group.retryLink")}
            </button>
          ) : null}
        </div>
      ) : null}

      {tab === "talk" ? (
        committee ? (
          <TeamDiscussion
            token={token}
            committee={committee}
            projectId={committee.projectId ?? null}
            project={project ?? null}
            sessions={sessions}
            onCommittee={(next) => setGroup((current) => current ? { ...current, committee: next } : current)}
            onGenerateTask={convertToTask}
            onOpenSession={openSession}
            onOpenMemberSettings={(runtimeId) => openMembers(runtimeId)}
            onManageSkills={() => navigate("settings", "skills")}
          />
        ) : (
          <MissingFace
            title={t("group.noCommitteeTitle")}
            body={tabError || (group.taskGroupId ? t("group.linkingCommitteeHint") : t("group.noCommitteeBody"))}
            busy={provisioning === "committee"}
            onRetry={() => void provision("committee")}
            retryLabel={t("group.retryLink")}
          />
        )
      ) : taskGroup ? (
        <TeamWork token={token} group={taskGroup} projectName={projectName} runtimeNames={runtimeNames} onGroup={(next) => setGroup((current) => current ? { ...current, taskGroup: next } : current)} onOpenSession={openSession} />
      ) : (
        <MissingFace
          title={t("group.noWorktreeTitle")}
          body={tabError || (group.committeeId ? t("group.linkingTaskHint") : t("group.noWorktreeBody"))}
          busy={provisioning === "task"}
          onRetry={() => void provision("task")}
          retryLabel={t("group.retryLink")}
        />
      )}

      {committee && membersOpen ? (
        <TeamMemberDrawerContent
          token={token}
          open={membersOpen}
          title={`${t("members.title")} · ${committee.topic}`}
          members={committee.members}
          connectorId={committee.connectorId}
          focusRuntimeId={membersFocus}
          onClose={() => { setMembersOpen(false); setMembersFocus(null) }}
          onPatch={patchMember}
        />
      ) : null}
      {membersOpen && !committee ? (
        <TeamMemberDrawerStatus
          title={`${t("members.title")} · ${title}`}
          loading={provisioning === "committee"}
          error={tabError}
          onRetry={group.taskGroupId ? () => void provision("committee") : undefined}
          onClose={() => setMembersOpen(false)}
        />
      ) : null}
    </div>
  )
}

function MissingFace({
  title,
  body,
  busy,
  onRetry,
  retryLabel,
}: {
  title: string
  body: string
  busy: boolean
  onRetry: () => void
  retryLabel: string
}) {
  return (
    <div className="flex min-h-0 flex-1 items-center justify-center bg-[#f0f0ec] p-6" data-slot="team-missing-face">
      <div className="w-full max-w-md rounded-xl border border-[#e6e6e1] bg-white px-5 py-4">
        <h2 className="text-sm font-semibold text-[#1c1c1a]">{title}</h2>
        <p className="mt-1 whitespace-pre-wrap text-xs text-[#85857e]">{body}</p>
        <button type="button" className="mt-3 inline-flex h-7 items-center gap-1 rounded-lg border border-[#d6d6cf] bg-white px-2.5 text-xs hover:bg-[#f2f2ef] disabled:opacity-40" disabled={busy} onClick={onRetry}>
          {busy ? <Loader2 className="size-3 animate-spin" /> : null}
          {retryLabel}
        </button>
      </div>
    </div>
  )
}
