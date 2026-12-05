"use client"

import * as React from "react"
import { GitBranch, Loader2 } from "lucide-react"
import { useTranslations } from "next-intl"
import { toast } from "sonner"

import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { TeamAvatar } from "@/components/team/team-avatar"
import { taskGroupsApi, candidateStopped, type CandidateDiff, type TaskGroup } from "@/features/task-groups/api"
import {
  candidateRole,
  candidateStatusKey,
  candidateTestsText,
  parseDiffStat,
  runtimeDisplayName,
} from "@/features/team/model"
import { cn } from "@/lib/utils"

export function TeamWork({
  token,
  group,
  projectName,
  runtimeNames,
  onGroup,
  onOpenSession,
}: {
  token: string
  group: TaskGroup
  projectName: string
  runtimeNames: Map<string, string>
  onGroup: (group: TaskGroup) => void
  onOpenSession: (sessionId: string) => void
}) {
  const t = useTranslations("team")
  const [diffs, setDiffs] = React.useState<Record<number, CandidateDiff>>({})
  const [diffErrors, setDiffErrors] = React.useState<Record<number, string>>({})
  const [loadingDiff, setLoadingDiff] = React.useState<Record<number, boolean>>({})
  const [selectedDiff, setSelectedDiff] = React.useState<number | null>(null)
  const [busy, setBusy] = React.useState(false)
  const [error, setError] = React.useState("")
  const [confirmOpen, setConfirmOpen] = React.useState(false)
  const loadedRef = React.useRef(new Set<number>())

  const loadDiff = React.useCallback(async (slot: number, open = false) => {
    setLoadingDiff((current) => ({ ...current, [slot]: true }))
    setDiffErrors((current) => ({ ...current, [slot]: "" }))
    try {
      const diff = await taskGroupsApi.diff(token, group.id, slot)
      setDiffs((current) => ({ ...current, [slot]: diff }))
      if (open) setSelectedDiff(slot)
      loadedRef.current.add(slot)
    } catch (cause) {
      setDiffErrors((current) => ({ ...current, [slot]: cause instanceof Error ? cause.message : String(cause) }))
    } finally {
      setLoadingDiff((current) => ({ ...current, [slot]: false }))
    }
  }, [group.id, token])

  React.useEffect(() => {
    for (const [slot, candidate] of group.candidates.entries()) {
      if (loadedRef.current.has(slot)) continue
      if (!candidateStopped(candidate)) continue
      loadedRef.current.add(slot)
      void loadDiff(slot)
    }
  }, [group.candidates, loadDiff])

  const selected = group.selected
  const merge = group.merge
  const merged = merge?.status === "merged" && !merge.cleanupPending
  const canSelect = (slot: number) => candidateStopped(group.candidates[slot]!)

  async function selectWinner(slot: number) {
    if (busy) return
    setBusy(true)
    setError("")
    try {
      onGroup(await taskGroupsApi.select(token, group.id, slot))
      toast.success(t("work.selectedToast", { name: runtimeName(group, slot, runtimeNames) }))
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setBusy(false)
    }
  }

  async function mergeWinner() {
    if (busy || selected === null) return
    setBusy(true)
    setError("")
    try {
      const updated = await taskGroupsApi.merge(token, group.id, crypto.randomUUID())
      onGroup(updated)
      if (updated.merge?.status === "merged") toast.success(t("work.merged"))
      else if (updated.merge?.status === "conflict") toast.error(t("work.conflict"))
      else toast.message(t("work.mergeStopped"))
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setBusy(false)
      setConfirmOpen(false)
    }
  }

  if (group.base === "conversation") {
    return <div className="p-6"><p className="rounded-xl border border-[#f3c9c9] bg-[#fdeeee] px-4 py-3 text-sm text-[#b42b2b]">{t("work.noGit")}</p></div>
  }
  if (!group.baseBranch) {
    return <div className="p-6"><p className="rounded-xl border border-[#f3c9c9] bg-[#fdeeee] px-4 py-3 text-sm text-[#b42b2b]">{t("work.noBaseBranch")}</p></div>
  }

  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-[#f7f7f5] px-6 py-5 max-[820px]:px-3" data-slot="team-work">
      <div className="mx-auto max-w-[1080px]">
        <p className="mb-3 text-xs text-[#85857e]">{t("work.hint", { project: projectName })}</p>
        {error ? <p role="alert" className="mb-3 rounded-lg border border-[#f3c9c9] bg-[#fdeeee] px-3 py-2 text-xs text-[#b42b2b]">{error}</p> : null}
        {merge ? (
          <div
            data-slot="team-merge-result"
            className={cn(
              "mb-3 rounded-xl border px-3.5 py-2.5 text-[13px]",
              merge.status === "merged" ? "border-[#b8e2c9] bg-[#e9f6ef] text-[#17794a]" : merge.status === "conflict" ? "border-[#f3c9c9] bg-[#fdeeee] text-[#b42b2b]" : "border-[#f1d9a8] bg-[#fdf5e4] text-[#9a6a08]",
            )}
          >
            <p className="font-medium">{merge.message}</p>
            {merge.commit ? <p className="mt-1 font-mono text-xs">{merge.commit}{merge.mergedAt ? ` · ${merge.mergedAt}` : ""}</p> : null}
            {merge.conflicts.length > 0 ? (
              <ul className="mt-1 list-disc pl-5 font-mono text-xs">
                {merge.conflicts.map((path) => <li key={path}>{path}</li>)}
              </ul>
            ) : null}
          </div>
        ) : null}

        <div className="grid grid-cols-[repeat(auto-fill,minmax(230px,1fr))] gap-2.5" data-slot="team-work-cards">
          {group.candidates.map((candidate, slot) => {
            const target = group.request.candidates[slot]
            const runtime = target?.runtime ?? "unknown"
            const runtimeId = target?.runtimeId ?? ""
            const name = runtimeNames.get(runtimeId) ?? runtimeDisplayName(runtimeId, runtime)
            const diff = diffs[slot]
            const stat = parseDiffStat(diff?.stat)
            const isWinner = selected === slot
            const sessionId = group.candidates[slot]?.sessionId ?? null
            const openSession = () => {
              if (sessionId) onOpenSession(sessionId)
            }
            return (
              <article
                key={`${group.id}:${slot}`}
                data-slot="team-work-card"
                data-candidate-session={sessionId ?? undefined}
                data-winner={isWinner ? "true" : undefined}
                role={sessionId ? "button" : undefined}
                tabIndex={sessionId ? 0 : undefined}
                title={sessionId ? t("work.openSessionHint") : t("work.noSessionHint")}
                onClick={openSession}
                onKeyDown={(event) => {
                  if (!sessionId) return
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault()
                    openSession()
                  }
                }}
                className={cn(
                  "rounded-xl border bg-white px-3.5 py-3.5",
                  sessionId && "cursor-pointer hover:border-[#cfcfc8] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#3b5bdb]",
                  isWinner ? "border-[#1f9d55] shadow-[0_0_0_1px_#1f9d55]" : "border-[#e6e6e1]",
                )}
              >
                <div className="flex items-center gap-2">
                  <TeamAvatar member={{ runtime, runtimeType: runtime, runtimeId, name }} size={30} />
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-[13px] font-semibold">{name}</div>
                    <div className="flex items-center gap-1 truncate text-xs text-[#a8a8a0]">
                      <GitBranch className="size-3 shrink-0" />
                      <span className="truncate">aa-fork/{group.id}/{slot}</span>
                    </div>
                  </div>
                  {isWinner ? <span className="shrink-0 rounded-full bg-[#e9f6ef] px-2 py-0.5 text-[11px] text-[#17794a]">{t("work.winner")}</span> : null}
                </div>
                <div className="mt-2 flex items-center gap-2 text-xs">
                  <span className="rounded-full bg-[#f2f2ef] px-2 py-0.5 text-[#85857e]">{candidateRole(slot, (key) => t(key as never))}</span>
                  <span className="text-[#85857e]">{t(candidateStatusKey(candidate.phase, candidate.status) as never)}</span>
                </div>
                <dl className="mt-2 grid grid-cols-[68px_1fr] gap-y-1 text-xs">
                  <dt className="text-[#85857e]">{t("work.changes")}</dt>
                  <dd className="font-medium text-[#1c1c1a]" data-slot="team-work-stat">
                    {diff ? `+${stat.additions} −${stat.deletions} · ${stat.files} ${t("work.files")}` : t("work.noDiffYet")}                  </dd>
                  <dt className="text-[#85857e]">{t("work.tests")}</dt>
                  <dd
                    data-slot="team-work-tests"
                    data-tests-status={candidate.tests?.status ?? "not_run"}
                    className={cn(
                      "font-medium",
                      candidate.tests?.status === "failed"
                        ? "text-[#b42b2b]"
                        : candidate.tests?.status === "passed"
                          ? "text-[#17794a]"
                          : "text-[#a8a8a0]",
                    )}
                    title={candidate.tests?.summary ?? undefined}
                  >
                    {candidateTestsText(candidate.tests, (key, values) => t(key as never, values as never))}
                  </dd>
                </dl>
                {diffErrors[slot] ? <p className="mt-1 text-[11px] text-[#b42b2b]">{diffErrors[slot]}</p> : null}
                <div className="mt-2.5 flex flex-wrap gap-1.5">
                  <button
                    type="button"
                    data-slot="team-work-diff"
                    className="inline-flex h-7 items-center rounded-lg border border-[#d6d6cf] bg-white px-2.5 text-xs hover:bg-[#f2f2ef] disabled:opacity-40"
                    disabled={loadingDiff[slot]}
                    onClick={(event) => { event.stopPropagation(); void loadDiff(slot, true) }}
                  >
                    {loadingDiff[slot] ? <Loader2 className="mr-1 size-3 animate-spin" /> : null}
                    {t("work.viewDiff")}
                  </button>
                  <button
                    type="button"
                    data-slot="team-work-select"
                    className="inline-flex h-7 items-center rounded-lg border border-[#d6d6cf] bg-white px-2.5 text-xs hover:bg-[#f2f2ef] disabled:cursor-not-allowed disabled:opacity-40"
                    disabled={busy || isWinner || !canSelect(slot) || merged}
                    title={!canSelect(slot) ? t("work.waitStop") : undefined}
                    onClick={(event) => { event.stopPropagation(); void selectWinner(slot) }}
                  >
                    {t("work.selectWinner")}
                  </button>
                </div>
              </article>
            )
          })}
        </div>

        {selectedDiff !== null && diffs[selectedDiff] ? (
          <div className="mt-3 rounded-xl border border-[#e6e6e1] bg-white px-3.5 py-3" data-slot="team-work-diff-panel">
            <div className="mb-2 flex items-center justify-between gap-2">
              <b className="text-[13px]">{t("work.diffTitle", { name: runtimeName(group, selectedDiff, runtimeNames) })}</b>
              <button type="button" className="text-xs text-[#85857e] hover:text-[#1c1c1a]" onClick={() => setSelectedDiff(null)}>{t("common.close")}</button>
            </div>
            <pre className="max-h-[360px] overflow-auto rounded-lg border border-[#e6e6e1] bg-[#fafaf8] p-2.5 font-mono text-xs leading-relaxed">
              {diffs[selectedDiff]?.diff.split(/\r?\n/).map((line, index) => (
                <span key={index} className={cn("block whitespace-pre", line.startsWith("+") && !line.startsWith("+++") && "bg-[#eaf6ef] text-[#17794a]", line.startsWith("-") && !line.startsWith("---") && "bg-[#fdeeee] text-[#b42b2b]")}>{line || " "}</span>
              ))}
            </pre>
          </div>
        ) : null}

        <div className="mt-4 flex flex-wrap items-center gap-2">
          <button
            type="button"
            data-slot="team-work-merge"
            className="inline-flex h-8 items-center justify-center rounded-lg bg-[#1c1c1a] px-3.5 text-[13px] font-medium text-white disabled:cursor-not-allowed disabled:opacity-35"
            disabled={selected === null || busy || merged}
            onClick={() => setConfirmOpen(true)}
          >
            {merged ? t("work.mergedButton") : t("work.confirmMerge")}
          </button>
          <span className="text-xs text-[#85857e]">
            {selected === null ? t("work.chooseFirst") : t("work.mergeHint", { name: runtimeName(group, selected, runtimeNames) })}
          </span>
        </div>
      </div>

      <Dialog open={confirmOpen} onOpenChange={setConfirmOpen}>
        <DialogContent className="z-[80] sm:max-w-md" data-slot="team-merge-dialog">
          <DialogHeader>
            <DialogTitle>{t("work.mergeDialogTitle", { name: selected === null ? "" : runtimeName(group, selected, runtimeNames) })}</DialogTitle>
            <DialogDescription>{t("work.mergeDialogBody", { branch: group.baseBranch ?? "" })}</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <button type="button" className="inline-flex h-8 items-center rounded-lg border border-[#d6d6cf] bg-white px-3 text-[13px] hover:bg-[#f2f2ef]" onClick={() => setConfirmOpen(false)}>{t("common.cancel")}</button>
            <button type="button" disabled={busy} className="inline-flex h-8 items-center rounded-lg bg-[#1c1c1a] px-3 text-[13px] text-white disabled:opacity-40" onClick={() => void mergeWinner()}>{t("work.mergeConfirm")}</button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}

function runtimeName(group: TaskGroup, slot: number, runtimeNames: Map<string, string>): string {
  const runtimeId = group.request.candidates[slot]?.runtimeId ?? ""
  return runtimeNames.get(runtimeId) ?? runtimeDisplayName(runtimeId, group.request.candidates[slot]?.runtime)
}
