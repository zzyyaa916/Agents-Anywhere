"use client"

import * as React from "react"
import { useTranslations } from "next-intl"

import { useAuth } from "@/components/auth/auth-context"
import { useWorkspace } from "@/components/workspace-context"
import { committeesApi, listAllTaskGroups, type Committee } from "@/features/team/api"
import {
  encodeGroupKey,
  relativeTimeParts,
  relativeTimeText,
  runtimeDisplayName,
  sortTeamGroups,
  stripSkillPrefix,
  type TeamGroupSummaryEntry,
} from "@/features/team/model"
import type { TaskGroup } from "@/features/task-groups/api"
import { TeamAvatarStack } from "@/components/team/team-avatar"

function commitTitle(group: TaskGroup): string {
  const content = group.request.content.replace(/\s+/g, " ").trim()
  if (!content) return group.id
  return content.length > 42 ? `${content.slice(0, 42)}…` : content
}

function taskGroupLastMessage(group: TaskGroup): string {
  const merge = group.merge
  if (merge?.status === "conflict") return merge.message
  if (merge?.status === "merged") return merge.message
  if (group.reviewState === "decision_required") return "merge blocked"
  if (group.phase === "preparing") return "preparing"
  const pending = group.candidates.filter((candidate) => candidate.phase === "pending").length
  if (pending > 0) return `pending ${pending}`
  return "ready"
}

export function teamEntriesFromData(input: {
  committees: Committee[]
  taskGroups: TaskGroup[]
  projectNames: Map<string, string>
  runtimeNames: Map<string, string>
  t: (key: string, values?: Record<string, string | number>) => string
}): TeamGroupSummaryEntry[] {
  const { committees, taskGroups, projectNames, runtimeNames, t } = input
  const entries: TeamGroupSummaryEntry[] = []

  for (const committee of committees) {
    const members = committee.members.map((member) => ({
      runtime: member.runtime,
      runtimeId: member.runtimeId,
      name: member.name,
    }))
    const last = committee.messages[committee.messages.length - 1]
    let lastMessage = t("list.noMessages")
    if (last) {
      const sender = last.sender === "user"
        ? t("feed.me")
        : committee.members.find((member) => member.runtimeId === last.sender)?.name ?? last.sender
      lastMessage = `${sender}：${stripSkillPrefix(last.content, last.skills).replace(/\s+/g, " ").trim()}`
    }
    if (committee.summary?.text) {
      const firstLine = committee.summary.text.split(/\r?\n/).find((line) => line.trim()) ?? ""
      if (firstLine) lastMessage = `${t("list.conclusion")} · ${firstLine}`
    }
    entries.push({
      key: encodeGroupKey("committee", committee.id),
      kind: "committee",
      id: committee.id,
      name: committee.topic,
      projectName: committee.projectId ? projectNames.get(committee.projectId) ?? committee.projectId : t("list.noProject"),
      projectId: committee.projectId ?? null,
      members,
      fuse: false,
      pendingCount: committee.status === "result_unknown" ? 1 : 0,
      lastMessage,
      lastActivityAt: null,
    })
  }

  for (const group of taskGroups) {
    const members = group.request.candidates.map((candidate) => ({
      runtime: candidate.runtime,
      runtimeId: candidate.runtimeId,
      name: runtimeNames.get(candidate.runtimeId) ?? runtimeDisplayName(candidate.runtimeId, candidate.runtime),
    }))
    const fuse = group.reviewState === "decision_required"
    const pending = fuse ? 1 : group.candidates.filter((candidate) => candidate.phase === "pending").length
    const rawLast = taskGroupLastMessage(group)
    const lastMessage = rawLast === "merge blocked" ? t("list.fuse")
      : rawLast === "preparing" ? t("list.preparing")
      : rawLast === "ready" ? t("list.ready")
      : rawLast.startsWith("pending ") ? t("list.pending", { count: Number(rawLast.split(" ")[1] ?? 0) })
      : rawLast
    entries.push({
      key: encodeGroupKey("task", group.id),
      kind: "task",
      id: group.id,
      name: commitTitle(group),
      projectName: projectNames.get(group.projectId) ?? group.projectId,
      projectId: group.projectId,
      members,
      fuse,
      pendingCount: pending,
      lastMessage,
      lastActivityAt: group.lastActivityAt ?? group.createdAt,
    })
  }

  return sortTeamGroups(entries)
}

