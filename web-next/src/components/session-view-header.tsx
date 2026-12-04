"use client"

import * as React from "react"
import { ArrowLeft } from "lucide-react"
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
  review?: React.ReactNode
  forwardControl?: React.ReactNode
  checkpoints?: React.ReactNode
  filesOpen?: boolean
  onToggleFiles?: () => void
  onBack?: () => void
}

type StatusTone = "neutral" | "green" | "amber" | "red"

const STATUS_TONE: Record<SessionStatusLabelKey, StatusTone> = {
  idle: "neutral",
  waiting: "amber",
  waitingApproval: "amber",
  running: "green",
  stopping: "amber",
  error: "red",
  limited: "red",
  suspectedStuck: "amber",
  pendingReview: "amber",
  fuse: "red",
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
  review,
  forwardControl,
  checkpoints,
  filesOpen,
  onToggleFiles,
  onBack,
}: SessionViewHeaderProps) {
  const tStatus = useTranslations("dashboard.sessionStatus")
  const tSession = useTranslations("dashboard.session")

  const statusKey = sessionHeaderStatusKey(status, { reviewState })
  const statusLabel = tStatus(statusKey)
  const tone = STATUS_TONE[statusKey]
  const runtimeName = session.runtimeName?.trim() || runtimeLabel(sessionRuntimeType(session))
  const meta = [runtimeName, projectName, connectorName].filter((value): value is string => Boolean(value?.trim())).join(" · ")

  return (
    <header
      data-slot="session-header"
      className="flex shrink-0 flex-wrap items-center gap-2.5 border-b border-border bg-card px-[18px] py-[9px] max-[820px]:flex-wrap max-[820px]:gap-x-1 max-[820px]:gap-y-0.5 max-[820px]:px-2"
    >
      {onBack ? (
        <button
          type="button"
          aria-label={tSession("backToList")}
          title={tSession("backToList")}
          data-slot="session-back"
          className="hidden size-8 shrink-0 items-center justify-center rounded-lg text-muted-foreground hover:bg-secondary hover:text-foreground max-[820px]:flex"
          onClick={onBack}
        >
          <ArrowLeft className="size-[18px]" aria-hidden="true" />
        </button>
      ) : null}

      <div className="min-w-0 flex-1 max-[820px]:min-w-[44px]">
        <div
          data-slot="session-title"
          className="truncate text-[15px] font-semibold leading-[1.3]"
          title={session.title ?? ""}
        >
          {session.title}
        </div>
        <div
          data-slot="session-meta"
          className="truncate text-xs leading-[1.3] text-muted-foreground max-[820px]:hidden"
        >
          {meta}
        </div>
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
            className={cn("size-[7px] shrink-0 rounded-full", DOT_CLASS[tone], statusKey === "running" && "animate-pulse")}
          />
          <span data-slot="session-status-text">{statusLabel}</span>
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
      </div>

      <div
        data-slot="session-meta-mobile"
        className="hidden w-full min-w-0 whitespace-nowrap text-xs leading-[1.3] text-muted-foreground max-[820px]:block"
      >
        {meta}
      </div>
    </header>
  )
}
