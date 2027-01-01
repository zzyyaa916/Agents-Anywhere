"use client"

import * as React from "react"
import { useSessionNotifications } from "@/features/local-notifications"
import { useFontSize } from "@/features/settings-appearance"
import type { PanelImperativeHandle } from "react-resizable-panels"

import { SidebarProvider, SidebarInset, useSidebar } from "@/components/ui/sidebar"
import { DashboardSidebarControlsContext } from "@/components/dashboard-sidebar-controls"
import { SessionToolSidebarStateProvider } from "@/components/session-tool-sidebar-state"
import { SessionToolSidebarsHost } from "@/components/session-tool-sidebar"
import { WorkspaceSidebarControl } from "@/components/workspace-sidebar-control"
import { AppSidebar } from "@/components/app-sidebar"
import { TeamPortal } from "@/components/team/team-portal"
import { TaskComposer } from "@/components/task-composer"
import { SessionListColumn } from "@/components/session/session-list-column"
import { SessionView } from "@/components/session-view"
import { SettingsPage } from "@/components/pages/settings-page"
import { SettingsSidebar } from "@/components/settings/settings-sidebar"
import { SidebarSwitch } from "@/components/sidebar-switch"
import { AdminSidebar } from "@/components/admin/admin-sidebar"
import { DevicePage } from "@/components/pages/device-page"
import { UsagePage } from "@/components/pages/usage-page"
import { DevicesPage } from "@/components/pages/devices-page"
import { BoardPage, TasksPage } from "@/components/pages/board-page"
import { NewSessionPage } from "@/components/pages/new-session-page"
import { TokensAnywherePage } from "@/components/pages/tokens-anywhere-page"
import { MobileConnectionsPage } from "@/components/pages/mobile-connections-page"
import { WorkspaceProvider, useWorkspace } from "@/components/workspace-context"
import { LoadingState } from "@/components/loading-state"
import { AppNav } from "@/components/app-nav"
import { LiveBoardProvider } from "@/features/board/live-board"
import { GlobalTopBar } from "@/components/global-top-bar"
import { MobileNav } from "@/components/mobile-nav"
import { PairDeviceDialog } from "@/components/pair-device-dialog"
import { AgentSetupProvider } from "@/components/agent-setup-provider"
import { useAuth } from "@/components/auth/auth-context"
import { useIsMobile } from "@/hooks/use-mobile"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import {
  ResizableHandle,
  ResizablePanel,
  ResizablePanelGroup,
} from "@/components/ui/resizable"
import { useTranslations } from "next-intl"

const SIDEBAR_LAYOUT_STORAGE_KEY = "agents-anywhere-dashboard-sidebar-layout"
const DEFAULT_DESKTOP_LAYOUT = {
  "dashboard-sidebar": 256,
  "dashboard-main": 1024,
}

const SIDEBAR_MOTION_DURATION_MS = 220
const DESKTOP_SIDEBAR_MIN_WIDTH = 224

export function Demo() {
  const { session } = useAuth()
  return (
    <WorkspaceProvider>
      <AgentSetupProvider>
        <SessionToolSidebarStateProvider key={session?.userId ?? "signed-out"}>
          <SidebarProvider>
            <div className="flex h-svh w-full overflow-hidden">
              <AppNav />
              <div className="flex min-w-0 flex-1 flex-col">
                <LiveBoardProvider>
                  <GlobalTopBar />
                  <div className="min-h-0 flex-1">
                    <DashboardShell />
                  </div>
                </LiveBoardProvider>
              </div>
            </div>
            <MobileNav />
            <SessionToolSidebarsHost />
          </SidebarProvider>
        </SessionToolSidebarStateProvider>
      </AgentSetupProvider>
    </WorkspaceProvider>
  )
}

/** The sidebar slot: workspace by default, section navigation on standalone pages. */
type SidebarKind = "home" | "admin" | "settings"

// Administration and settings sit one level below the session list, so moving
// into them pushes their sidebar in and returning home pops it off again.
const SIDEBAR_DEPTH: Record<SidebarKind, number> = { home: 0, admin: 1, settings: 1 }

