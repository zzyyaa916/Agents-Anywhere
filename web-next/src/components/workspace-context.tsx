"use client"
import { dispatchSkillChange } from "@/features/skills/changes"

import * as React from "react"
import { toast } from "sonner"
import { AccountUsageProvider } from "@/components/account-usage"
import {
  defaultFilter,
  listConnectors as listMockConnectors,
  listSessions as listMockSessions,
  patchSession as patchMockSession,
  type ConnectorView,
  type FilterValue,
  type SessionView as DemoSessionView,
} from "@/lib/demo-api"
import { useAuth } from "@/components/auth/auth-context"
import {
  DEFAULT_ADMIN_SECTION,
  legacyAdminRoutes,
  parseAdminSection,
  type AdminSection,
} from "@/features/admin/navigation"
import { dashboardApi } from "@/features/dashboard/api"
import { modelConfigApi } from "@/features/model-config/api"
import { resolveWorkspaceProject } from "@/features/dashboard/project-workspaces"
import type {
  ConnectorView as RealConnectorView,
  DashboardSnapshotMessage,
  DeviceRuntimeView,
  ModelConfigOverview,
  ProjectCreateRequest,
  ProjectPatchRequest,
  ProjectView,
  SessionLocalTimelineState,
  SessionRuntimeState,
  SessionView as RealSessionView,
  TimelineItem,
  AttachmentRef,
} from "@/features/dashboard/types"
import {
  isOptimisticTimelineItem,
  markOptimisticItemFailed,
  mergeTimelineItems,
  timelineClientMessageId,
  withServerAttachments,
} from "@/components/session/optimistic-timeline"
import { sortSessionViews } from "@/components/session/session-list-order"
import { useSessionCreation } from "@/components/session/use-session-creation"
import { isApiError } from "@/lib/api/errors"

// ─── Panel / page types ───────────────────────────────────────

export type PanelId = "files" | "terminal"
export type PanelMode = "docked" | "floating" | "closed"

/**
 * Page names that map to hash routes:
 *   home                         →  #/
 *   session/:id                  →  #/session/s1
 *   settings/:tab                →  #/settings/account
 *   dashboard                    →  #/dashboard
 *   team                         →  #/team
 *   service                      →  #/service
 *   mobile-connections           →  #/mobile-connections
 *   home + project prefill       →  #/new-session/proj-1
 *   device/:id                   →  #/device/conn-3
 */
export type AppPage = "joint" | "team" | "home" | "new" | "session" | "settings" | "admin" | "mobile-connections" | "tokens-anywhere" | "device" | "usage" | "board" | "tasks" | "devices"

export type WorkspaceSessionView = DemoSessionView & {
  projectId?: string | null
  reviewState?: string | null
  quotaLimit?: { state?: string } | null
}

type SessionView = WorkspaceSessionView

export type ComposerInsertion = {
  id: number
  sessionId: string
  text: string
}

export type OptimisticSessionMessage = {
  clientMessageId: string
  sessionId: string
  item: TimelineItem
  session?: RealSessionView
  state?: SessionRuntimeState
  localSessionId?: string
}

// ─── Hash routing helpers ─────────────────────────────────────

type ParsedRoute =
  | { page: "home"; projectId?: string }
  | { page: "new"; projectId?: string; from?: "team" }
  | { page: "session"; sessionId: string }
  | { page: "joint"; groupId?: string }
  | { page: "team"; groupId?: string }
  | { page: "settings"; tab: string }
  | { page: "admin"; section: AdminSection }
  | { page: "mobile-connections" }
  | { page: "tokens-anywhere" }
  | { page: "device"; connectorId: string }
  | { page: "usage" }
  | { page: "board" }
  | { page: "tasks" }
  | { page: "devices" }