export function TeamGroupsPage() {
  const t = useTranslations("team")
  const { session } = useAuth()
  const { projects, runtimes, navigate } = useWorkspace()
  const token = session?.accessToken ?? ""
  const [committees, setCommittees] = React.useState<Committee[]>([])
  const [taskGroups, setTaskGroups] = React.useState<TaskGroup[]>([])
  const [loading, setLoading] = React.useState(true)
  const [error, setError] = React.useState("")
  const projectNames = React.useMemo(() => new Map(projects.map((project) => [project.id, project.name])), [projects])
  const runtimeNames = React.useMemo(() => new Map(runtimes.map((runtime) => [runtime.runtimeId, runtime.name || runtime.displayName])), [runtimes])
  const projectIds = React.useMemo(() => projects.map((project) => project.id), [projects])

  React.useEffect(() => {
    if (!token) {
      setLoading(false)
      return
    }
    let cancelled = false
    setLoading(true)
    setError("")
    void Promise.all([committeesApi.list(token), listAllTaskGroups(token, projectIds)])
      .then(([committeeResult, groups]) => {
        if (cancelled) return
        setCommittees(Array.isArray(committeeResult.committees) ? committeeResult.committees : [])
        setTaskGroups(groups)
      })
      .catch((cause) => {
        if (!cancelled) setError(cause instanceof Error ? cause.message : String(cause))
      })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [projectIds, token])

  const entries = React.useMemo(
    () => teamEntriesFromData({
      committees,
      taskGroups,
      projectNames,
      runtimeNames,
      t: (key, values) => t(key as never, values as never),
    }),
    [committees, projectNames, runtimeNames, t, taskGroups],
  )

  return (
    <div data-slot="team-groups-page" className="flex h-full min-h-0 flex-col overflow-auto bg-[#f7f7f5] pb-14 max-[820px]:pb-[calc(56px+env(safe-area-inset-bottom))] min-[821px]:pb-0">
      <div className="mx-auto w-full max-w-[820px] px-6 pb-10 pt-5 max-[820px]:px-3">
        <header className="mb-4 flex flex-wrap items-end gap-3">
          <div className="min-w-0 flex-1">
            <h1 className="text-[15px] font-semibold text-[#1c1c1a]">{t("list.title")}</h1>
            <p className="mt-0.5 text-xs text-[#85857e]">{t("list.description")}</p>
          </div>
          <button
            type="button"
            data-slot="team-new-group"
            className="inline-flex h-8 items-center justify-center rounded-lg border border-[#1c1c1a] bg-[#1c1c1a] px-3 text-[13px] font-medium text-white hover:bg-black"
            onClick={() => navigate("home")}
          >
            {t("list.newGroup")}
          </button>
        </header>

        {error ? <p role="alert" className="mb-3 rounded-lg border border-[#f3c9c9] bg-[#fdeeee] px-3 py-2 text-xs text-[#b42b2b]">{error}</p> : null}

        <div data-slot="team-group-list" className="overflow-hidden rounded-xl border border-[#e6e6e1] bg-white">
          {loading && entries.length === 0 ? (
            <p role="status" className="px-4 py-10 text-center text-xs text-[#85857e]">{t("common.loading")}</p>
          ) : entries.length === 0 ? (
            <p className="px-4 py-10 text-center text-xs text-[#85857e]">{t("list.empty")}</p>
          ) : entries.map((entry) => {
            const time = relativeTimeParts(entry.lastActivityAt)
            return (
              <button
                key={entry.key}
                type="button"
                data-slot="team-group-row"
                data-group-key={entry.key}
                className="flex w-full items-center gap-3 border-b border-[#e6e6e1] px-4 py-3 text-left last:border-b-0 hover:bg-[#f2f2ef]"
                onClick={() => navigate("team", entry.key)}
              >
                <TeamAvatarStack members={entry.members} />
                <span className="min-w-0 flex-1">
                  <span className="flex min-w-0 items-baseline gap-1.5">
                    <span className="min-w-0 truncate text-[14px] font-semibold text-[#1c1c1a]">{entry.name}</span>
                    <span className="shrink-0 text-[12px] text-[#a8a8a0]">· {entry.projectName}</span>
                  </span>
                  <span className="mt-0.5 flex min-w-0 items-center gap-1.5 text-[12px] text-[#85857e]">
                    {entry.fuse ? <span aria-hidden="true" className="size-[7px] shrink-0 rounded-full bg-[#d93b3b]" /> : null}
                    <span className="min-w-0 truncate">{entry.lastMessage}</span>
                  </span>
                </span>
                <span className="flex shrink-0 flex-col items-end gap-1 text-right">
                  <span className="text-[12px] text-[#a8a8a0]">
                    {time ? relativeTimeText(time, (key, values) => t(key as never, values as never)) : "—"}
                  </span>
                  {entry.pendingCount > 0 ? (
                    <span data-slot="team-group-badge" className="inline-flex min-w-[17px] items-center justify-center rounded-full bg-[#d93b3b] px-1.5 text-[11px] leading-[17px] text-white">
                      {entry.pendingCount}
                    </span>
                  ) : null}
                </span>
              </button>
            )
          })}
        </div>
      </div>
    </div>
  )
}