function renderSidebar(kind: string, contained: boolean) {
  if (kind === "admin") return <AdminSidebar contained={contained} />
  if (kind === "settings") return <SettingsSidebar contained={contained} />
  return <AppSidebar contained={contained} />
}

function WorkspaceNavigation({ contained = false }: { contained?: boolean }) {
  const { page } = useWorkspace()
  const { me } = useAuth()
  const kind: SidebarKind =
    page === "admin" && me?.role === "admin" ? "admin" : page === "settings" ? "settings" : "home"
  // The mobile sidebar is a sheet that closes on navigation; only the docked
  // sidebar switches in place.
  if (!contained) return renderSidebar(kind, false)
  return (
    <SidebarSwitch id={kind} depth={SIDEBAR_DEPTH[kind]}>
      {(layer) => renderSidebar(layer, true)}
    </SidebarSwitch>
  )
}

function DashboardShell() {
  useFontSize()
  const isMobile = useIsMobile()
  const { page, sessions } = useWorkspace()
  const { session } = useAuth()
  useSessionNotifications(session?.userId ?? "", sessions)
  // Top-level sections live directly under the main rail; only sessions keep the
  // workspace inventory sidebar.
  if (["settings", "admin"].includes(page)) {
    return (
      <SidebarInset className="h-full min-h-0 overflow-y-auto bg-background max-[821px]:pb-14">
        <WorkspaceMain />
      </SidebarInset>
    )
  }
  if (["usage", "board", "tasks", "devices", "new", "home", "session", "joint", "team", "device", "tokens-anywhere", "mobile-connections"].includes(page)) {
    return (
      <SidebarInset className="h-full min-h-0 overflow-auto bg-background">
        <WorkspaceMain />
      </SidebarInset>
    )
  }

  if (isMobile) {
    return (
      <>
        <WorkspaceNavigation />
        <SidebarInset className="h-full min-h-0 overflow-hidden overscroll-none bg-background">
          <WorkspaceSidebarControl><WorkspaceMain /></WorkspaceSidebarControl>
        </SidebarInset>
      </>
    )
  }

  return <DesktopResizableShell />
}