function parseHash(hash: string): ParsedRoute {
  const path = hash.replace(/^#\/?/, "")
  if (!path || path === "/") return { page: "home" }

  const [pathname, search = ""] = path.split("?")
  const query = new URLSearchParams(search)
  const parts = (pathname ?? "").split("/")
  switch (parts[0]) {
    case "joint":
      return { page: "joint", groupId: parts[1] ? decodeURIComponent(parts[1]) : undefined }
    case "team":
      // #/team without an id is the legacy administration route; #/team/:id is
      // the group page that the redesigned 联立/讨论 list links to.
      return parts[1]
        ? { page: "team", groupId: decodeURIComponent(parts[1]) }
        : { page: "admin", section: legacyAdminRoutes.team ?? DEFAULT_ADMIN_SECTION }
    case "new":
      return { page: "new" }
    case "new-session": {
      const from = query.get("from") === "team" ? "team" as const : undefined
      return {
        page: "new",
        ...(parts[1] ? { projectId: decodeURIComponent(parts[1]) } : {}),
        ...(from ? { from } : {}),
      }
    }
    case "session":
      return parts[1] ? { page: "session", sessionId: parts[1] } : { page: "home" }
    case "settings":
      return { page: "settings", tab: parts[1] ?? "account" }
    case "admin":
      return { page: "admin", section: parseAdminSection(parts[1]) }
    case "dashboard":
    case "service":
      // Pre-2.1 administration routes keep opening the matching section.
      return { page: "admin", section: legacyAdminRoutes[parts[0]] ?? DEFAULT_ADMIN_SECTION }
    case "tokens-anywhere":
      return { page: "tokens-anywhere" }
    case "mobile-connections":
      return { page: "mobile-connections" }
    case "usage":
      return { page: "usage" }
    case "board":
      return { page: "board" }
    case "tasks":
      return { page: "tasks" }
    case "devices":
      return { page: "devices" }
    case "device": {
      const connectorId = parts[1]
      if (!connectorId) return { page: "home" }
      return { page: "device", connectorId }
    }
    default:
      return { page: "home" }
  }
}

function buildHash(route: ParsedRoute): string {
  switch (route.page) {
    case "joint": return route.groupId ? `#/joint/${encodeURIComponent(route.groupId)}` : "#/joint"
    case "team":      return route.groupId ? `#/team/${encodeURIComponent(route.groupId)}` : "#/team"
    case "home":      return "#/"
    case "new": {
      const base = route.projectId ? `#/new-session/${encodeURIComponent(route.projectId)}` : "#/new-session"
      return route.from === "team" ? `${base}?from=team` : base
    }
    case "session":   return `#/session/${route.sessionId}`
    case "settings":  return `#/settings/${route.tab}`
    case "admin":     return `#/admin/${route.section}`
    case "tokens-anywhere": return "#/tokens-anywhere"
    case "mobile-connections": return "#/mobile-connections"
    case "usage":     return "#/usage"
    case "board":     return "#/board"
    case "tasks":     return "#/tasks"
    case "devices":   return "#/devices"
    case "device":    return `#/device/${route.connectorId}`
  }
}

function mapConnector(connector: RealConnectorView): ConnectorView {
  return {
    id: connector.id,
    userId: connector.userId,
    name: connector.name,
    deviceOs: connector.deviceOs,
    status: connector.status,
    lastSeenAt: connector.lastSeenAt,
  }
}

function mapSession(session: RealSessionView): SessionView {
  return {
    id: session.id,
    connectorId: session.connectorId,
    projectId: session.projectId ?? null,
    connectorStatus: session.connectorStatus,
    runtime: session.runtime,
    runtimeId: session.runtimeId,
    runtimeType: session.runtimeType,
    runtimeName: session.runtimeName,
    runtimeTypeDisplayName: session.runtimeTypeDisplayName,
    externalSessionId: session.externalSessionId,
    title: session.title || "Untitled session",
    quotaLimit: session.quotaLimit,
    cwd: session.cwd,
    status: session.status,
    reviewState: session.reviewState ?? null,
    takeover: session.takeover,
    pinned: session.pinned,
    pinnedAt: session.pinnedAt,
    archived: session.archived,
    archivedAt: session.archivedAt,
    userArchived: session.userArchived,
    sourceAvailability: session.sourceAvailability,
    sourceAvailabilityReason: session.sourceAvailabilityReason,
    sourceAvailabilityUpdatedAt: session.sourceAvailabilityUpdatedAt,
    sourceObservationOrigin: session.sourceObservationOrigin,
    archiveSource: session.archiveSource,
    unread: session.unread,
    lastReadSeq: session.lastReadSeq,
    latestTurnEndSeq: session.latestTurnEndSeq,
    lastSyncedAt: session.lastSyncedAt,
    sourceObservedAt: session.sourceObservedAt,
    lastActivityAt: session.lastActivityAt,
    lastItemAt: session.lastItemAt,
    lastItemOrderSeq: session.lastItemOrderSeq,
    sortAt: session.sortAt,
    updatedSeq: session.updatedSeq,
    effectiveRunMode: session.effectiveRunMode,
    runtimeSettings: session.runtimeSettings ?? null,
    updatedAt: relativeSessionTime(session),
  }
}

function projectSortMillis(project: ProjectView): number {
  const raw = project.pinnedAt || project.lastActivityAt || project.updatedAt
  const value = Date.parse(raw)
  return Number.isFinite(value) ? value : 0
}

function sortProjectViews(projects: ProjectView[]): ProjectView[] {
  return [...projects].sort((a, b) =>
    Number(b.pinned) - Number(a.pinned) ||
    projectSortMillis(b) - projectSortMillis(a) ||
    a.name.localeCompare(b.name) ||
    a.id.localeCompare(b.id),
  )
}

function resolveSessionAlias(sessionId: string, aliases: Record<string, string>): string {
  let current = sessionId
  const seen = new Set<string>()
  let next = aliases[current]
  while (next && !seen.has(current)) {
    seen.add(current)
    current = next
    next = aliases[current]
  }
  return current
}

function optimisticMessageMatchesSession(
  message: OptimisticSessionMessage,
  sessionId: string,
  aliases: Record<string, string>,
): boolean {
  const canonicalId = resolveSessionAlias(sessionId, aliases)
  const messageSessionId = resolveSessionAlias(message.sessionId, aliases)
  const localSessionId = message.localSessionId ? resolveSessionAlias(message.localSessionId, aliases) : null
  return (
    message.sessionId === sessionId ||
    message.localSessionId === sessionId ||
    messageSessionId === canonicalId ||
    localSessionId === canonicalId
  )
}

function parseDashboardSnapshotMessage(value: unknown): DashboardSnapshotMessage | null {
  if (!value || typeof value !== "object") return null
  const message = value as Partial<DashboardSnapshotMessage>
  if (!(
    message.type === "dashboard.snapshot" &&
    Array.isArray(message.connectors) &&
    Array.isArray(message.projects) &&
    Array.isArray(message.sessions)
  )) return null

  return message as DashboardSnapshotMessage
}

function relativeSessionTime(session: RealSessionView): string {
  const raw =
    session.sortAt ||
    session.lastActivityAt ||
    session.lastItemAt ||
    session.lastSyncedAt ||
    session.sourceObservedAt
  if (!raw) return ""
  const timestamp = Date.parse(raw)
  if (!Number.isFinite(timestamp)) return ""
  const diff = Date.now() - timestamp
  if (diff < 60_000) return "just now"
  if (diff < 3_600_000) return `${Math.floor(diff / 60_000)}m ago`
  if (diff < 86_400_000) return `${Math.floor(diff / 3_600_000)}h ago`
  return `${Math.floor(diff / 86_400_000)}d ago`
}

// ─── Context shape ────────────────────────────────────────────

export type WorkspaceState = ReturnType<typeof useSessionCreation> & {
  // Data from API
  connectors: ConnectorView[]
  sessions: SessionView[]
  projects: ProjectView[]
  /** Live runtime instances from the dashboard snapshot, for device pages. */
  runtimes: DeviceRuntimeView[]
  /** Model profiles, assignments and the Tokens Anywhere link from the snapshot. */
  modelConfig: ModelConfigOverview | null
  /** Read the model configuration now instead of waiting for the next push. */
  refreshModelConfig: () => Promise<void>
  isLoading: boolean
  routeReady: boolean

  // Navigation
  page: AppPage
  jointGroupId: string | null
  teamGroupId: string | null
  activeSessionId: string | null
  activeSession: SessionView | null
  activeSessionFallback: RealSessionView | null
  activeSessionPending: boolean
  activeConnectorId: string | null
  newSessionProjectId: string | null
  newSessionProject: ProjectView | null
  /** The discussion page opens the new-session flow with every AI preselected. */
  newSessionFrom: "team" | null
  settingsTab: string
  adminSection: AdminSection

  // Sidebar filter/search
  filter: FilterValue
  search: string
  sidebarShowsSessions: boolean
  /** Flat list only: one line per session, without the project · device line. */
  sidebarCompactSessions: boolean

  // Panels
  panels: Record<PanelId, PanelMode>
  collapsed: Record<PanelId, boolean>
  popupBlocked: boolean
  firstDevicePromptOpen: boolean
  pairDeviceDialogOpen: boolean
  composerInsertion: ComposerInsertion | null
  optimisticMessages: OptimisticSessionMessage[]

  // Actions
  openSession: (id: string) => void
  goHome: () => void
  replaceHome: () => void
  navigate: (page: AppPage, sub?: string, options?: { from?: "team" }) => void
  navigateToDevice: (connectorId: string) => void
  startProjectSession: (projectId: string) => void
  setFilter: (f: FilterValue) => void
  setSearch: (q: string) => void
  setSidebarShowsSessions: (show: boolean) => void
  setSidebarCompactSessions: (compact: boolean) => void
  setPanelMode: (id: PanelId, mode: PanelMode) => void
  toggleCollapse: (id: PanelId) => void
  dismissPopupBlocked: () => void
  openPairDeviceDialog: () => void
  closePairDeviceDialog: () => void
  closeFirstDevicePrompt: () => void
  togglePinSession: (id: string) => void
  toggleArchiveSession: (id: string, archived?: boolean) => Promise<SessionView | null>
  renameSession: (id: string, title: string) => Promise<boolean>
  createProject: (payload: ProjectCreateRequest) => Promise<ProjectView | null>
  resolveProject: (payload: Pick<ProjectCreateRequest, "connectorId" | "workspacePath">) => Promise<ProjectView>
  updateProject: (projectId: string, patch: ProjectPatchRequest) => Promise<ProjectView | null>
  deleteProject: (projectId: string, expectedSessionCount?: number) => Promise<boolean>
  abandonHistoryCleanup: (id: string, project: boolean) => Promise<void>
  deleteSession: (sessionId: string, forceStop?: boolean) => Promise<void>
  projectDeletionCount: (projectId: string) => Promise<number>
  archiveProjectSessions: (projectId: string) => Promise<boolean>
  markSessionRead: (id: string) => void
  upsertSession: (session: RealSessionView) => void
  reportSessionStreamProgress: (sessionId: string, nextSeq: number | null) => void
  addOptimisticMessage: (message: OptimisticSessionMessage) => void
  bindOptimisticSession: (localSessionId: string, session: RealSessionView, attachments?: AttachmentRef[], modeOnly?: boolean) => void
  clearResolvedOptimisticMessages: (sessionId: string, items: TimelineItem[]) => void
  getOptimisticItems: (sessionId: string) => TimelineItem[]
  getOptimisticSessionState: (sessionId: string) => SessionLocalTimelineState | null
  isOptimisticSession: (sessionId: string) => boolean
  markOptimisticMessageFailed: (clientMessageId: string, message: string) => void
  appendPathToComposer: (path: string) => boolean
  consumeComposerInsertion: (id: number) => void
  refreshData: () => void
}

const WorkspaceContext = React.createContext<WorkspaceState | null>(null)

const FIRST_DEVICE_WIZARD_DISMISSED_KEY = "aa-first-device-wizard-dismissed-v1"
const PANEL_MODE_STORAGE_KEY = "aa-session-runtime-panel-modes-v1"
const SIDEBAR_SHOW_SESSIONS_STORAGE_KEY = "aa-sidebar-show-sessions-v1"
const SIDEBAR_COMPACT_SESSIONS_STORAGE_KEY = "aa-sidebar-compact-sessions-v1"
const SESSION_SEND_OPTIMISTIC_TOP_MS = 1_000
const DEFAULT_PANEL_MODES: Record<PanelId, PanelMode> = {
  files: "docked",
  terminal: "docked",
}
const PANEL_IDS: PanelId[] = ["files", "terminal"]

function readStoredPanelModes(): Record<PanelId, PanelMode> {
  if (typeof window === "undefined") return DEFAULT_PANEL_MODES
  try {
    const raw = window.localStorage.getItem(PANEL_MODE_STORAGE_KEY)
    if (!raw) return DEFAULT_PANEL_MODES
    const parsed = JSON.parse(raw) as Partial<Record<PanelId, PanelMode>>
    const next = { ...DEFAULT_PANEL_MODES }
    for (const id of PANEL_IDS) {
      const mode = parsed[id]
      if (mode === "docked" || mode === "floating" || mode === "closed") next[id] = persistedPanelMode(mode)
    }
    return next
  } catch {
    return DEFAULT_PANEL_MODES
  }
}

function persistedPanelMode(mode: PanelMode): PanelMode {
  return mode === "floating" ? "docked" : mode
}

function writeStoredPanelModes(panels: Record<PanelId, PanelMode>) {
  if (typeof window === "undefined") return
  try {
    window.localStorage.setItem(
      PANEL_MODE_STORAGE_KEY,
      JSON.stringify({
        files: persistedPanelMode(panels.files),
        terminal: persistedPanelMode(panels.terminal),
      }),
    )
  } catch {
    // Persisting the panel preference is best-effort.
  }
}

function readStoredSidebarShowsSessions(): boolean {
  if (typeof window === "undefined") return false
  try {
    return window.localStorage.getItem(SIDEBAR_SHOW_SESSIONS_STORAGE_KEY) === "1"
  } catch {
    return false
  }
}

function writeStoredSidebarShowsSessions(show: boolean) {
  if (typeof window === "undefined") return
  try {
    window.localStorage.setItem(SIDEBAR_SHOW_SESSIONS_STORAGE_KEY, show ? "1" : "0")
  } catch {
    // Persisting the sidebar preference is best-effort.
  }
}

function readStoredSidebarCompactSessions(): boolean {
  if (typeof window === "undefined") return false
  try {
    return window.localStorage.getItem(SIDEBAR_COMPACT_SESSIONS_STORAGE_KEY) === "1"
  } catch {
    return false
  }
}

function writeStoredSidebarCompactSessions(compact: boolean) {
  if (typeof window === "undefined") return
  try {
    window.localStorage.setItem(SIDEBAR_COMPACT_SESSIONS_STORAGE_KEY, compact ? "1" : "0")
  } catch {
    // Persisting the sidebar preference is best-effort.
  }
}

export function useWorkspace() {
  const ctx = React.useContext(WorkspaceContext)
  if (!ctx) throw new Error("useWorkspace must be used within WorkspaceProvider")
  return ctx
}

/** The workspace when rendered inside its provider; `null` elsewhere, such as in isolated previews. */
export function useOptionalWorkspace(): WorkspaceState | null {
  return React.useContext(WorkspaceContext)
}

// ─── Provider ─────────────────────────────────────────────────

export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const { session: authSession } = useAuth()
  const currentAccessTokenRef = React.useRef(authSession?.accessToken ?? null)
  currentAccessTokenRef.current = authSession?.accessToken ?? null
  const [connectors, setConnectors] = React.useState<ConnectorView[]>([])
  const cleanupDevices = React.useRef(connectors)
  React.useEffect(() => { cleanupDevices.current = connectors }, [connectors])
  const [sessions, setSessions] = React.useState<SessionView[]>([])
  const [projects, setProjects] = React.useState<ProjectView[]>([])
  const [runtimes, setRuntimes] = React.useState<DeviceRuntimeView[]>([])
  const [modelConfig, setModelConfig] = React.useState<ModelConfigOverview | null>(null)
  const [isLoading, setIsLoading] = React.useState(true)
  const sessionStreamSeqRef = React.useRef(new Map<string, number>())
  const pendingSessionIndicatorRef = React.useRef(new Map<string, SessionView>())
  // Local sends temporarily affect presentation order only; remote status stays authoritative.
  const optimisticTopUntilRef = React.useRef(new Map<string, number>())
  const optimisticTopTimersRef = React.useRef(new Map<string, number>())
  const sortSessions = React.useCallback(
    (values: readonly SessionView[]) => sortSessionViews(values, {
      now: Date.now(),
      optimisticTopUntil: optimisticTopUntilRef.current,
    }),
    [],
  )

  const clearOptimisticTopTimer = React.useCallback((sessionId: string) => {
    const timer = optimisticTopTimersRef.current.get(sessionId)
    if (timer !== undefined) window.clearTimeout(timer)
    optimisticTopTimersRef.current.delete(sessionId)
  }, [])

  const setOptimisticTopUntil = React.useCallback(
    (sessionId: string, until: number) => {
      clearOptimisticTopTimer(sessionId)
      if (until <= Date.now()) {
        optimisticTopUntilRef.current.delete(sessionId)
        return
      }
      optimisticTopUntilRef.current.set(sessionId, until)
      const timer = window.setTimeout(() => {
        if (optimisticTopUntilRef.current.get(sessionId) !== until) return
        optimisticTopUntilRef.current.delete(sessionId)
        optimisticTopTimersRef.current.delete(sessionId)
        setSessions((current) => sortSessions(current))
      }, until - Date.now())
      optimisticTopTimersRef.current.set(sessionId, timer)
    },
    [clearOptimisticTopTimer, sortSessions],
  )

  const clearOptimisticTop = React.useCallback((sessionId: string) => {
    clearOptimisticTopTimer(sessionId)
    optimisticTopUntilRef.current.delete(sessionId)
  }, [clearOptimisticTopTimer])

  const transferOptimisticTop = React.useCallback(
    (fromSessionId: string, toSessionId: string, minimumUntil = 0) => {
      const until = optimisticTopUntilRef.current.get(fromSessionId)
      clearOptimisticTop(fromSessionId)
      setOptimisticTopUntil(
        toSessionId,
        Math.max(
          until ?? 0,
          minimumUntil,
          optimisticTopUntilRef.current.get(toSessionId) ?? 0,
        ),
      )
    },
    [clearOptimisticTop, setOptimisticTopUntil],
  )

  React.useEffect(() => () => {
    for (const timer of optimisticTopTimersRef.current.values()) {
      window.clearTimeout(timer)
    }
    optimisticTopTimersRef.current.clear()
    optimisticTopUntilRef.current.clear()
  }, [authSession?.accessToken])

  const reconcileSessionIndicator = React.useCallback((
    current: SessionView | undefined,
    incoming: SessionView,
  ): SessionView => {
    const appliedSeq = sessionStreamSeqRef.current.get(incoming.id)
    const shouldWaitForTimeline = Boolean(
      current &&
      sessionStatusIsBusy(current.status) &&
      incoming.status === "idle" &&
      appliedSeq !== undefined &&
      appliedSeq < incoming.updatedSeq,
    )
    if (shouldWaitForTimeline && current) {
      pendingSessionIndicatorRef.current.set(incoming.id, incoming)
      return {
        ...incoming,
        status: current.status,
        unread: current.unread,
      }
    }
    pendingSessionIndicatorRef.current.delete(incoming.id)
    return incoming
  }, [])

  // Derive page state from hash — start at "home" for safe SSR, correct on mount.
  const [route, setRoute] = React.useState<ParsedRoute>({ page: "home" })
  const [routeReady, setRouteReady] = React.useState(false)
  // Personal settings retain shared inventory and live skill invalidations.
  // Administration loads its own data.
  const workspaceDataEnabled = routeReady
    && route.page !== "admin"
    && (route.page !== "settings" || !route.tab.startsWith("admin-"))
  const workspaceDataEnabledRef = React.useRef(workspaceDataEnabled)
  workspaceDataEnabledRef.current = workspaceDataEnabled

  const [filter, setFilter] = React.useState<FilterValue>(defaultFilter)
  const [search, setSearch] = React.useState("")
  const [sidebarShowsSessions, setSidebarShowsSessionsState] = React.useState(
    readStoredSidebarShowsSessions,
  )
  const [sidebarCompactSessions, setSidebarCompactSessionsState] = React.useState(
    readStoredSidebarCompactSessions,
  )
  const [panels, setPanels] = React.useState<Record<PanelId, PanelMode>>(readStoredPanelModes)
  const [collapsed, setCollapsed] = React.useState<Record<PanelId, boolean>>({
    files: false,
    terminal: false,
  })
  const [popupBlocked, setPopupBlocked] = React.useState(false)
  const [firstDevicePromptOpen, setFirstDevicePromptOpen] = React.useState(false)
  const [pairDeviceDialogOpen, setPairDeviceDialogOpen] = React.useState(false)
  const [composerInsertion, setComposerInsertion] = React.useState<ComposerInsertion | null>(null)
  const [optimisticMessages, setOptimisticMessages] = React.useState<OptimisticSessionMessage[]>([])
  const [sessionAliases, setSessionAliases] = React.useState<Record<string, string>>({})
  const optimisticMessagesRef = React.useRef<OptimisticSessionMessage[]>(optimisticMessages)
  const sessionAliasesRef = React.useRef<Record<string, string>>(sessionAliases)
  const firstDeviceWizardCheckedRef = React.useRef(false)
  const composerInsertionSeqRef = React.useRef(0)
  const routeRef = React.useRef<ParsedRoute>({ page: "home" })

  optimisticMessagesRef.current = optimisticMessages
  sessionAliasesRef.current = sessionAliases

  // ── Shared workspace inventory ────────────────────────────
  const initialLoadDoneRef = React.useRef(false)
  const lastDashboardSnapshotKeyRef = React.useRef<string | null>(null)
  const dashboardDataGenerationRef = React.useRef(0)
  const projectDataGenerationRef = React.useRef(0)
  const checkedMissingProjectsRef = React.useRef(new Set<string>())
  const projectRefreshInFlightRef = React.useRef<{ token: string; generation: number; promise: Promise<void> } | null>(null)

  const refreshProjects = React.useCallback((): Promise<void> => {
    const token = authSession?.accessToken
    if (!token || !workspaceDataEnabledRef.current) return Promise.resolve()
    const pending = projectRefreshInFlightRef.current
    const generation = projectDataGenerationRef.current
    if (pending?.token === token && pending.generation === generation) return pending.promise
    const promise = dashboardApi.listProjects(token).then((response) => {
      if (currentAccessTokenRef.current !== token || projectDataGenerationRef.current !== generation) return
      dashboardDataGenerationRef.current += 1
      const next = sortProjectViews(response.projects)
      setProjects((current) => sameStableValue(current, next) ? current : next)
    })
    const request = { token, generation, promise }
    projectRefreshInFlightRef.current = request
    const clear = () => { if (projectRefreshInFlightRef.current === request) projectRefreshInFlightRef.current = null }
    void promise.then(clear, clear)
    return promise
  }, [authSession?.accessToken])

  React.useEffect(() => {
    if (!workspaceDataEnabled || !authSession?.accessToken || isLoading) return
    const projectIds = new Set(projects.map((project) => project.id))
    const missing = new Set(sessions
      .filter((session) => !session.id.startsWith("local:") && (!session.projectId || !projectIds.has(session.projectId)))
      .map((session) => session.projectId ? `project:${session.projectId}` : `session:${session.id}`))
    checkedMissingProjectsRef.current.forEach((key) => {
      if (!missing.has(key)) checkedMissingProjectsRef.current.delete(key)
    })
    const unchecked = [...missing].filter((key) => !checkedMissingProjectsRef.current.has(key))
    if (unchecked.length === 0) return
    unchecked.forEach((key) => checkedMissingProjectsRef.current.add(key))
    void refreshProjects().catch(() => {
      // Retry on a later data update, without repeatedly fetching an orphan's project list.
      unchecked.forEach((key) => checkedMissingProjectsRef.current.delete(key))
    })
  }, [authSession?.accessToken, isLoading, projects, refreshProjects, sessions, workspaceDataEnabled])

  const applyDashboardSnapshot = React.useCallback((message: DashboardSnapshotMessage) => {
    const snapshotKey = stableJson({
      connectors: message.connectors,
      projects: message.projects,
      sessions: message.sessions,
      runtimes: message.runtimes,
      modelConfig: message.modelConfig,
    })
    if (lastDashboardSnapshotKeyRef.current === snapshotKey) return
    lastDashboardSnapshotKeyRef.current = snapshotKey
    dashboardDataGenerationRef.current += 1
    projectDataGenerationRef.current += 1

    const nextConnectors = message.connectors.map(mapConnector)
    const nextProjects = sortProjectViews(message.projects)
    setConnectors((current) => sameStableValue(current, nextConnectors) ? current : nextConnectors)
    setProjects((current) => sameStableValue(current, nextProjects) ? current : nextProjects)
    // Only the pushed snapshot carries runtimes and model configuration; the
    // HTTP refresh does not, and must not wipe what the push delivered.
    const nextRuntimes = message.runtimes
    if (nextRuntimes) setRuntimes((current) => sameStableValue(current, nextRuntimes) ? current : nextRuntimes)
    const nextModelConfig = message.modelConfig
    if (nextModelConfig) setModelConfig((current) => sameStableValue(current, nextModelConfig) ? current : nextModelConfig)
    setSessions((current) => {
      const currentById = new Map(current.map((session) => [session.id, session]))
      const next = sortSessions(message.sessions.map((session) => {
        const mapped = mapSession(session)
        const previous = currentById.get(mapped.id)
        if (previous && previous.updatedSeq > mapped.updatedSeq) return previous
        return reconcileSessionIndicator(currentById.get(mapped.id), mapped)
      }))
      const present = new Set(next.map((session) => session.id))
      const pending = new Set(optimisticMessagesRef.current.flatMap((message) => [message.sessionId, message.localSessionId]))
      const merged = sortSessions([...next, ...current.filter((session) => !present.has(session.id) && pending.has(session.id))])
      return sameStableValue(current, merged) ? current : merged
    })
    setIsLoading(false)
    initialLoadDoneRef.current = true
  }, [reconcileSessionIndicator, sortSessions])

  const refreshModelConfig = React.useCallback(async () => {
    const token = currentAccessTokenRef.current
    if (!token) return
    const [overview, tokens] = await Promise.all([
      modelConfigApi.overview(token),
      modelConfigApi.tokensStatus(token),
    ])
    if (currentAccessTokenRef.current !== token) return
    const next = { ...overview, tokens }
    setModelConfig((current) => sameStableValue(current, next) ? current : next)
  }, [])

  const fetchDataInFlightRef = React.useRef<{ token: string | null; promise: Promise<boolean> } | null>(null)
  const fetchData = React.useCallback((): Promise<boolean> => {
    const token = authSession?.accessToken ?? null
    if (!workspaceDataEnabledRef.current) return Promise.resolve(false)
    const pending = fetchDataInFlightRef.current
    if (pending?.token === token) return pending.promise

    const requestGeneration = ++dashboardDataGenerationRef.current
    if (!initialLoadDoneRef.current) setIsLoading(true)
    const promise = (async () => {
      try {
        if (token) {
          const [connRes, projectRes, sessionRes] = await Promise.all([
            dashboardApi.listConnectors(token),
            dashboardApi.listProjects(token),
            dashboardApi.listSessionInventory(token),
          ])
          if (
            dashboardDataGenerationRef.current !== requestGeneration ||
            currentAccessTokenRef.current !== token
          ) return false
          applyDashboardSnapshot({
            type: "dashboard.snapshot",
            connectors: connRes.connectors,
            projects: projectRes.projects,
            sessions: sessionRes.sessions,
            sessionPages: { active: { hasMore: false, nextCursor: null }, archived: { hasMore: false, nextCursor: null } },
            serverTime: sessionRes.serverTime,
          })
        } else {
          const [connRes, sessRes] = await Promise.all([listMockConnectors("mock-token"), listMockSessions("mock-token")])
          if (dashboardDataGenerationRef.current !== requestGeneration || currentAccessTokenRef.current !== token) return false
          setConnectors(connRes.connectors)
          setProjects([])
          setSessions(sortSessions(sessRes.sessions))
          initialLoadDoneRef.current = true
          setIsLoading(false)
        }
        return true
      } catch {
        return false
      } finally {
        if (currentAccessTokenRef.current === token) setIsLoading(false)
      }
    })()
    const request = { token, promise }
    fetchDataInFlightRef.current = request
    void promise.finally(() => { if (fetchDataInFlightRef.current === request) fetchDataInFlightRef.current = null })
    return promise
  }, [applyDashboardSnapshot, authSession?.accessToken, sortSessions])

  const setSidebarShowsSessions = React.useCallback((show: boolean) => {
    setSidebarShowsSessionsState(show)
    writeStoredSidebarShowsSessions(show)
  }, [])

  const setSidebarCompactSessions = React.useCallback((compact: boolean) => {
    setSidebarCompactSessionsState(compact)
    writeStoredSidebarCompactSessions(compact)
  }, [])

  React.useEffect(() => {
    initialLoadDoneRef.current = false
    lastDashboardSnapshotKeyRef.current = null
    dashboardDataGenerationRef.current += 1
    projectDataGenerationRef.current += 1
    checkedMissingProjectsRef.current = new Set()
    sessionStreamSeqRef.current = new Map()
    pendingSessionIndicatorRef.current = new Map()
    setProjects([])
    setSessions([])
    setIsLoading(true)
  }, [authSession?.accessToken])

  React.useEffect(() => {
    if (!workspaceDataEnabled || authSession?.accessToken) return
    void fetchData().catch(() => undefined)
  }, [authSession?.accessToken, fetchData, workspaceDataEnabled])

  // ── Dashboard WebSocket ────────────────────────────────────
  const tokenRef = React.useRef(authSession?.accessToken ?? null)
  tokenRef.current = authSession?.accessToken ?? null
  const sessionsRef = React.useRef(sessions)
  sessionsRef.current = sessions
  const readRequestsRef = React.useRef(new Set<string>())

  React.useEffect(() => {
    if (!workspaceDataEnabled || !authSession?.accessToken) return
    let cancelled = false
    let socket: WebSocket | null = null
    let reconnectTimer: number | null = null
    let fallbackTimer: number | null = null
    let snapshotFrame: number | null = null
    let pendingSnapshot: DashboardSnapshotMessage | null = null

    const scheduleDashboardSnapshot = (message: DashboardSnapshotMessage) => {
      pendingSnapshot = message
      if (snapshotFrame !== null) return
      snapshotFrame = window.requestAnimationFrame(() => {
        snapshotFrame = null
        const snapshot = pendingSnapshot
        pendingSnapshot = null
        if (!cancelled && snapshot) applyDashboardSnapshot(snapshot)
      })
    }

    const scheduleInitialFallback = () => {
      if (cancelled || initialLoadDoneRef.current || fallbackTimer !== null) return
      fallbackTimer = window.setTimeout(() => {
        fallbackTimer = null
        if (!cancelled && !initialLoadDoneRef.current) {
          void fetchData().then((loaded) => {
            if (!loaded && !cancelled && !initialLoadDoneRef.current) {
              scheduleInitialFallback()
            }
          })
        }
      }, 2500)
    }

    const connect = async () => {
      try {
        const ticket = await dashboardApi.createDashboardWsTicket(
          authSession.accessToken,
          "web-dashboard",
        )
        if (cancelled) return
        socket = new WebSocket(dashboardApi.dashboardWebSocketUrl(ticket.ticket))
        socket.onopen = () => dispatchSkillChange({})
        socket.onmessage = (event) => {
          if (cancelled || typeof event.data !== "string") return
          try {
            const message = JSON.parse(event.data) as unknown
            if (message && typeof message === "object" && "type" in message && (message.type === "dashboard.changed" || message.type === "skills.changed")) dispatchSkillChange(message as { connectorId?: string; runtimeId?: string; name?: string; action?: string })
            const snapshot = parseDashboardSnapshotMessage(message)
            if (!snapshot) return
            if (fallbackTimer !== null) {
              window.clearTimeout(fallbackTimer)
              fallbackTimer = null
            }
            scheduleDashboardSnapshot(snapshot)
          } catch { /* ignore malformed */ }
        }
        socket.onclose = () => {
          if (cancelled) return
          socket = null
          scheduleInitialFallback()
          reconnectTimer = window.setTimeout(() => {
            reconnectTimer = null
            void connect()
          }, 2000)
        }
        socket.onerror = () => {
          socket?.close()
        }
      } catch {
        if (cancelled) return
        scheduleInitialFallback()
        reconnectTimer = window.setTimeout(() => {
          reconnectTimer = null
          void connect()
        }, 2000)
      }
    }

    scheduleInitialFallback()
    void connect()

    return () => {
      cancelled = true
      socket?.close()
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer)
      if (fallbackTimer !== null) window.clearTimeout(fallbackTimer)
      if (snapshotFrame !== null) window.cancelAnimationFrame(snapshotFrame)
      pendingSnapshot = null
    }
  }, [applyDashboardSnapshot, authSession?.accessToken, fetchData, workspaceDataEnabled])

  // ── Hash routing ──────────────────────────────────────────
  React.useEffect(() => {
    // Correct from hash immediately on mount, then keep in sync.
    const initialRoute = parseHash(window.location.hash)
    routeRef.current = initialRoute
    setRoute(initialRoute)
    setRouteReady(true)
    const handler = () => {
      const nextRoute = parseHash(window.location.hash)
      routeRef.current = nextRoute
      React.startTransition(() => setRoute(nextRoute))
    }
    window.addEventListener("hashchange", handler)
    return () => window.removeEventListener("hashchange", handler)
  }, [])

  const pushRoute = React.useCallback((r: ParsedRoute) => {
    routeRef.current = r
    window.location.hash = buildHash(r)
    React.startTransition(() => setRoute(r))
  }, [])

  const replaceRoute = React.useCallback((r: ParsedRoute) => {
    routeRef.current = r
    window.history.replaceState(null, "", buildHash(r))
    React.startTransition(() => setRoute(r))
  }, [])

  // ── Navigation helpers ────────────────────────────────────

  const markSessionRead = React.useCallback((id: string) => {
    const targetSession = sessionsRef.current.find((session) => session.id === id)
    if (!targetSession || !targetSession.unread || readRequestsRef.current.has(id)) return

    setSessions((prev) =>
      prev.map((session) =>
        session.id === id
          ? { ...session, unread: false, lastReadSeq: Math.max(session.lastReadSeq, session.updatedSeq) }
          : session,
      ),
    )

    if (!authSession?.accessToken) return
    readRequestsRef.current.add(id)
    dashboardApi
      .markSessionRead(authSession.accessToken, id)
      .then((response) => {
        const mapped = mapSession(response.session)
        setSessions((prev) => {
          const index = prev.findIndex((item) => item.id === mapped.id)
          if (index === -1) return sortSessions([mapped, ...prev])
          const next = [...prev]
          next[index] = mapped
          return sortSessions(next)
        })
      })
      .catch(() => {
        void fetchData().catch(() => undefined)
      })
      .finally(() => {
        readRequestsRef.current.delete(id)
      })
  }, [authSession?.accessToken, fetchData, sortSessions])

  const openSession = React.useCallback(
    (id: string) => {
      markSessionRead(id)
      pushRoute({ page: "session", sessionId: id })
    },
    [markSessionRead, pushRoute],
  )

  const goHome = React.useCallback(() => pushRoute({ page: "home" }), [pushRoute])
  const replaceHome = React.useCallback(() => replaceRoute({ page: "home" }), [replaceRoute])

  const navigate = React.useCallback(
    (page: AppPage, sub?: string, options?: { from?: "team" }) => {
      if (page === "joint") pushRoute({ page: "joint", groupId: sub })
      else if (page === "team") pushRoute({ page: "team", groupId: sub })
      else if (page === "home") pushRoute({ page: "home" })
      else if (page === "new") pushRoute({ page: "new", projectId: sub, ...(options?.from ? { from: options.from } : {}) })
      else if (page === "session") pushRoute({ page: "session", sessionId: sub ?? "" })
      else if (page === "settings") pushRoute({ page: "settings", tab: sub ?? "account" })
      else if (page === "admin") pushRoute({ page: "admin", section: parseAdminSection(sub) })
      else if (page === "tokens-anywhere") pushRoute({ page: "tokens-anywhere" })
      else if (page === "mobile-connections") pushRoute({ page: "mobile-connections" })
      else if (page === "usage") pushRoute({ page: "usage" })
      else if (page === "board") pushRoute({ page: "board" })
      else if (page === "tasks") pushRoute({ page: "tasks" })
      else if (page === "devices") pushRoute({ page: "devices" })
    },
    [pushRoute],
  )

  const navigateToDevice = React.useCallback(
    (connectorId: string) => pushRoute({ page: "device", connectorId }),
    [pushRoute],
  )

  const startProjectSession = React.useCallback(
    (projectId: string) => pushRoute({ page: "new", projectId }),
    [pushRoute],
  )

  // ── Panel helpers ─────────────────────────────────────────

  const setPanelMode = React.useCallback((id: PanelId, mode: PanelMode) => {
    setPanels((prev) => {
      const next = { ...prev, [id]: mode }
      writeStoredPanelModes(next)
      return next
    })
    if (mode !== "closed") setCollapsed((prev) => ({ ...prev, [id]: false }))
  }, [])

  const toggleCollapse = React.useCallback((id: PanelId) => {
    setCollapsed((prev) => ({ ...prev, [id]: !prev[id] }))
  }, [])

  const dismissPopupBlocked = React.useCallback(() => setPopupBlocked(false), [])

  const openPairDeviceDialog = React.useCallback(() => {
    setFirstDevicePromptOpen(false)
    setPairDeviceDialogOpen(true)
  }, [])

  const closePairDeviceDialog = React.useCallback(() => {
    setPairDeviceDialogOpen(false)
  }, [])

  const closeFirstDevicePrompt = React.useCallback(() => {
    setFirstDevicePromptOpen(false)
    if (typeof window !== "undefined") {
      window.sessionStorage.setItem(FIRST_DEVICE_WIZARD_DISMISSED_KEY, "1")
    }
  }, [])

  React.useEffect(() => {
    if (!routeReady || isLoading || route.page !== "home" || firstDeviceWizardCheckedRef.current) return
    if (connectors.length > 0) {
      firstDeviceWizardCheckedRef.current = true
      return
    }
    firstDeviceWizardCheckedRef.current = true
    if (typeof window !== "undefined" && window.sessionStorage.getItem(FIRST_DEVICE_WIZARD_DISMISSED_KEY) === "1") {
      return
    }
    setFirstDevicePromptOpen(true)
  }, [connectors.length, isLoading, route.page, routeReady])

  // ── Project mutation helpers ────────────────────────────

  const upsertProject = React.useCallback((project: ProjectView) => {
    dashboardDataGenerationRef.current += 1
    projectDataGenerationRef.current += 1
    setProjects((current) => {
      const index = current.findIndex((item) => item.id === project.id)
      if (index === -1) return sortProjectViews([project, ...current])
      const next = [...current]
      next[index] = project
      return sortProjectViews(next)
    })
  }, [])

  const createProject = React.useCallback(async (
    payload: ProjectCreateRequest,
  ): Promise<ProjectView | null> => {
    const token = authSession?.accessToken
    if (!token) return null
    const response = await dashboardApi.createProject(token, payload)
    if (currentAccessTokenRef.current !== token) return null
    upsertProject(response.project)
    void refreshProjects().catch(() => undefined)
    return response.project
  }, [authSession?.accessToken, refreshProjects, upsertProject])

  const updateProject = React.useCallback(async (
    projectId: string,
    patch: ProjectPatchRequest,
  ): Promise<ProjectView | null> => {
    const token = authSession?.accessToken
    if (!token) return null
    try {
      const response = await dashboardApi.updateProject(token, projectId, patch)
      if (currentAccessTokenRef.current !== token) return null
      upsertProject(response.project)
      void refreshProjects().catch(() => undefined)
      return response.project
    } catch (error) {
      if (isApiError(error) && error.code === "project_name_conflict") throw error
      return null
    }
  }, [authSession?.accessToken, refreshProjects, upsertProject])

  const resolveProject = React.useCallback(async (payload: Pick<ProjectCreateRequest, "connectorId" | "workspacePath">): Promise<ProjectView> => {
    const token = authSession?.accessToken
    if (!token) throw new Error("Authentication required")
    let path = payload.workspacePath.trim()
    if (path.startsWith("~")) {
      const response = await dashboardApi.connectorFsList(token, payload.connectorId, { root: path, path: "." })
      if (!response.result.path || response.result.targetType === "file") throw new Error("Could not resolve workspace directory")
      path = response.result.path
    }
    const project = await resolveWorkspaceProject({
      projects,
      connectorId: payload.connectorId,
      path,
      deviceOs: connectors.find((connector) => connector.id === payload.connectorId)?.deviceOs,
      list: async () => (await dashboardApi.listProjects(token)).projects,
      create: async (body) => (await dashboardApi.createProject(token, body)).project,
    })
    upsertProject(project)
    return project
  }, [authSession?.accessToken, connectors, projects, upsertProject])

  const removeDeletedSessions = React.useCallback((ids: Set<string>) => {
    const currentRoute = routeRef.current
    if (currentRoute.page === "session" && ids.has(resolveSessionAlias(currentRoute.sessionId, sessionAliasesRef.current))) {
      goHome()
    }
    ids.forEach((id) => {
      clearOptimisticTop(id)
      pendingSessionIndicatorRef.current.delete(id)
      sessionStreamSeqRef.current.delete(id)
    })
    setSessions((current) => current.filter((session) => !ids.has(session.id)))
    setOptimisticMessages((current) => {
      const next = current.filter((message) => !ids.has(message.sessionId))
      optimisticMessagesRef.current = next
      return next
    })
  }, [clearOptimisticTop, goHome])

  const projectDeletionCount = React.useCallback(async (projectId: string): Promise<number> => {
    const token = authSession?.accessToken
    if (!token) throw new Error("Authentication required")
    return (await dashboardApi.projectDeletionPreview(token, projectId)).sessionCount
  }, [authSession?.accessToken])

  const abandonHistoryCleanup = React.useCallback(async (id: string, project: boolean): Promise<void> => {
    const token = authSession?.accessToken
    if (!token) throw new Error("Authentication required")
    await dashboardApi.abandonHistoryCleanup(token, id, project)
    if (currentAccessTokenRef.current !== token) return
    dashboardDataGenerationRef.current += 1
    projectDataGenerationRef.current += 1
    const ids = project ? sessionsRef.current.filter((session) => session.projectId === id).map((session) => session.id) : [id]
    removeDeletedSessions(new Set(ids))
    if (project) setProjects((current) => current.filter((item) => item.id !== id))
    void refreshProjects().catch(() => undefined)
  }, [authSession?.accessToken, refreshProjects, removeDeletedSessions])

  const deleting = React.useRef(new Map<string, Promise<void>>())
  const deleteSession = React.useCallback(async (sessionId: string, forceStop = false): Promise<void> => {
    const token = authSession?.accessToken
    if (!token) throw new Error("Authentication required")
    const key = JSON.stringify([token, sessionId])
    const existing = deleting.current.get(key)
    if (existing) return existing
    const operation = forceStop ? dashboardApi.deleteSession(token, sessionId, true) : dashboardApi.deleteSession(token, sessionId)
    deleting.current.set(key, operation)
    try { await operation } finally { deleting.current.delete(key) }
    if (currentAccessTokenRef.current !== token) return
    dashboardDataGenerationRef.current += 1
    projectDataGenerationRef.current += 1
    removeDeletedSessions(new Set([sessionId]))
    void refreshProjects().catch(() => undefined)
  }, [authSession?.accessToken, refreshProjects, removeDeletedSessions])

  const deleteProject = React.useCallback(async (projectId: string, expectedSessionCount?: number): Promise<boolean> => {
    const token = authSession?.accessToken
    if (!token) throw new Error("Authentication required")
    await dashboardApi.deleteProject(token, projectId, expectedSessionCount)
    if (currentAccessTokenRef.current !== token) return false
    dashboardDataGenerationRef.current += 1
    projectDataGenerationRef.current += 1
    const ids = new Set(sessionsRef.current.filter((session) => session.projectId === projectId).map((session) => session.id))
    removeDeletedSessions(ids)
    setProjects((current) => current.filter((project) => project.id !== projectId))
    const currentRoute = routeRef.current
    if (currentRoute.page === "home" && currentRoute.projectId === projectId) goHome()
    void refreshProjects().catch(() => undefined)
    return true
  }, [authSession?.accessToken, refreshProjects, removeDeletedSessions, goHome])

  React.useEffect(() => {
    const token = authSession?.accessToken
    const userId = authSession?.userId
    if (!token || !userId) return
    const storageKey = `aa.cleanup-notices.v1:${userId}`
    let active = true
    const notices = new Set<string>()
    const retrying = new Set<string>()
    const reasons: Record<string, string> = {
      native_session_in_use: "原生会话仍在运行", dispatch_unknown: "设备未确认请求结果",
      offline: "设备离线", timeout: "请求超时", unconfirmed: "设备未确认",
      cleanup_permission_denied: "目录权限不足", cleanup_receipt_mismatch: "清理凭据不匹配",
      native_history_deletion_unsupported: "原生代理不支持历史清理",
      cleanup_shared_project_path: "目录重叠，已保护", cleanup_files_remaining: "设备仍有残留文件",
      cleanup_directory_replaced: "目录已替换", cleanup_symlink_refused: "目录包含符号链接",
    }
    let generation = 0
    const read = async () => {
      if (document.hidden) return
      const seq = ++generation
      try {
        const { tasks } = await dashboardApi.cleanupTasks(token)
        if (!active || seq !== generation || !Array.isArray(tasks)) return
        // Remember delivery, including reloads before the close animation or timer ends.
        // Only an authoritative task list can retire a notice and allow a future one.
        let stored: string | null = null
        const delivered = new Set<string>()
        try {
          stored = window.localStorage.getItem(storageKey)
          const ids: unknown = stored && JSON.parse(stored)
          if (Array.isArray(ids)) for (const id of ids) if (typeof id === "string") delivered.add(id)
        } catch { /* Storage may be disabled. Keep deduplicating in this tab. */ }
        const seen = new Set<string>()
        for (const task of tasks) {
          const key = JSON.stringify(["cleanup", userId, task.connectorId, task.project, task.id])
          seen.add(key)
          if (notices.has(key)) continue
          notices.add(key)
          if (task.notify === false || delivered.has(key)) continue
          const retry = async () => {
            if (!active || retrying.has(key)) return
            const device = cleanupDevices.current.find(item => item.id === task.connectorId)
            if (device?.status === "offline") {
              toast.error(`${device.name} 已离线，请先启动该设备的 Connector`)
              return
            }
            retrying.add(key)
            try {
              if (task.project) await deleteProject(task.id)
              else await deleteSession(task.id)
            } catch { if (active) toast.error("清理仍未完成，请核对设备状态") }
            finally { retrying.delete(key); if (active) void read() }
          }
          const confirmAgain = task.phase === "prepare" && task.project
          const owner = cleanupDevices.current.find(device => device.id === task.connectorId)
          toast.warning(`${owner?.name || task.connectorId} · ${task.id} · ${reasons[task.reason ?? ""] ?? "清理待确认"}`, {
            id: key, duration: 15000, closeButton: true,
            className: "data-[removed=true]:hidden!",
            description: confirmAgain ? "请在原项目重新确认删除范围" : "设备清理尚未完成",
            action: confirmAgain ? undefined : { label: "重试此设备", onClick: () => void retry() },
          })
        }
        for (const id of notices) if (!seen.has(id)) { toast.dismiss(id); notices.delete(id) }
        try {
          const next = JSON.stringify([...notices])
          if (!notices.size && stored !== null) window.localStorage.removeItem(storageKey)
          else if (notices.size && next !== stored) window.localStorage.setItem(storageKey, next)
        } catch { /* Quota or private browser restrictions. */ }
      } catch { /* Keep the existing notices until the server confirms their removal. */ }
    }
    void read()
    const timer = window.setInterval(() => { if (!document.hidden) void read() }, 30000)
    window.addEventListener("online", read)
    document.addEventListener("visibilitychange", read)
    return () => {
      active = false
      window.clearInterval(timer)
      window.removeEventListener("online", read)
      document.removeEventListener("visibilitychange", read)
      for (const id of notices) toast.dismiss(id)
    }
  }, [authSession?.accessToken, authSession?.userId, deleteSession, deleteProject])

  const archiveProjectSessions = React.useCallback(async (projectId: string): Promise<boolean> => {
    const token = authSession?.accessToken
    if (!token) return false
    try {
      const response = await dashboardApi.archiveProjectSessions(token, projectId, {
        archived: true,
        scope: "all",
      })
      if (currentAccessTokenRef.current !== token) return false
      dashboardDataGenerationRef.current += 1
      projectDataGenerationRef.current += 1
      const archivedSessions = response.sessions.map(mapSession)
      setSessions((current) => {
        const merged = new Map(current.map((session) => [session.id, session]))
        archivedSessions.forEach((session) => merged.set(session.id, session))
        return sortSessions(Array.from(merged.values()))
      })
      setProjects((current) => sortProjectViews(current.map((project) =>
        project.id === projectId ? {
          ...project,
          manuallyCreated: false,
          activeSessionCount: 0,
          sidebarSessionCounts: { active: 0, archived: archivedSessions.length },
        } : project,
      )))
      void refreshProjects().catch(() => undefined)
      return true
    } catch {
      return false
    }
  }, [authSession?.accessToken, refreshProjects, sortSessions])

  const upsertSession = React.useCallback((session: RealSessionView) => {
    dashboardDataGenerationRef.current += 1
    const mapped = mapSession(session)
    setSessions((prev) => {
      const index = prev.findIndex((item) => item.id === mapped.id)
      if (index === -1) return sortSessions([mapped, ...prev])
      const next = [...prev]
      next[index] = reconcileSessionIndicator(prev[index], mapped)
      return sortSessions(next)
    })
  }, [reconcileSessionIndicator, sortSessions])

  const reportSessionStreamProgress = React.useCallback((
    sessionId: string,
    nextSeq: number | null,
  ) => {
    if (nextSeq === null) {
      sessionStreamSeqRef.current.delete(sessionId)
      const pending = pendingSessionIndicatorRef.current.get(sessionId)
      if (!pending) return
      pendingSessionIndicatorRef.current.delete(sessionId)
      setSessions((current) => sortSessions(
        current.map((session) => session.id === sessionId ? pending : session),
      ))
      return
    }

    const currentSeq = sessionStreamSeqRef.current.get(sessionId) ?? 0
    const appliedSeq = Math.max(currentSeq, nextSeq)
    sessionStreamSeqRef.current.set(sessionId, appliedSeq)
    const pending = pendingSessionIndicatorRef.current.get(sessionId)
    if (!pending || appliedSeq < pending.updatedSeq) return
    pendingSessionIndicatorRef.current.delete(sessionId)
    setSessions((current) => sortSessions(
      current.map((session) => session.id === sessionId ? pending : session),
    ))
  }, [sortSessions])

  // ── Session mutation helpers ──────────────────────────────

  const togglePinSession = React.useCallback(async (id: string) => {
    const targetSession = sessions.find((s) => s.id === id)
    if (!targetSession) return

    if (authSession?.accessToken) {
      const response = await dashboardApi.patchSession(authSession.accessToken, id, { pinned: !targetSession.pinned })
      upsertSession(response.session)
    } else {
      const response = await patchMockSession("mock-token", id, { pinned: !targetSession.pinned })
      setSessions((prev) => sortSessions(prev.map((s) => (s.id === id ? response.session : s))))
    }
  }, [authSession?.accessToken, sessions, sortSessions, upsertSession])

  const toggleArchiveSession = React.useCallback(async (
    id: string,
    archived?: boolean,
  ): Promise<SessionView | null> => {
    const targetSession = sessionsRef.current.find((session) => session.id === id)
    if (!targetSession) return null
    const nextArchived = archived ?? !targetSession.archived

    if (authSession?.accessToken) {
      const response = await dashboardApi.patchSession(authSession.accessToken, id, { archived: nextArchived })
      const mapped = mapSession(response.session)
      upsertSession(response.session)
      return mapped
    }

    const response = await patchMockSession("mock-token", id, { archived: nextArchived })
    setSessions((prev) => sortSessions(prev.map((session) => (
      session.id === id ? response.session : session
    ))))
    return response.session
  }, [authSession?.accessToken, sortSessions, upsertSession])

  const renameSession = React.useCallback(async (id: string, title: string) => {
    const nextTitle = title.trim()
    if (!nextTitle) return false

    const targetSession = sessions.find((s) => s.id === id)
    if (!targetSession) return false
    if (targetSession.title === nextTitle) return true

    try {
      if (authSession?.accessToken) {
        const response = await dashboardApi.patchSession(authSession.accessToken, id, { title: nextTitle })
        upsertSession(response.session)
      } else {
        const response = await patchMockSession("mock-token", id, { title: nextTitle })
        setSessions((prev) => sortSessions(prev.map((s) => (s.id === id ? response.session : s))))
      }
      return true
    } catch {
      return false
    }
  }, [authSession?.accessToken, sessions, sortSessions, upsertSession])

  const addOptimisticMessage = React.useCallback((message: OptimisticSessionMessage) => {
    setOptimisticTopUntil(
      message.sessionId,
      Date.now() + SESSION_SEND_OPTIMISTIC_TOP_MS,
    )
    setSessions((current) => sortSessions(current))
    setOptimisticMessages((prev) => {
      const index = prev.findIndex((item) => item.clientMessageId === message.clientMessageId)
      if (index === -1) {
        const next = [...prev, message]
        optimisticMessagesRef.current = next
        return next
      }
      const next = [...prev]
      next[index] = message
      optimisticMessagesRef.current = next
      return next
    })
  }, [setOptimisticTopUntil, sortSessions])

  const bindOptimisticSession = React.useCallback((localSessionId: string, session: RealSessionView, attachments: AttachmentRef[] = [], modeOnly = false) => {
    // The local new-session row is not shown in the sidebar. Start the full
    // stability window when its canonical row first becomes sortable instead
    // of spending that window while create-and-start is still pending.
    transferOptimisticTop(
      localSessionId,
      session.id,
      Date.now() + SESSION_SEND_OPTIMISTIC_TOP_MS,
    )
    setSessionAliases((prev) => {
      if (prev[localSessionId] === session.id) return prev
      const next = { ...prev, [localSessionId]: session.id }
      sessionAliasesRef.current = next
      return next
    })
    setOptimisticMessages((prev) => {
      const next = prev.filter(message => !modeOnly || (message.sessionId !== localSessionId && message.sessionId !== session.id)).map((message) =>
        message.sessionId === localSessionId || message.sessionId === session.id
          ? {
              ...message,
              sessionId: session.id,
              session,
              state: message.state
                ? {
                    ...message.state,
                    sessionId: session.id,
                    externalSessionId: session.externalSessionId,
                  }
                : undefined,
              item: {
                ...(attachments.length > 0
                  ? withServerAttachments(message.item, attachments)
                  : message.item),
                sessionId: session.id,
              },
            }
          : message,
      )
      optimisticMessagesRef.current = next
      return next
    })
    const mapped = mapSession(session)
    setSessions((prev) => {
      const withoutLocal = prev.filter((item) => item.id !== localSessionId)
      const index = withoutLocal.findIndex((item) => item.id === mapped.id)
      if (index === -1) return sortSessions([mapped, ...withoutLocal])
      const current = withoutLocal[index]
      if (!current) return sortSessions([mapped, ...withoutLocal])
      const next = [...withoutLocal]
      next[index] = current.updatedSeq >= mapped.updatedSeq
        ? current
        : mapped
      return sortSessions(next)
    })
    const currentRoute = routeRef.current
    if (currentRoute.page === "session" && currentRoute.sessionId === localSessionId) {
      replaceRoute({ page: "session", sessionId: session.id })
    }
  }, [replaceRoute, sortSessions, transferOptimisticTop])

  const markOptimisticMessageFailed = React.useCallback((clientMessageId: string, message: string) => {
    const failed = optimisticMessagesRef.current.find(
      (entry) => entry.clientMessageId === clientMessageId,
    )
    if (failed) {
      clearOptimisticTop(failed.sessionId)
      setSessions((current) => sortSessions(current))
    }
    setOptimisticMessages((prev) => {
      const next = prev.map((entry) =>
        entry.clientMessageId === clientMessageId
          ? { ...entry, item: markOptimisticItemFailed(entry.item, message) }
          : entry,
      )
      optimisticMessagesRef.current = next
      return next
    })
  }, [clearOptimisticTop, sortSessions])

  const removeLocalCreation = React.useCallback((id: string) => {
    clearOptimisticTop(id)
    setOptimisticMessages(current => {
      const next = current.filter(message => message.localSessionId !== id)
      optimisticMessagesRef.current = next
      return next
    })
  }, [clearOptimisticTop])
  const editCreationRoute = React.useCallback((projectId: string) => {
    replaceRoute({ page: "home", projectId })
  }, [replaceRoute])
  const sessionCreation = useSessionCreation({
    storageScope: `${typeof window === "undefined" ? "" : window.location.origin}:${authSession?.userId ?? ""}`,
    userId: authSession?.userId ?? null,
    token: authSession?.accessToken ?? null,
    addMessage: addOptimisticMessage,
    bind: bindOptimisticSession,
    markFailed: markOptimisticMessageFailed,
    removeLocal: removeLocalCreation,
    open: openSession,
    edit: editCreationRoute,
  })

  const clearResolvedOptimisticMessages = React.useCallback((sessionId: string, items: TimelineItem[]) => {
    const resolvedClientMessageIds = new Set(
      items
        .filter((item) => !isOptimisticTimelineItem(item))
        .map(timelineClientMessageId)
        .filter((id): id is string => Boolean(id)),
    )
    if (resolvedClientMessageIds.size === 0) return
    setOptimisticMessages((prev) => {
      const next: OptimisticSessionMessage[] = []
      for (const message of prev) {
        const resolved = message.sessionId === sessionId && resolvedClientMessageIds.has(message.clientMessageId)
        if (resolved) {
          // The reconciled server item owns the preview URL after replacing this optimistic item.
          continue
        }
        next.push(message)
      }
      optimisticMessagesRef.current = next
      return next
    })
  }, [])

  const getOptimisticItems = React.useCallback((sessionId: string) => {
    return optimisticMessages
      .filter((message) => optimisticMessageMatchesSession(message, sessionId, sessionAliases))
      .map((message) => message.item)
  }, [optimisticMessages, sessionAliases])

  const getOptimisticSessionState = React.useCallback((sessionId: string): SessionLocalTimelineState | null => {
    const messages = optimisticMessages.filter((message) =>
      optimisticMessageMatchesSession(message, sessionId, sessionAliases),
    )
    const session = messages.find((message) => message.session)?.session
    const state = messages.find((message) => message.state)?.state
    if (!session) return null
    const items = mergeTimelineItems([], messages.map((message) => message.item))
    const nextSeq = items.reduce((max, item) => Math.max(max, item.updatedSeq), 0)
    return {
      session,
      state: state ?? null,
      items,
      nextSeq,
      hasMore: false,
      serverTime: new Date().toISOString(),
    }
  }, [optimisticMessages, sessionAliases])

  const isOptimisticSession = React.useCallback((sessionId: string) => {
    return optimisticMessages.some((message) =>
      message.localSessionId === sessionId &&
      message.sessionId === sessionId &&
      !sessionAliases[sessionId],
    )
  }, [optimisticMessages, sessionAliases])

  const appendPathToComposer = React.useCallback((path: string) => {
    if (route.page !== "session" || !route.sessionId) return false
    const targetSession = sessions.find((session) => session.id === route.sessionId)
    if (!targetSession?.takeover) return false
    composerInsertionSeqRef.current += 1
    setComposerInsertion({
      id: composerInsertionSeqRef.current,
      sessionId: route.sessionId,
      text: `@${path}`,
    })
    return true
  }, [route, sessions])

  const consumeComposerInsertion = React.useCallback((id: number) => {
    setComposerInsertion((current) => current?.id === id ? null : current)
  }, [])

  // ── Derived route fields ──────────────────────────────────

  const validPages: AppPage[] = ["joint", "team", "home", "new", "session", "settings", "admin", "mobile-connections", "tokens-anywhere", "device", "usage", "board", "tasks", "devices"]
  const page: AppPage = validPages.includes(route.page as AppPage) ? (route.page as AppPage) : "home"

  const routeSessionId = route.page === "session" ? route.sessionId : null
  const activeSessionId = routeSessionId ? resolveSessionAlias(routeSessionId, sessionAliases) : null
  const activeSessionOptimisticState = activeSessionId ? getOptimisticSessionState(activeSessionId) : null
  const activeSession = activeSessionId
    ? sessions.find((item) => item.id === activeSessionId) ??
      (activeSessionOptimisticState?.session ? mapSession(activeSessionOptimisticState.session) : null)
    : null
  const activeSessionPending = Boolean(
    routeSessionId &&
      !activeSession &&
      (routeSessionId.startsWith("session_") || sessionAliases[routeSessionId]),
  )
  const activeConnectorId = route.page === "device" ? route.connectorId : null
  const newSessionProjectId = route.page === "home" || route.page === "new" ? route.projectId ?? null : null
  const newSessionProject = newSessionProjectId
    ? projects.find((project) => project.id === newSessionProjectId) ?? null
    : null
  const newSessionFrom = route.page === "new" ? route.from ?? null : null
  const settingsTab = route.page === "settings" ? route.tab : "account"
  const adminSection: AdminSection = route.page === "admin" ? route.section : DEFAULT_ADMIN_SECTION

  const value: WorkspaceState = {
    connectors,
    sessions,
    projects,
    runtimes,
    modelConfig,
    refreshModelConfig,
    isLoading,
    routeReady,
    page,
    jointGroupId: route.page === "joint" ? route.groupId ?? null : null,
    teamGroupId: route.page === "team" ? route.groupId ?? null : null,
    activeSessionId,
    activeSession,
    activeSessionFallback: activeSessionOptimisticState?.session ?? null,
    activeSessionPending,
    activeConnectorId,
    newSessionProjectId,
    newSessionProject,
    newSessionFrom,
    settingsTab,
    adminSection,
    filter,
    search,
    sidebarShowsSessions,
    sidebarCompactSessions,
    panels,
    collapsed,
    popupBlocked,
    firstDevicePromptOpen,
    pairDeviceDialogOpen,
    composerInsertion,
    optimisticMessages,
    ...sessionCreation,
    openSession,
    goHome,
    replaceHome,
    navigate,
    navigateToDevice,
    startProjectSession,
    setFilter,
    setSearch,
    setSidebarShowsSessions,
    setSidebarCompactSessions,
    setPanelMode,
    toggleCollapse,
    dismissPopupBlocked,
    openPairDeviceDialog,
    closePairDeviceDialog,
    closeFirstDevicePrompt,
    togglePinSession,
    toggleArchiveSession,
    renameSession,
    createProject,
    resolveProject,
    updateProject,
    deleteProject,
    deleteSession,
    projectDeletionCount,
    abandonHistoryCleanup,
    archiveProjectSessions,
    markSessionRead,
    upsertSession,
    reportSessionStreamProgress,
    addOptimisticMessage,
    bindOptimisticSession,
    clearResolvedOptimisticMessages,
    getOptimisticItems,
    getOptimisticSessionState,
    isOptimisticSession,
    markOptimisticMessageFailed,
    appendPathToComposer,
    consumeComposerInsertion,
    refreshData: fetchData,
  }

  return <WorkspaceContext.Provider value={value}><AccountUsageProvider>{children}</AccountUsageProvider></WorkspaceContext.Provider>
}

function sameStableValue(left: unknown, right: unknown): boolean {
  return stableJson(left) === stableJson(right)
}

function sessionStatusIsBusy(status: string): boolean {
  return status === "running" || status === "waiting" || status === "pending"
}

function stableJson(value: unknown): string {
  if (Array.isArray(value)) {
    return `[${value.map((item) => stableJson(item)).join(",")}]`
  }
  if (value && typeof value === "object") {
    const record = value as Record<string, unknown>
    return `{${Object.keys(record)
      .sort()
      .map((key) => `${JSON.stringify(key)}:${stableJson(record[key])}`)
      .join(",")}}`
  }
  return JSON.stringify(value)
}
