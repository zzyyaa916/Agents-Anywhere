"use client"

import { FileAccessSessionProvider } from "@/features/files/file-access-session"
import * as React from "react"
import { useSessionForward } from "@/components/session/session-forward"
import { SessionUsageNotice } from "@/components/account-usage"
import { useAutoResumeControl } from "@/components/auto-resume-control"
import { ReviewLoopControls } from "@/components/review-loop-controls"
import { SessionCheckpoints } from "@/components/session-checkpoints"

import { SessionDetail, type SessionMemorySnapshot } from "@/components/session-detail"
import {
  clampSessionToolSidebarWidth,
  sessionToolSidebarWidth,
  useSessionToolSidebar,
} from "@/components/session-tool-sidebar"
import {
  updateSessionReviewTimeline,
  updateSessionToolSidebarHostBounds,
  useSessionToolSidebarStore,
} from "@/components/session-tool-sidebar-state"
import { SessionViewHeader } from "@/components/session-view-header"
import {
  SessionFilePreviewProvider,
  type SessionFilePreviewTarget,
} from "@/components/session/session-file-preview-context"
import { PopupBlockedDialog } from "@/components/session-runtime-panels"
import { SessionListColumn } from "@/components/session/session-list-column"
import { useAuth } from "@/components/auth/auth-context"
import { useWorkspace } from "@/components/workspace-context"
import { useIsMobile } from "@/hooks/use-mobile"
import { useTranslations } from "next-intl"
import { SessionSkeleton } from "@/components/session/session-skeleton"
import type { SessionReviewTarget } from "@/components/session/session-review-model"
import { useSessionStuck } from "./scheduled-jobs"
import { SessionFilesPanel } from "@/components/session/session-files-panel"
import type { SessionHeaderStatus } from "@/components/session-view-header"
import { cn } from "@/lib/utils"

type ElementBounds = {
  left: number
  width: number
}