function DesktopResizableShell() {
  const { open, setOpen } = useSidebar()
  const desktopShellRef = React.useRef<HTMLDivElement | null>(null)
  const sidebarPanelRef = React.useRef<PanelImperativeHandle | null>(null)
  const sidebarMotionActiveRef = React.useRef(false)
  const sidebarMotionTimerRef = React.useRef<number | null>(null)
  const [sidebarResizeActive, setSidebarResizeActive] = React.useState(false)
  const [defaultLayout] = React.useState(() => {
    if (typeof window === "undefined") return DEFAULT_DESKTOP_LAYOUT

    const stored = window.localStorage.getItem(SIDEBAR_LAYOUT_STORAGE_KEY)
    if (!stored) return DEFAULT_DESKTOP_LAYOUT

    try {
      const layout = JSON.parse(stored) as Record<string, number>
      return typeof layout["dashboard-sidebar"] === "number" && typeof layout["dashboard-main"] === "number"
        ? layout
        : DEFAULT_DESKTOP_LAYOUT
    } catch {
      return DEFAULT_DESKTOP_LAYOUT
    }
  })
  const [sidebarWidth, setSidebarWidth] = React.useState(
    defaultLayout["dashboard-sidebar"] ?? DEFAULT_DESKTOP_LAYOUT["dashboard-sidebar"]
  )

  const beginSidebarMotion = React.useCallback(() => {
    sidebarMotionActiveRef.current = true
    if (sidebarMotionTimerRef.current !== null) {
      window.clearTimeout(sidebarMotionTimerRef.current)
    }
    sidebarMotionTimerRef.current = window.setTimeout(() => {
      sidebarMotionActiveRef.current = false
      sidebarMotionTimerRef.current = null
      const panel = sidebarPanelRef.current
      if (panel && !panel.isCollapsed()) {
        setSidebarWidth(panel.getSize().inPixels)
      }
    }, SIDEBAR_MOTION_DURATION_MS + 40)
  }, [])

  React.useEffect(() => () => {
    if (sidebarMotionTimerRef.current !== null) {
      window.clearTimeout(sidebarMotionTimerRef.current)
    }
  }, [])

  React.useEffect(() => {
    const panel = sidebarPanelRef.current
    if (!panel) return

    if (open && panel.isCollapsed()) {
      beginSidebarMotion()
      panel.expand()
      return
    }

    if (!open && !panel.isCollapsed()) {
      beginSidebarMotion()
      panel.collapse()
    }
  }, [beginSidebarMotion, open])

  const collapseSidebar = React.useCallback(() => {
    const panel = sidebarPanelRef.current
    if (panel && !panel.isCollapsed()) {
      beginSidebarMotion()
      panel.collapse()
    }
    setOpen(false, { persist: false })
  }, [beginSidebarMotion, setOpen])

  const toggleSidebar = React.useCallback(() => {
    const panel = sidebarPanelRef.current
    if (open) {
      if (panel && !panel.isCollapsed()) {
        beginSidebarMotion()
        panel.collapse()
      }
      setOpen(false, { persist: false })
      return
    }

    if (panel?.isCollapsed()) {
      beginSidebarMotion()
      panel.expand()
    }
    setOpen(true, { persist: false })
  }, [beginSidebarMotion, open, setOpen])

  const sidebarControls = React.useMemo(
    () => ({ open, collapseSidebar, toggleSidebar }),
    [open, collapseSidebar, toggleSidebar]
  )
  const panelMotionClassName = sidebarResizeActive
    ? "[&>[data-panel]]:transition-none"
    : "[&>[data-panel]]:transition-[flex-grow] [&>[data-panel]]:duration-[220ms] [&>[data-panel]]:ease-[cubic-bezier(0.16,1,0.3,1)] motion-reduce:[&>[data-panel]]:transition-none"

  return (
    <DashboardSidebarControlsContext.Provider value={sidebarControls}>
      <div
        ref={desktopShellRef}
        className="flex h-full min-h-0 w-full flex-col overflow-hidden overscroll-none bg-background"
        style={{
          "--desktop-sidebar-width": `${Math.max(sidebarWidth, DESKTOP_SIDEBAR_MIN_WIDTH)}px`,
        } as React.CSSProperties}
      >
        <ResizablePanelGroup
          id="agents-anywhere-dashboard-sidebar"
          defaultLayout={defaultLayout}
          onLayoutChanged={(layout, meta) => {
            if (meta.isUserInteraction) {
              window.localStorage.setItem(SIDEBAR_LAYOUT_STORAGE_KEY, JSON.stringify(layout))
            }
          }}
          direction="horizontal"
          className={`min-h-0 flex-1 overflow-hidden overscroll-none bg-background ${panelMotionClassName}`}
        >
          <ResizablePanel
            id="dashboard-sidebar"
            panelRef={sidebarPanelRef}
            collapsible
            collapsedSize={0}
            defaultSize="16rem"
            minSize="14rem"
            maxSize="28rem"
            onResize={(size) => {
              const isCollapsed = sidebarPanelRef.current?.isCollapsed() ?? size.inPixels <= 1
              if (!sidebarMotionActiveRef.current && !isCollapsed) {
                desktopShellRef.current?.style.setProperty(
                  "--desktop-sidebar-width",
                  `${Math.max(size.inPixels, DESKTOP_SIDEBAR_MIN_WIDTH)}px`,
                )
                setSidebarWidth(size.inPixels)
              }
              const nextOpen = !isCollapsed
              if (nextOpen !== open) {
                setOpen(nextOpen, { persist: false })
              }
            }}
            className="min-w-0"
            style={{ overflow: "hidden" }}
          >
            <div
              className="h-full shrink-0 overflow-hidden"
              style={{ width: Math.max(sidebarWidth, DESKTOP_SIDEBAR_MIN_WIDTH) }}
            >
              <WorkspaceNavigation contained />
            </div>
          </ResizablePanel>
          <ResizableHandle
            className="bg-transparent"
            onPointerDown={(event) => {
              event.currentTarget.setPointerCapture(event.pointerId)
              setSidebarResizeActive(true)
            }}
            onPointerUp={(event) => {
              if (event.currentTarget.hasPointerCapture(event.pointerId)) {
                event.currentTarget.releasePointerCapture(event.pointerId)
              }
              setSidebarResizeActive(false)
            }}
            onPointerCancel={() => setSidebarResizeActive(false)}
            onLostPointerCapture={() => setSidebarResizeActive(false)}
          />
          <ResizablePanel id="dashboard-main" minSize={0} className="min-w-0">
            <SidebarInset className="h-full min-h-0 overflow-hidden overscroll-none bg-background">
              <WorkspaceSidebarControl><WorkspaceMain /></WorkspaceSidebarControl>
            </SidebarInset>
          </ResizablePanel>
        </ResizablePanelGroup>
      </div>
    </DashboardSidebarControlsContext.Provider>
  )
}

