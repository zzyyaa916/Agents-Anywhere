"use client"

import * as React from "react"
import { useTranslations } from "next-intl"

import { useAuth } from "@/components/auth/auth-context"
import { useWorkspace } from "@/components/workspace-context"
import { groupsApi, type Committee, type ServerGroupEntry } from "@/features/team/api"
import {
  committeeActivityAt,
  relativeTimeParts,
  relativeTimeText,
  runtimeDisplayName,
  sortTeamGroups,
  stripSkillPrefix,
  teamGroupNeedsDecision,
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

export function teamEntriesFromGroups(input: {
  groups: ServerGroupEntry[]
  projectNames: Map<string, string>
  runtimeNames: Map<string, string>
  t: (key: string, values?: Record<string, string | number>) => string
}): TeamGroupSummaryEntry[] {
  const { groups, projectNames, runtimeNames, t } = input
  const entries: TeamGroupSummaryEntry[] = []
  for (const entry of groups) {
    const committee: Committee | null = entry.committee
    const taskGroup: TaskGroup | null = entry.taskGroup
    const members = committee
      ? committee.members.map((member) => ({
          runtime: member.runtime,
          runtimeId: member.runtimeId,
          name: member.name,
        }))
      : (taskGroup?.request.candidates ?? []).map((candidate) => ({
          runtime: candidate.runtime,
          runtimeId: candidate.runtimeId,
          name: runtimeNames.get(candidate.runtimeId) ?? runtimeDisplayName(candidate.runtimeId, candidate.runtime),
        }))
    let lastMessage = ""
    let pendingCount = 0
    let fuse = false
    if (committee) {
      const last = committee.messages[committee.messages.length - 1]
      lastMessage = t("list.noMessages")
      if (last) {
        const sender = last.sender === "user"
          ? t("feed.me")
          : last.senderName
            ?? committee.members.find((member) => member.runtimeId === last.sender)?.name
            ?? last.sender
        lastMessage = `${sender}：${stripSkillPrefix(last.content, last.skills).replace(/\s+/g, " ").trim()}`
      }
      if (committee.summary?.text) {
        const firstLine = committee.summary.text.split(/\r?\n/).find((line) => line.trim()) ?? ""
        if (firstLine) lastMessage = `${t("list.conclusion")} · ${firstLine}`
      }
      pendingCount = committee.status === "result_unknown" ? 1 : 0
    }
    if (taskGroup) {
      fuse = taskGroup.reviewState === "decision_required"
      // Only a real 熔断 decision earns the red badge. Candidates that have
      // simply not started yet are ordinary work, not something to decide.
      pendingCount = Math.max(pendingCount, fuse ? 1 : 0)
      if (!committee) {
        const rawLast = taskGroupLastMessage(taskGroup)
        lastMessage = rawLast === "merge blocked" ? t("list.fuse")
          : rawLast === "preparing" ? t("list.preparing")
          : rawLast === "ready" ? t("list.ready")
          : rawLast.startsWith("pending ") ? t("list.pending", { count: Number(rawLast.split(" ")[1] ?? 0) })
          : rawLast
      }
    }
    entries.push({
      key: entry.key,
      kind: committee && taskGroup ? "group" : committee ? "committee" : "task",
      id: entry.committeeId ?? entry.taskGroupId ?? entry.key,
      name: committee?.topic || (taskGroup ? commitTitle(taskGroup) : entry.name) || entry.key,
      projectName: entry.projectId ? projectNames.get(entry.projectId) ?? entry.projectId : t("list.noProject"),
      projectId: entry.projectId,
      members,
      fuse,
      pendingCount,
      lastMessage,
      lastActivityAt: entry.lastActivityAt ?? (committee ? committeeActivityAt(committee) : taskGroup?.lastActivityAt ?? taskGroup?.createdAt ?? null),
    })
  }
  return sortTeamGroups(entries)
}

export function TeamGroupsPage() {
  const t = useTranslations("team")
  const { session } = useAuth()
  const { projects, runtimes, navigate } = useWorkspace()
  const token = session?.accessToken ?? ""
  const [snapshot, setSnapshot] = React.useState<{ token: string; groups: ServerGroupEntry[] }>()
  const groups = snapshot?.token === token ? snapshot.groups : groupsApi.recent(token) ?? []
  const [revision, retry] = React.useReducer((n: number) => n + 1, 0)
  const [loading, setLoading] = React.useState(true)
  const [error, setError] = React.useState("")
  const projectNames = React.useMemo(() => new Map(projects.map((project) => [project.id, project.name])), [projects])
  const runtimeNames = React.useMemo(() => new Map(runtimes.map((runtime) => [runtime.runtimeId, runtime.name || runtime.displayName])), [runtimes])

  React.useEffect(() => {
    if (!token) {
      setLoading(false)
      return
    }
    let cancelled = false
    setLoading(true)
    setError("")
    void groupsApi.list(token)
      .then((result) => {
        if (!cancelled) setSnapshot({ token, groups: Array.isArray(result.groups) ? result.groups : [] })
      })
      .catch(() => {
        if (!cancelled) setError("联立讨论加载失败或超时，请重试")
      })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [token, revision])

  const entries = React.useMemo(
    () => teamEntriesFromGroups({
      groups,
      projectNames,
      runtimeNames,
      t: (key, values) => t(key as never, values as never),
    }),
    [groups, projectNames, runtimeNames, t],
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
            onClick={() => navigate("new", undefined, { from: "team" })}
          >
            {t("list.newGroup")}
          </button>
        </header>

        {error ? <p role="alert" className="mb-3 rounded-lg border border-[#f3c9c9] bg-[#fdeeee] px-3 py-2 text-xs text-[#b42b2b]">{error} <button type="button" className="underline" onClick={retry}>重试</button></p> : null}

        <div data-slot="team-group-list" className="overflow-hidden rounded-xl border border-[#e6e6e1] bg-white">
          {error && entries.length === 0 ? null : loading && entries.length === 0 ? (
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
                  {time ? (
                    <span className="text-[12px] text-[#a8a8a0]">
                      {relativeTimeText(time, (key, values) => t(key as never, values as never))}
                    </span>
                  ) : null}
                  {teamGroupNeedsDecision(entry) ? (
                    <span data-slot="team-group-badge" className="inline-flex min-w-[17px] items-center justify-center rounded-full bg-[#d93b3b] px-1.5 text-[11px] leading-[17px] text-white">
                      {Math.max(entry.pendingCount, 1)}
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