export function SessionView() {
  const { session: authSession } = useAuth()
  const t = useTranslations("dashboard.session")
  const [memorySnapshot, setMemorySnapshot] = React.useState<SessionMemorySnapshot | null>(null)
  const [filesOpen, setFilesOpen] = React.useState(false)
  const [mobileChatOpen, setMobileChatOpen] = React.useState(true)
  const isMobile = useIsMobile()
  const {
    activeSessionId,
    activeSession,
    activeSessionFallback,
    activeSessionPending,
    connectors,
    projects,
    setPanelMode,
    upsertSession,
    reportSessionStreamProgress,
    markSessionRead,
    openSession,
  } = useWorkspace()
  const session = activeSession
  const detailSessionId = activeSessionId ?? session?.id ?? null
  const connector = connectors.find((item) => item.id === session?.connectorId)
  const project = projects.find((item) => item.id === session?.projectId)
  const token = authSession?.accessToken ?? null
  const staleSession = memorySnapshot?.session.id === detailSessionId ? memorySnapshot.session : null
  const sessionForward = useSessionForward(token ?? "", staleSession ?? session, true)
  const connectorId = session?.connectorId ?? null
  const root = session?.cwd ?? "."
  const viewRef = React.useRef<HTMLDivElement | null>(null)
  const viewBounds = useElementBounds(viewRef, Boolean(session))
  const toolSidebarStore = useSessionToolSidebarStore()
  const toolSidebar = useSessionToolSidebar({
    sessionId: session?.id ?? activeSessionId,
    userId: authSession?.userId ?? null,
    token,
    connectorId,
    root,
    terminalLabel: t("tools.terminal"),
  })
  const previousToolSidebarExpanded = usePrevious(toolSidebar.expanded)
  const handleOpenReview = React.useCallback((target?: SessionReviewTarget) => {
    toolSidebar.openReview(target)
  }, [toolSidebar.openReview])

  React.useEffect(() => {
    if (activeSessionId) setMobileChatOpen(true)
  }, [activeSessionId])

  const defaultToolSidebarWidth = sessionToolSidebarWidth(viewBounds.width)
  const toolSidebarWidth = clampSessionToolSidebarWidth(
    toolSidebar.preferredWidth ?? defaultToolSidebarWidth,
    viewBounds.width,
  )
  const reservedSidebarWidth = toolSidebar.open && !toolSidebar.expanded && !isMobile && viewBounds.width >= 720
    ? toolSidebarWidth
    : 0
  const toolSidebarExpanded = toolSidebar.open && (toolSidebar.expanded || isMobile || viewBounds.width < 720)
  const toolSidebarMotionEnabled = !toolSidebar.resizing
    && !toolSidebar.expanded
    && previousToolSidebarExpanded !== true

  const handleOpenFilePreview = React.useCallback(
    (target: SessionFilePreviewTarget) => {
      setPanelMode("files", "closed")
      toolSidebar.openFilePreview(target)
    },
    [setPanelMode, toolSidebar.openFilePreview],
  )

  const handleMemorySnapshotUpdated = React.useCallback((snapshot: SessionMemorySnapshot | null) => {
    if (!detailSessionId) {
      setMemorySnapshot(null)
      return
    }
    const currentSnapshot = snapshot?.session.id === detailSessionId ? snapshot : null
    setMemorySnapshot(currentSnapshot)
    updateSessionReviewTimeline(
      toolSidebarStore,
      detailSessionId,
      currentSnapshot
        ? {
            items: currentSnapshot.items,
            hasMore: currentSnapshot.hasMore,
            nextSeq: currentSnapshot.nextSeq,
            resetVersion: currentSnapshot.timelineResetVersion,
          }
        : null,
    )
  }, [detailSessionId, toolSidebarStore])

  React.useLayoutEffect(() => {
    // A remounted page has no measured width on its first render. Keep the
    // previous host bounds until measurement so mounted editors/terminals survive.
    if (!session || viewBounds.width <= 0) return
    updateSessionToolSidebarHostBounds(toolSidebarStore, viewBounds)
  }, [session, toolSidebarStore, viewBounds])

  React.useLayoutEffect(() => {
    setMemorySnapshot(null)
    if (detailSessionId) {
      updateSessionReviewTimeline(toolSidebarStore, detailSessionId, null)
    }
  }, [detailSessionId, toolSidebarStore])

  React.useEffect(() => {
    if (activeSessionId) markSessionRead(activeSessionId)
  }, [activeSessionId, markSessionRead])

  const markActiveSessionRead = React.useCallback(() => {
    if (activeSessionId) markSessionRead(activeSessionId)
  }, [activeSessionId, markSessionRead])

  const runtimeStatus = (staleSession ? memorySnapshot?.state?.status : null) ?? session?.status
  // Health warnings refer only to a live turn, never to a paused quota wait.
  const stuck = useSessionStuck(token ?? "", runtimeStatus === "running" ? detailSessionId ?? "" : "")
  const resume = useAutoResumeControl({
    token: token ?? "", sessionId: detailSessionId ?? session?.id ?? "",
    runtime: session?.runtime, runtimeStatus,
  })
  const headerStatus: SessionHeaderStatus = stuck && runtimeStatus === "running"
    ? "suspected_stuck"
    : connector?.status === "offline"
      ? "disconnected"
      : runtimeStatus ?? "idle"
  const turnInProgress = runtimeStatus === "waiting"
    || runtimeStatus === "pending"
    || runtimeStatus === "running"
    || runtimeStatus === "stopping"
    || runtimeStatus === "waiting_approval"
  const checkpointTarget = session?.runtimeId
    ? { runtime: session.runtime, runtimeId: session.runtimeId, selections: {} }
    : null
  const toggleFiles = () => {
    const next = !filesOpen
    setFilesOpen(next)
    if (next) toolSidebar.collapseSidebar()
  }

  const listColumn = (
    <SessionListColumn
      onOpenSession={() => setMobileChatOpen(true)}
      className={session && mobileChatOpen ? "max-[821px]:hidden" : undefined}
    />
  )

  if (!session) {
    if (activeSessionPending) return <SessionSkeleton />
    return (
      <div className="flex h-full min-h-0 overflow-hidden bg-background">
        {listColumn}
        <div className="flex min-w-0 flex-1 items-center justify-center overflow-hidden bg-background text-sm text-muted-foreground max-[821px]:hidden">
          {t("noSelected")}
        </div>
      </div>
    )
  }

  return (
    <FileAccessSessionProvider sessionId={activeSessionId ?? null}>
      <div
        ref={viewRef}
        data-slot="session-view"
        aria-hidden={toolSidebarExpanded || undefined}
        inert={toolSidebarExpanded || undefined}
        className={cn(
          "flex h-full min-h-0 overflow-hidden overscroll-none bg-background max-[821px]:pb-14",
          toolSidebarMotionEnabled
            ? "transition-[padding-right] duration-[220ms] ease-[cubic-bezier(0.16,1,0.3,1)] motion-reduce:transition-none"
            : "transition-none",
        )}
        style={{ paddingRight: reservedSidebarWidth }}
        onPointerDownCapture={markActiveSessionRead}
        onFocusCapture={markActiveSessionRead}
        onKeyDownCapture={markActiveSessionRead}
      >
        {listColumn}

        <div
          data-slot="session-chat"
          className={cn(
            "flex min-w-0 flex-1 flex-col overflow-hidden",
            !mobileChatOpen && "max-[821px]:hidden",
          )}
        >
          <SessionViewHeader
            session={session}
            connectorName={connector?.name}
            projectName={project?.name}
            status={headerStatus}
            reviewState={staleSession?.reviewState ?? session.reviewState}
            autoResume={token ? resume.control : null}
            resumeView={runtimeStatus === "running" ? null : resume.view}
            review={token ? <ReviewLoopControls token={token} sessionId={detailSessionId ?? session.id} /> : null}
            forwardControl={sessionForward.control}
            checkpoints={token ? (
              <SessionCheckpoints
                key={detailSessionId ?? session.id}
                token={token}
                sessionId={detailSessionId ?? session.id}
                idle={runtimeStatus === "idle"}
                target={checkpointTarget}
                onFork={openSession}
              />
            ) : null}
            filesOpen={filesOpen}
            onToggleFiles={toggleFiles}
            onBack={() => setMobileChatOpen(false)}
          />

          <SessionUsageNotice connectorId={session.connectorId} runtimeId={session.runtimeId} />
          <div className="min-h-0 flex-1 overflow-hidden">
            {token ? (
              <SessionFilePreviewProvider onOpenFilePreview={handleOpenFilePreview}>
                <SessionDetail
                  onForwardCommand={sessionForward.handleCommand}
                  token={token}
                  sessionId={detailSessionId ?? session.id}
                  fallbackSession={activeSessionFallback}
                  connectorDeviceOs={connector?.deviceOs}
                  onOpenReview={handleOpenReview}
                  onSessionUpdated={upsertSession}
                  onMemorySnapshotUpdated={handleMemorySnapshotUpdated}
                  onStreamProgress={reportSessionStreamProgress}
                />
              </SessionFilePreviewProvider>
            ) : (
              <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
                {t("signInRequired")}
              </div>
            )}
          </div>
        </div>

        {token && filesOpen ? (
          <SessionFilesPanel
            key={session.id}
            token={token}
            connectorId={session.connectorId}
            connectorDeviceOs={connector?.deviceOs}
            root={root}
            items={memorySnapshot?.items ?? []}
            turnInProgress={turnInProgress}
            onClose={() => setFilesOpen(false)}
          />
        ) : null}
      </div>

      <PopupBlockedDialog />
    </FileAccessSessionProvider>
  )
}

function usePrevious<T>(value: T) {
  const ref = React.useRef<T | undefined>(undefined)
  React.useEffect(() => {
    ref.current = value
  }, [value])
  return ref.current
}

function useElementBounds(
  ref: React.RefObject<HTMLElement | null>,
  enabled: boolean,
): ElementBounds {
  const [bounds, setBounds] = React.useState<ElementBounds>({ left: 0, width: 0 })

  React.useLayoutEffect(() => {
    if (!enabled) return
    const element = ref.current
    if (!element) return

    let frame: number | null = null
    const update = () => {
      if (frame !== null) window.cancelAnimationFrame(frame)
      frame = window.requestAnimationFrame(() => {
        const rect = element.getBoundingClientRect()
        setBounds((current) => {
          const next = { left: Math.round(rect.left), width: Math.round(rect.width) }
          return current.left === next.left && current.width === next.width ? current : next
        })
        frame = null
      })
    }

    update()
    const observer = new ResizeObserver(update)
    observer.observe(element)
    window.addEventListener("resize", update)
    return () => {
      if (frame !== null) window.cancelAnimationFrame(frame)
      observer.disconnect()
      window.removeEventListener("resize", update)
    }
  }, [enabled, ref])

  return bounds
}
