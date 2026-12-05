"use client"

import * as React from "react"
import { ArrowLeft, Settings2 } from "lucide-react"
import { useTranslations } from "next-intl"

import { useAuth } from "@/components/auth/auth-context"
import { useWorkspace } from "@/components/workspace-context"
import { committeesApi, type Committee } from "@/features/team/api"
import { taskGroupsApi, type TaskGroup } from "@/features/task-groups/api"
import {
  committeeSubtitle,
  decodeGroupKey,
  encodeGroupKey,
  runtimeDisplayName,
  type TeamConclusion,
} from "@/features/team/model"
import { TeamDiscussion } from "@/components/team/team-discussion"
import { TeamWork } from "@/components/team/team-work"
import { TeamMemberDrawerContent, TeamMemberDrawerPlaceholder } from "@/components/team/team-member-drawer"
import { cn } from "@/lib/utils"

type Tab = "talk" | "work"

export function TeamGroupPage({ groupKey }: { groupKey: string }) {
  const t = useTranslations("team")
  const { session } = useAuth()
  const { projects, runtimes, navigate } = useWorkspace()
  const token = session?.accessToken ?? ""
  const [committee, setCommittee] = React.useState<Committee | null>(null)
  const [taskGroup, setTaskGroup] = React.useState<TaskGroup | null>(null)
  const [loading, setLoading] = React.useState(true)
  const [error, setError] = React.useState("")
  const [tab, setTab] = React.useState<Tab>("talk")
  const [membersOpen, setMembersOpen] = React.useState(false)
  const decoded = React.useMemo(() => decodeGroupKey(groupKey), [groupKey])
  const projectId = committee?.projectId ?? taskGroup?.projectId ?? null
  const project = projects.find((row) => row.id === projectId)
  const projectName = project?.name ?? t("list.noProject")
  const runtimeNames = React.useMemo(() => new Map(runtimes.map((runtime) => [runtime.runtimeId, runtime.name || runtime.displayName])), [runtimes])

  React.useEffect(() => {
    if (!token || !groupKey) {
      setLoading(false)
      return
    }
    let cancelled = false
    setLoading(true)
    setError("")
    setCommittee(null)
    setTaskGroup(null)
    const load = async () => {
      if (decoded?.kind === "committee") {
        const result = await committeesApi.get(token, decoded.id)
        if (!cancelled) setCommittee(result)
        return
      }
      if (decoded?.kind === "task") {
        const result = await taskGroupsApi.get(token, decoded.id)
        if (!cancelled) setTaskGroup(result)
        return
      }
      // Legacy #/joint/<group id> links point at task groups. Keep them working
      // while also accepting a raw committee id.
      try {
        const result = await committeesApi.get(token, groupKey)
        if (!cancelled) setCommittee(result)
        return
      } catch {
        const result = await taskGroupsApi.get(token, groupKey)
        if (!cancelled) setTaskGroup(result)
      }
    }
    void load().catch((cause) => {
      if (!cancelled) setError(cause instanceof Error ? cause.message : String(cause))
    }).finally(() => {
      if (!cancelled) setLoading(false)
    })
    return () => { cancelled = true }
  }, [decoded, groupKey, token])

  React.useEffect(() => {
    if (!committee || committee.status !== "running" || !token) return
    let cancelled = false
    const timer = window.setInterval(() => {
      void committeesApi.get(token, committee.id).then((next) => {
        if (!cancelled) setCommittee(next)
      }).catch(() => undefined)
    }, 2500)
    return () => { cancelled = true; window.clearInterval(timer) }
  }, [committee, token])

  React.useEffect(() => {
    if (!taskGroup || !token) return
    let cancelled = false
    const timer = window.setInterval(() => {
      void taskGroupsApi.get(token, taskGroup.id).then((next) => {
        if (!cancelled) setTaskGroup(next)
      }).catch(() => undefined)
    }, 5000)
    return () => { cancelled = true; window.clearInterval(timer) }
  }, [taskGroup, token])

  const title = committee?.topic ?? taskGroup?.request.content ?? groupKey
  const subtitle = committee
    ? committeeSubtitle(projectName, committee.members, (key, values) => t(key as never, values as never))
    : taskGroup
      ? `${projectName} · ${taskGroup.request.candidates.map((candidate) => `${runtimeNames.get(candidate.runtimeId) ?? runtimeDisplayName(candidate.runtimeId, candidate.runtime)} ${candidate.selections.model ?? t("header.defaultModel")}·${candidate.selections.effort ?? t("header.defaultEffort")}`).join("、")}`
      : ""

  async function patchMember(runtimeId: string, patch: { model?: string | null; effort?: string | null; speakMode?: "silent" | "mention_only" | "active" }) {
    if (!committee || !token) return null
    const updated = await committeesApi.patchMember(token, committee.id, runtimeId, patch)
    setCommittee(updated)
    return updated.members.find((member) => member.runtimeId === runtimeId) ?? null
  }

  async function convertToTask(conclusion: TeamConclusion) {
    if (!committee || !committee.projectId || !token) {
      throw new Error(t("discussion.convertNeedsProject"))
    }
    const created = await taskGroupsApi.create(token, {
      operationId: crypto.randomUUID(),
      projectId: committee.projectId,
      content: conclusion.text,
      candidates: committee.members.map((member) => ({
        runtime: member.runtime,
        runtimeId: member.runtimeId,
        selections: {
          ...(member.model ? { model: member.model } : {}),
          ...(member.effort ? { effort: member.effort } : {}),
        },
      })),
    })
    navigate("team", encodeGroupKey("task", created.id))
  }

  if (loading) {
    return <div className="flex h-full items-center justify-center bg-[#f7f7f5] text-xs text-[#85857e]" role="status">{t("common.loading")}</div>
  }
  if (error || (!committee && !taskGroup)) {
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
        <button
          type="button"
          data-slot="team-members-open"
          className="inline-flex h-7 shrink-0 items-center gap-1 rounded-lg border border-[#d6d6cf] bg-white px-2 text-xs text-[#1c1c1a] hover:bg-[#f2f2ef]"
          onClick={() => setMembersOpen(true)}
        >
          <Settings2 className="size-3.5" />
          {memberButtonLabel}
        </button>
        <div className="inline-flex shrink-0 gap-0.5 rounded-[9px] bg-[#f2f2ef] p-[3px]" data-slot="team-tabs">
          {(["talk", "work"] as Tab[]).map((item) => (
            <button
              key={item}
              type="button"
              data-slot={`team-tab-${item}`}
              className={cn("rounded-[7px] px-2.5 py-1 text-xs", tab === item ? "bg-white font-semibold text-[#1c1c1a] shadow-sm" : "text-[#85857e]")}
              onClick={() => setTab(item)}
            >
              {item === "talk" ? t("tabs.talk") : t("tabs.work")}
            </button>
          ))}
        </div>
      </header>

      {tab === "talk" ? (
        committee ? (
          <TeamDiscussion
            token={token}
            committee={committee}
            projectId={committee.projectId ?? null}
            onCommittee={setCommittee}
            onGenerateTask={convertToTask}
          />
        ) : (
          <Blocker
            title={t("group.noCommitteeTitle")}
            body={t("group.noCommitteeBody")}
            action={t("tabs.work")}
            onAction={() => setTab("work")}
          />
        )
      ) : taskGroup ? (
        <TeamWork token={token} group={taskGroup} projectName={projectName} runtimeNames={runtimeNames} onGroup={setTaskGroup} />
      ) : (
        <Blocker
          title={t("group.noWorktreeTitle")}
          body={t("group.noWorktreeBody")}
          action={t("tabs.talk")}
          onAction={() => setTab("talk")}
        />
      )}

      {committee && membersOpen ? (
        <TeamMemberDrawerContent
          token={token}
          open={membersOpen}
          title={`${t("members.title")} · ${committee.topic}`}
          members={committee.members}
          connectorId={committee.connectorId}
          onClose={() => setMembersOpen(false)}
          onPatch={patchMember}
        />
      ) : null}
      {taskGroup && membersOpen ? (
        <TeamMemberDrawerPlaceholder
          open={membersOpen}
          title={`${t("members.title")} · ${title}`}
          members={taskGroup.request.candidates.map((candidate) => ({
            runtime: candidate.runtime,
            runtimeId: candidate.runtimeId,
            name: runtimeNames.get(candidate.runtimeId) ?? runtimeDisplayName(candidate.runtimeId, candidate.runtime),
            activity: "mentioned" as const,
            model: candidate.selections.model ?? null,
            effort: candidate.selections.effort ?? null,
            speakMode: "mention_only" as const,
          }))}
          onClose={() => setMembersOpen(false)}
        />
      ) : null}
    </div>
  )
}

function Blocker({ title, body, action, onAction }: { title: string; body: string; action: string; onAction: () => void }) {
  return (
    <div className="flex min-h-0 flex-1 items-center justify-center bg-[#f0f0ec] p-6">
      <div className="w-full max-w-md rounded-xl border border-[#f3c9c9] bg-white px-5 py-4">
        <h2 className="text-sm font-semibold text-[#b42b2b]">{title}</h2>
        <p className="mt-1 whitespace-pre-wrap text-xs text-[#85857e]">{body}</p>
        <button type="button" className="mt-3 inline-flex h-7 items-center rounded-lg border border-[#d6d6cf] bg-white px-2.5 text-xs hover:bg-[#f2f2ef]" onClick={onAction}>{action}</button>
      </div>
    </div>
  )
}
