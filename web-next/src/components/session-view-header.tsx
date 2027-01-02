"use client"

import * as React from "react"
import { ArrowLeft, SlidersHorizontal } from "lucide-react"
import { useTranslations } from "next-intl"

import { cn } from "@/lib/utils"
import type { SessionView as SessionViewModel } from "@/lib/demo-api"
import type { RuntimeStatusValue } from "@/features/dashboard/types"
import { runtimeLabel } from "@/components/session/session-utils"
import { sessionHeaderStatusKey, type SessionStatusLabelKey } from "@/components/session/session-status"
import { sessionRuntimeType } from "@/features/dashboard/runtime-instances"

export type SessionHeaderStatus = RuntimeStatusValue | "disconnected" | "suspected_stuck"

type SessionViewHeaderProps = {
  session: SessionViewModel
  connectorName?: string | null
  projectName?: string | null
  status: SessionHeaderStatus
  /** Review-loop state; `decision_required` shows 熔断待拍板 instead of the runtime label. */
  reviewState?: string | null
  autoResume?: React.ReactNode
  resumeView?: import("@/features/auto-resume/api").ResumeView | null
  review?: React.ReactNode
  forwardControl?: React.ReactNode
  checkpoints?: React.ReactNode
  filesOpen?: boolean
  onToggleFiles?: () => void
  onBack?: () => void
}

type StatusTone = "neutral" | "green" | "amber" | "red" | "blue"

const STATUS_TONE: Record<SessionStatusLabelKey, StatusTone> = {
  idle: "neutral",
  waiting: "amber",
  waitingApproval: "amber",
  running: "green",
  stopping: "amber",
  error: "red",
  limited: "red",
  suspectedStuck: "amber",
  quotaRecovery: "blue",
  balanceRecovery: "blue",
  resuming: "blue",
  pendingReview: "amber",
  fuse: "red",
}

const TONE_CLASS: Record<StatusTone, string> = {
  neutral: "bg-secondary text-muted-foreground",
  blue: "bg-[#e9f3fd] text-[#23689e]",
  green: "bg-[#e9f6ef] text-[#17794a]",
  amber: "bg-[#fdf5e4] text-[#9a6a08]",
  red: "bg-[#fdeeee] text-[#b42b2b]",
}

const DOT_CLASS: Record<StatusTone, string> = {
  neutral: "bg-[#c8c8c0]",
  blue: "bg-[#23689e]",
  green: "bg-[#1f9d55]",
  amber: "bg-[#d9930d]",
  red: "bg-[#d93b3b]",
}

/**
 * The design's session top bar, left to right: title + meta, status capsule
 * (always with its full label), per-session auto-resume, review, forward, a
 * divider, checkpoints and files. No dashboard/sidebar toggle and no tools
 * entry: navigation lives in AppNav and the files panel is owned by this view.
 *
 * At 390 the title may truncate, but the AI · project · device meta keeps a
 * complete single line on its own row below the controls.
 */
export function SessionViewHeader({
  session,
  connectorName,
  projectName,
  status,
  reviewState,
  autoResume,
  resumeView,
  review,
  forwardControl,
  checkpoints,
  filesOpen,
  onToggleFiles,
  onBack,
}: SessionViewHeaderProps) {
  const tStatus = useTranslations("dashboard.sessionStatus")
  const tSession = useTranslations("dashboard.session")

  const [expanded, setExpanded] = React.useState(false)
  const [tools, setTools] = React.useState(false)
  React.useEffect(() => { setExpanded(false); setTools(false) }, [session.id])
  const statusKey = sessionHeaderStatusKey(status, { reviewState, resume: resumeView })
  const statusLabel = tStatus(statusKey)
  const tone = STATUS_TONE[statusKey]
  const runtimeName = session.runtimeName?.trim() || runtimeLabel(sessionRuntimeType(session))
  const meta = [runtimeName, projectName, connectorName].filter((value): value is string => Boolean(value?.trim())).join(" · ")

  return (
    <header
      data-slot="session-header"
      className="@container flex shrink-0 flex-wrap items-center gap-2 border-b border-border bg-card px-[18px] py-[9px] max-[821px]:px-2"
    >
      {onBack ? (
        <button
          type="button"
          aria-label={tSession("backToList")}
          title={tSession("backToList")}
          data-slot="session-back"
          className="hidden size-8 shrink-0 items-center justify-center rounded-lg text-muted-foreground hover:bg-secondary hover:text-foreground max-[821px]:flex"
          onClick={onBack}
        >
          <ArrowLeft className="size-[18px]" aria-hidden="true" />
        </button>
      ) : null}

      <div className="min-w-0 flex-1 @min-[700px]:min-w-56">
        <button type="button" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}
          data-slot="session-title"
          className={cn("w-full text-left text-[15px] font-semibold leading-[1.35] [overflow-wrap:anywhere]",
            expanded ? "max-h-32 overflow-y-auto" : "line-clamp-2")}
          title={session.title ?? ""}
        >
          {session.title}
        </button>
        <div data-slot="session-meta" className="truncate text-xs leading-[1.4] text-muted-foreground" title={meta}>
          {meta}
        </div>
      </div>
      <button type="button" title="会话工具" aria-label="会话工具" aria-expanded={tools}
        onClick={() => setTools(!tools)}
        className="flex size-8 shrink-0 items-center justify-center rounded-lg text-muted-foreground hover:bg-secondary @min-[700px]:order-2">
        <SlidersHorizontal className="size-4" />
      </button>
      <div className="flex basis-full flex-wrap items-center gap-1.5 @min-[700px]:basis-auto">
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
            className={cn("size-[7px] shrink-0 rounded-full", DOT_CLASS[tone], statusKey === "running" && "animate-pulse")}
          />
          <span data-slot="session-status-text">{statusLabel}</span>
        </span>
        {autoResume}
        {review}
        {forwardControl}
      </div>
      <div className={cn("order-3 w-full items-center justify-end gap-3 border-t pt-2", tools ? "flex" : "hidden")}>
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
      </div>

    </header>
  )
}