function WorkspaceMain() {
  const { me } = useAuth()
  const {
    page,
    newSessionProjectId,
    newSessionFrom,
    creationEditorDraft,
    isLoading,
    routeReady,
    firstDevicePromptOpen,
    pairDeviceDialogOpen,
    closeFirstDevicePrompt,
    openPairDeviceDialog,
    closePairDeviceDialog,
    refreshData,
    replaceHome,
  } = useWorkspace()
  const t = useTranslations("dashboard.firstDevice")
  const isNewSession = page === "home" || page === "new"
  const isAdmin = me?.role === "admin"
  // Members who land on an administration route go home instead of seeing
  // an empty admin shell; the hash is replaced so Back does not loop.
  React.useEffect(() => {
    if (routeReady && page === "admin" && me && !isAdmin) replaceHome()
  }, [isAdmin, me, page, replaceHome, routeReady])
  // Administration and personal settings render without the workspace inventory.
  const standalonePage = page === "admin" || page === "settings"
  if (!routeReady || (page === "admin" && !isAdmin) || (!standalonePage && !isNewSession && isLoading)) {
    return <LoadingState className="h-full bg-background" />
  }
  const content =
    page === "joint" || page === "team" ? <TeamPortal /> :
    page === "settings" ? <SettingsPage /> :
    page === "admin" ? <SettingsPage /> :
    page === "tokens-anywhere" ? <TokensAnywherePage /> :
    page === "mobile-connections" ? <MobileConnectionsPage /> :
    page === "session" ? <SessionView /> :
    page === "device" ? <DevicePage /> :
    page === "usage" ? <UsagePage /> :
    page === "devices" ? <DevicesPage /> :
    page === "board" ? <BoardPage /> :
    page === "tasks" ? <TasksPage /> :
    page === "new" ? <NewSessionPage key={JSON.stringify([newSessionProjectId, newSessionFrom])} projectId={newSessionProjectId ?? undefined} fromTeam={newSessionFrom === "team"} /> :
    <div data-slot="session-home" className="flex h-full min-h-0 overflow-hidden bg-background max-[821px]:pb-14">
      <SessionListColumn />
      <div data-slot="session-home-composer" className="flex min-w-0 flex-1 flex-col overflow-auto max-[821px]:hidden">
        {creationEditorDraft ? <TaskComposer /> : <NewSessionPage embedded />}
      </div>
    </div>
  return (
    <>
      {content}
      <AlertDialog open={firstDevicePromptOpen} onOpenChange={(open: boolean) => {
        if (!open) closeFirstDevicePrompt()
      }}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t("title")}</AlertDialogTitle>
            <AlertDialogDescription>{t("description")}</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{t("later")}</AlertDialogCancel>
            <AlertDialogAction onClick={openPairDeviceDialog}>{t("addDevice")}</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
      <PairDeviceDialog
        open={pairDeviceDialogOpen}
        onOpenChange={(open) => {
          if (!open) closePairDeviceDialog()
        }}
        onConnectorCreated={() => {
          refreshData()
        }}
      />
    </>
  )
}
