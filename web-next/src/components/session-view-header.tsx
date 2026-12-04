"use client"

import * as React from "react"
import { Download, Loader2 } from "lucide-react"
import { toast } from "sonner"
import { useTranslations } from "next-intl"

import { Button } from "@/components/ui/button"
import { HoverCard, HoverCardContent, HoverCardTrigger } from "@/components/ui/hover-card"
import { Input } from "@/components/ui/input"
import { DashboardSidebarToggle } from "@/components/dashboard-sidebar-toggle"
import { WorkspaceSidebarToggleButton } from "@/components/workspace-sidebar-toggle-button"
import { useWorkspace } from "@/components/workspace-context"
import type { SessionMemorySnapshot } from "@/components/session-detail"
import type { RuntimeStatusValue } from "@/features/dashboard/types"
import type { SessionView as SessionViewModel } from "@/lib/demo-api"
import { runtimeLabel } from "@/components/session/session-utils"
import { sessionRuntimeType } from "@/features/dashboard/runtime-instances"
import { cn } from "@/lib/utils"

export type SessionHeaderStatus = RuntimeStatusValue | "disconnected" | "suspected_stuck"

type SessionViewHeaderProps = {
  session: SessionViewModel
  connectorName?: string | null
  projectName?: string | null
  status: SessionHeaderStatus
  memorySnapshot: SessionMemorySnapshot | null
  onExportMemoryTimeline?: () => void
  onExportRemoteTimeline?: () => void
  exporting?: boolean
  autoResume?: React.ReactNode
  review?: React.ReactNode
  forwardControl?: React.ReactNode
  checkpoints?: React.ReactNode
  filesOpen?: boolean
  onToggleFiles?: () => void
  toolsOpen?: boolean
  onToggleTools?: () => void
}

const STATUS_KEY = {
  idle: "idle",
  pending: "pending",
  waiting: "waiting",
  running: "running",
  stopping: "stopping",
  waiting_approval: "waitingApproval",
  error: "error",
  limited: "limited",
  blocked: "blocked",
  disconnected: "disconnected",
  suspected_stuck: "suspectedStuck",
} as const

type StatusTone = "neutral" | "green" | "amber" | "red"

const STATUS_TONE: Record<SessionHeaderStatus, StatusTone> = {
  idle: "neutral",
  pending: "amber",
  waiting: "amber",
  running: "green",
  stopping: "amber",
  waiting_approval: "amber",
  error: "red",
  limited: "red",
  blocked: "red",
  disconnected: "neutral",
  suspected_stuck: "amber",
}

const TONE_CLASS: Record<StatusTone, string> = {
  neutral: "bg-secondary text-muted-foreground",
  green: "bg-[#e9f6ef] text-[#17794a]",
  amber: "bg-[#fdf5e4] text-[#9a6a08]",
  red: "bg-[#fdeeee] text-[#b42b2b]",
}

const DOT_CLASS: Record<StatusTone, string> = {
  neutral: "bg-[#c8c8c0]",
  green: "bg-[#1f9d55]",
  amber: "bg-[#d9930d]",
  red: "bg-[#d93b3b]",
}

export function SessionViewHeader({
  session,
  connectorName,
  projectName,
  status,
  memorySnapshot,
  onExportMemoryTimeline,
  onExportRemoteTimeline,
  exporting,
  autoResume,
  review,
  forwardControl,
  checkpoints,
  filesOpen,
  onToggleFiles,
  toolsOpen,
  onToggleTools,
}: SessionViewHeaderProps) {
  const { renameSession } = useWorkspace()
  const tSession = useTranslations("dashboard.session")
  const tStatus = useTranslations("dashboard.sessionStatus")
  const [editingTitle, setEditingTitle] = React.useState(false)
  const [titleDraft, setTitleDraft] = React.useState(session.title ?? "")
  const [renaming, setRenaming] = React.useState(false)

  React.useEffect(() => {
    if (!editingTitle) setTitleDraft(session.title ?? "")
  }, [editingTitle, session.title])

  const cancelRename = React.useCallback(() => {
    setTitleDraft(session.title ?? "")
    setEditingTitle(false)
  }, [session.title])

  const submitRename = React.useCallback(async () => {
    const nextTitle = titleDraft.trim()
    if (!nextTitle) {
      cancelRename()
      return
    }
    if (renaming) return
    if (nextTitle === session.title) {
      setEditingTitle(false)
      return
    }
    setRenaming(true)
    try {
      const ok = await renameSession(session.id, nextTitle)
      if (ok) setEditingTitle(false)
      else toast.error(tSession("renameFailed"))
    } finally {
      setRenaming(false)
    }
  }, [cancelRename, renameSession, renaming, session.id, session.title, tSession, titleDraft])

  const statusLabel = tStatus(STATUS_KEY[status])
  const tone = STATUS_TONE[status]
  const runtimeName = session.runtimeName?.trim() || runtimeLabel(sessionRuntimeType(session))
  const meta = [runtimeName, projectName, connectorName].filter((value): value is string => Boolean(value?.trim())).join(" · ")

  return (
    <header
      data-slot="session-header"
      className="flex h-[50px] shrink-0 items-center gap-2.5 border-b border-border bg-card px-[18px] max-[820px]:gap-1 max-[820px]:px-2"
    >
      <DashboardSidebarToggle />
      <div className="flex min-w-0 flex-1 flex-col justify-center">
        {editingTitle ? (
          <Input
            autoFocus
            value={titleDraft}
            onChange={(event) => setTitleDraft(event.currentTarget.value)}
            onBlur={cancelRename}
            onKeyDown={(event) => {
              if (event.nativeEvent.isComposing) return
              if (event.key === "Enter") {
                event.preventDefault()
                void submitRename()
              }
              if (event.key === "Escape") {
                event.preventDefault()
                cancelRename()
              }
            }}
            disabled={renaming}
            aria-label={tSession("renameTitle")}
            className="h-7 min-w-0 w-full max-w-[min(28rem,60vw)] rounded-lg text-sm"
          />
        ) : (
          <button
            type="button"
            className="block w-full truncate rounded-md text-left text-[15px] font-semibold leading-[1.3] hover:bg-accent hover:text-accent-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            title={tSession("renameTitle")}
            onClick={() => {
              setTitleDraft(session.title ?? "")
              setEditingTitle(true)
            }}
          >
            {session.title}
          </button>
        )}
        <SessionMetaLine
          meta={meta}
          session={session}
          connectorName={connectorName}
          memorySnapshot={memorySnapshot}
          onExportMemoryTimeline={onExportMemoryTimeline}
          onExportRemoteTimeline={onExportRemoteTimeline}
          exporting={exporting}
        />
      </div>

      <div className="flex shrink-0 items-center gap-1.5 max-[820px]:gap-1">
        <span
          data-slot="session-status"
          className={cn(
            "inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs",
            TONE_CLASS[tone],
          )}
          title={statusLabel}
        >
          <span
            aria-hidden="true"
            className={cn("size-[7px] shrink-0 rounded-full", DOT_CLASS[tone], status === "running" && "animate-pulse")}
          />
          <span className="max-[820px]:hidden">{statusLabel}</span>
        </span>
        {autoResume}
        {review}
        {forwardControl}
        <span aria-hidden="true" className="mx-0.5 h-5 w-px shrink-0 bg-border max-[820px]:hidden" />
        {checkpoints}
        <button
          type="button"
          aria-label={tSession("tools.files")}
          title={tSession("tools.files")}
          aria-pressed={filesOpen}
          data-slot="session-files-toggle"
          className={cn(
            "flex size-8 shrink-0 items-center justify-center rounded-lg hover:bg-secondary hover:text-foreground",
            filesOpen ? "bg-secondary text-foreground" : "text-muted-foreground",
          )}
          onClick={onToggleFiles}
        >
          <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" aria-hidden="true">
            <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
          </svg>
        </button>
        {!toolsOpen && onToggleTools ? (
          <WorkspaceSidebarToggleButton
            side="right"
            aria-expanded={false}
            aria-label={tSession("tools.toggle")}
            title={tSession("tools.toggle")}
            data-slot="session-tool-sidebar-toggle"
            className="max-[820px]:hidden"
            onClick={onToggleTools}
          />
        ) : null}
      </div>
    </header>
  )
}

function SessionMetaLine({
  meta,
  session,
  connectorName,
  memorySnapshot,
  onExportMemoryTimeline,
  onExportRemoteTimeline,
  exporting,
}: {
  meta: string
  session: SessionViewModel
  connectorName?: string | null
  memorySnapshot: SessionMemorySnapshot | null
  onExportMemoryTimeline?: () => void
  onExportRemoteTimeline?: () => void
  exporting?: boolean
}) {
  const t = useTranslations("dashboard.session")
  const displayRuntimeType = session.runtimeTypeDisplayName?.trim() || runtimeLabel(sessionRuntimeType(session))
  const displayRuntime = session.runtimeName?.trim() || displayRuntimeType
  const timelineSummary = memorySnapshot
    ? t("timelineSummary", { count: memorySnapshot.items.length, seq: memorySnapshot.nextSeq })
    : t("memoryLoading")
  const interactionsSummary = memorySnapshot
    ? t("interactionsPending", { count: memorySnapshot.pendingInteractionCount })
    : t("memoryLoading")
  const rows = [
    [t("device"), connectorName ?? session.connectorId],
    [t("runtime"), displayRuntime],
    [t("runtimeType"), displayRuntimeType],
    [t("status"), `${memorySnapshot?.state?.status ?? memorySnapshot?.session.status ?? session.status} · ${session.connectorStatus}`],
    [t("workspace"), memorySnapshot?.session.cwd ?? session.cwd ?? t("none")],
    [t("sessionId"), session.id],
    [t("externalId"), memorySnapshot?.session.externalSessionId ?? t("none")],
    [t("timeline"), timelineSummary],
    [t("interactions"), interactionsSummary],
  ] as const

  return (
    <HoverCard openDelay={120} closeDelay={80}>
      <HoverCardTrigger asChild>
        <button type="button" className="block w-full max-w-full cursor-default truncate rounded-md text-left text-xs leading-[1.3] text-muted-foreground">
          {meta}
        </button>
      </HoverCardTrigger>
      <HoverCardContent align="start" sideOffset={10} className="w-[420px] rounded-xl p-4">
        <div className="space-y-4">
          <h2 className="text-sm font-semibold">{t("overview")}</h2>
          <div className="grid grid-cols-[120px_minmax(0,1fr)] gap-x-4 gap-y-2 text-sm">
            {rows.map(([name, value]) => (
              <React.Fragment key={name}>
                <div className="text-muted-foreground">{name}</div>
                <div className="min-w-0 truncate font-medium text-popover-foreground">{value}</div>
              </React.Fragment>
            ))}
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" size="sm" className="font-normal" onClick={onExportMemoryTimeline} disabled={!memorySnapshot}>
              <Download className="size-3.5" />
              {t("exportMemoryTimelineJson")}
            </Button>
            <Button variant="outline" size="sm" className="font-normal" onClick={onExportRemoteTimeline} disabled={exporting}>
              {exporting ? <Loader2 className="size-3.5 animate-spin" /> : <Download className="size-3.5" />}
              {exporting ? t("exportingTimeline") : t("exportRemoteTimelineJson")}
            </Button>
          </div>
        </div>
      </HoverCardContent>
    </HoverCard>
  )
}
