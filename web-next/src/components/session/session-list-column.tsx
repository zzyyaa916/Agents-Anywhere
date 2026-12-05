"use client"

import * as React from "react"
import {
  Archive,
  ArchiveRestore,
  Folder,
  FolderInput,
  List,
  MoreHorizontal,
  Pencil,
  Pin,
  Plus,
  Search,
  Trash2,
  X,
} from "lucide-react"
import { useLocale, useTranslations } from "next-intl"
import { toast } from "sonner"

import { useAuth } from "@/components/auth/auth-context"
import { SessionAgentIcon } from "@/components/sidebar/session-agent-icon"
import {
  ContextMenu,
  ContextMenuContent,
  ContextMenuItem,
  ContextMenuSeparator,
  ContextMenuTrigger,
} from "@/components/ui/context-menu"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { useWorkspace, type WorkspaceSessionView } from "@/components/workspace-context"
import { dashboardApi } from "@/features/dashboard/api"
import type { ProjectView } from "@/features/dashboard/types"
import { runtimeStatusLabelKey, sessionRowMarkerKey } from "@/components/session/session-status"
import { cn } from "@/lib/utils"

const NO_PROJECT_ID = "__none__"

type ProjectGroup = {
  id: string
  project: ProjectView | null
  name: string
  pinned: boolean
  sessions: WorkspaceSessionView[]
}

type DialogState =
  | { kind: "rename-session"; session: WorkspaceSessionView; value: string }
  | { kind: "rename-project"; project: ProjectView; value: string }
  | { kind: "move"; session: WorkspaceSessionView; target: string }
  | { kind: "delete-session"; session: WorkspaceSessionView }
  | { kind: "delete-project"; project: ProjectView; count: number | null }
  | { kind: "archive-project"; project: ProjectView }
  | { kind: "archived"; project: ProjectView }
  | null

const STATUS_TONE: Record<string, { dot: string; pulse: boolean }> = {
  running: { dot: "bg-[#1f9d55]", pulse: true },
  waiting: { dot: "bg-[#1f9d55]", pulse: false },
  waitingApproval: { dot: "bg-[#d9930d]", pulse: false },
  idle: { dot: "bg-[#c8c8c0]", pulse: false },
  limited: { dot: "bg-[#d9930d]", pulse: false },
  error: { dot: "bg-[#d93b3b]", pulse: false },
  suspectedStuck: { dot: "bg-[#d9930d]", pulse: false },
  stopping: { dot: "bg-[#d9930d]", pulse: false },
  pendingReview: { dot: "bg-[#d9930d]", pulse: false },
}

function sessionStatus(
  status: string,
  unread: boolean,
  reviewState?: string | null,
): { key: string; dot: string; pulse: boolean } {
  const marker = sessionRowMarkerKey(reviewState)
  const key = marker ?? runtimeStatusLabelKey(status)
  if (key === "idle" && unread) {
    return { key: "unread", dot: "bg-[#3b5bdb]", pulse: false }
  }
  return { key, ...(STATUS_TONE[key] ?? { dot: "bg-[#c8c8c0]", pulse: false }) }
}

function relativeTime(iso: string | null | undefined, locale: string, now = Date.now()): string {
  if (!iso) return ""
  const then = Date.parse(iso)
  if (!Number.isFinite(then)) return ""
  const seconds = Math.round((then - now) / 1000)
  const abs = Math.abs(seconds)
  const rtf = new Intl.RelativeTimeFormat(locale, { numeric: "auto" })
  if (abs < 60) return rtf.format(0, "second")
  if (abs < 3600) return rtf.format(Math.round(seconds / 60), "minute")
  if (abs < 86400) return rtf.format(Math.round(seconds / 3600), "hour")
  if (abs < 86400 * 30) return rtf.format(Math.round(seconds / 86400), "day")
  return new Date(then).toLocaleDateString(locale, { month: "numeric", day: "numeric" })
}

const DIALOG_BUTTON = "inline-flex h-8 items-center justify-center rounded-lg border border-[#d6d6cf] bg-card px-[13px] text-[13px] whitespace-nowrap hover:bg-secondary disabled:cursor-not-allowed disabled:opacity-40"
const DIALOG_PRIMARY = "inline-flex h-8 items-center justify-center rounded-lg border border-foreground bg-foreground px-[13px] text-[13px] whitespace-nowrap text-background hover:bg-black disabled:cursor-not-allowed disabled:opacity-40"
const DIALOG_DANGER = "inline-flex h-8 items-center justify-center rounded-lg border border-[#d93b3b] bg-[#d93b3b] px-[13px] text-[13px] whitespace-nowrap text-white hover:bg-[#b42b2b] disabled:cursor-not-allowed disabled:opacity-40"
const FIELD_INPUT = "mt-3 h-[34px] w-full rounded-lg border border-[#d6d6cf] bg-card px-2.5 text-sm outline-none focus:border-[#3b5bdb]"

/**
 * The 会话 view's left column: search + new, project groups, and strictly
 * two-line session rows. Navigation itself lives in the 212px AppNav.
 */
export function SessionListColumn({
  className,
  onOpenSession,
}: {
  className?: string
  onOpenSession?: (sessionId: string) => void
}) {
  const {
    sessions,
    projects,
    activeSessionId,
    openSession,
    navigate,
    startProjectSession,
    togglePinSession,
    toggleArchiveSession,
    renameSession,
    updateProject,
    archiveProjectSessions,
    deleteSession,
    deleteProject,
    projectDeletionCount,
    upsertSession,
    refreshData,
  } = useWorkspace()
  const { session: auth } = useAuth()
  const t = useTranslations("dashboard.sessionList")
  const tStatus = useTranslations("dashboard.sessionStatus")
  const locale = useLocale()
  const [query, setQuery] = React.useState("")
  const [collapsed, setCollapsed] = React.useState<Set<string>>(() => new Set())
  const [dialog, setDialog] = React.useState<DialogState>(null)
  const [busy, setBusy] = React.useState(false)

  const groups = React.useMemo<ProjectGroup[]>(() => {
    const needle = query.trim().toLocaleLowerCase()
    const projectIds = new Set(projects.map((project) => project.id))
    const active = sessions.filter((session) => !session.archived)
    const sessionsFor = (projectId: string | null) => active
      .filter((session) => (projectId ? session.projectId === projectId : !session.projectId || !projectIds.has(session.projectId)))
      .filter((session) => !needle || (session.title ?? "").toLocaleLowerCase().includes(needle))
      .slice()
      .sort((left, right) => Number(right.pinned) - Number(left.pinned))

    const pinned = projects.filter((project) => project.pinned)
    const regular = projects.filter((project) => !project.pinned)
    const ordered = [...pinned, ...regular]
    const next: ProjectGroup[] = ordered.map((project) => ({
      id: project.id,
      project,
      name: project.name,
      pinned: Boolean(project.pinned),
      sessions: sessionsFor(project.id),
    })).filter((group) => !needle || group.sessions.length > 0)
    const unassigned = sessionsFor(null)
    if (unassigned.length > 0) {
      next.push({ id: NO_PROJECT_ID, project: null, name: t("noProject"), pinned: false, sessions: unassigned })
    }
    return next
  }, [projects, query, sessions, t])

  const showGroup = (group: ProjectGroup) => Boolean(query.trim()) || !collapsed.has(group.id)

  const toggleGroup = (groupId: string) => {
    if (query.trim()) return
    setCollapsed((current) => {
      const next = new Set(current)
      if (next.has(groupId)) next.delete(groupId)
      else next.add(groupId)
      return next
    })
  }

  const open = (session: WorkspaceSessionView) => {
    openSession(session.id)
    onOpenSession?.(session.id)
  }

  const patchProject = async (project: ProjectView, patch: { pinned?: boolean; name?: string }) => {
    const updated = await updateProject(project.id, patch)
    if (!updated) toast.error(t("updateProjectFailed"))
    return updated
  }

  const restoreArchived = async (sessionId: string) => {
    const updated = await toggleArchiveSession(sessionId, false)
    if (updated) {
      toast.success(t("restored"))
      if (dialog?.kind === "archived") {
        const project = dialog.project
        setDialog({ kind: "archived", project })
      }
    }
  }

  const archivedFor = (project: ProjectView) => sessions.filter(
    (session) => session.archived && session.projectId === project.id,
  )

  const submitDialog = async () => {
    if (!dialog || busy) return
    setBusy(true)
    try {
      switch (dialog.kind) {
        case "rename-session": {
          const value = dialog.value.trim()
          if (!value) return
          const ok = await renameSession(dialog.session.id, value)
          if (!ok) {
            toast.error(t("renameFailed"))
            return
          }
          setDialog(null)
          return
        }
        case "rename-project": {
          const value = dialog.value.trim()
          if (!value) return
          const updated = await patchProject(dialog.project, { name: value })
          if (updated) setDialog(null)
          return
        }
        case "move": {
          if (dialog.target === dialog.session.projectId) {
            setDialog(null)
            return
          }
          const token = auth?.accessToken
          if (!token) return
          const response = await dashboardApi.patchSession(
            token,
            dialog.session.id,
            { projectId: dialog.target },
          )
          upsertSession(response.session)
          refreshData()
          toast.success(t("moved"))
          setDialog(null)
          return
        }
        case "delete-session": {
          await deleteSession(dialog.session.id)
          toast.success(t("deleted"))
          setDialog(null)
          return
        }
        case "delete-project": {
          const count = dialog.count ?? (await projectDeletionCount(dialog.project.id).catch(() => 0))
          const ok = await deleteProject(dialog.project.id, count)
          if (ok) {
            toast.success(t("projectDeleted"))
            setDialog(null)
          } else {
            toast.error(t("deleteProjectFailed"))
          }
          return
        }
        case "archive-project": {
          const ok = await archiveProjectSessions(dialog.project.id)
          if (ok) {
            toast.success(t("projectArchived"))
            setDialog(null)
          } else {
            toast.error(t("archiveProjectFailed"))
          }
          return
        }
        default:
          return
      }
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t("actionFailed"))
    } finally {
      setBusy(false)
    }
  }

  const openDeleteProject = async (project: ProjectView) => {
    setDialog({ kind: "delete-project", project, count: null })
    try {
      const count = await projectDeletionCount(project.id)
      setDialog((current) => current?.kind === "delete-project" && current.project.id === project.id
        ? { ...current, count }
        : current)
    } catch {
      // The dialog keeps the unresolved count and asks again on confirm.
    }
  }

  return (
    <aside
      data-slot="session-list-column"
      aria-label={t("label")}
      className={cn("flex w-[288px] shrink-0 flex-col border-r border-border bg-card max-[820px]:w-full max-[820px]:border-r-0", className)}
    >
      <div className="flex gap-1.5 px-2 pb-2 pt-2.5">
        <label className="flex h-8 min-w-0 flex-1 items-center gap-1.5 rounded-lg bg-secondary px-2.5 text-[#a8a8a0]">
          <Search className="size-3.5 shrink-0" aria-hidden="true" />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={t("search")}
            aria-label={t("search")}
            className="min-w-0 flex-1 bg-transparent text-[13px] text-foreground outline-none placeholder:text-[#a8a8a0]"
          />
        </label>
        <button
          type="button"
          onClick={() => navigate("new")}
          className="inline-flex h-8 shrink-0 items-center gap-1 rounded-lg border border-[#d6d6cf] bg-card px-[13px] text-[13px] whitespace-nowrap hover:bg-secondary max-[820px]:px-2.5"
        >
          <Plus className="size-3.5" aria-hidden="true" />
          {t("new")}
        </button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-2 pb-3">
        {groups.map((group) => {
          const expanded = showGroup(group)
          return (
            <div key={group.id} className="mt-1.5">
              <div
                role="button"
                tabIndex={0}
                data-project-group={group.id}
                aria-expanded={expanded}
                onClick={() => toggleGroup(group.id)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault()
                    toggleGroup(group.id)
                  }
                }}
                className="group/prow flex h-[30px] cursor-pointer items-center gap-[7px] rounded-[7px] pl-2 pr-1 text-[13px] text-[#4a4a44] hover:bg-secondary"
              >
                <Folder className="size-[15px] shrink-0 text-[#a8a8a0]" aria-hidden="true" />
                <span className="min-w-0 flex-1 truncate font-medium">{group.name}</span>
                {group.pinned ? <Pin className="size-[13px] shrink-0 text-[#a8a8a0]" aria-hidden="true" /> : null}
                <span className="shrink-0 text-xs text-[#a8a8a0]">{group.sessions.length}</span>
                <span className="ml-0.5 flex shrink-0 items-center gap-0.5 opacity-0 transition-opacity group-hover/prow:opacity-100 group-focus-within/prow:opacity-100 [@media(hover:none)]:opacity-100">
                  <button
                    type="button"
                    aria-label={t("newInProject", { name: group.name })}
                    title={t("newInProject", { name: group.name })}
                    onClick={(event) => {
                      event.stopPropagation()
                      if (group.project) startProjectSession(group.project.id)
                      else navigate("new")
                    }}
                    className="flex size-[26px] items-center justify-center rounded-md text-muted-foreground hover:bg-card hover:text-foreground"
                  >
                    <Plus className="size-3.5" aria-hidden="true" />
                  </button>
                  <ProjectMenu
                    group={group}
                    onPin={() => {
                      const project = group.project
                      if (!project) return
                      const pinned = !project.pinned
                      void patchProject(project, { pinned }).then((updated) => {
                        if (updated) toast.success(pinned ? t("projectPinned") : t("projectUnpinned"))
                      })
                    }}
                    onNew={() => group.project ? startProjectSession(group.project.id) : navigate("new")}
                    onRename={() => group.project ? setDialog({ kind: "rename-project", project: group.project, value: group.project.name }) : undefined}
                    onArchived={() => group.project ? setDialog({ kind: "archived", project: group.project }) : undefined}
                    onArchive={() => group.project ? setDialog({ kind: "archive-project", project: group.project }) : undefined}
                    onDelete={() => group.project ? void openDeleteProject(group.project) : undefined}
                    labels={{
                      options: t("projectOptions"),
                      pin: t("pinProject"),
                      unpin: t("unpinProject"),
                      new: t("newHere"),
                      rename: t("rename"),
                      archived: t("archivedList"),
                      archive: t("archiveProject"),
                      delete: t("deleteProject"),
                    }}
                  />
                </span>
              </div>

              {expanded ? (
                <div className="mt-0.5">
                  {group.sessions.length === 0 ? (
                    <div className="px-2 py-1.5 pl-6 text-xs text-muted-foreground">{t("noSessions")}</div>
                  ) : (
                    group.sessions.map((session) => (
                      <SessionRow
                        key={session.id}
                        session={session}
                        active={session.id === activeSessionId}
                        locale={locale}
                        statusText={(key: string) => tStatus(key)}
                        onOpen={() => open(session)}
                        onPin={() => togglePinSession(session.id)}
                        onArchive={() => void toggleArchiveSession(session.id)}
                        onRename={() => setDialog({ kind: "rename-session", session, value: session.title ?? "" })}
                        onMove={() => setDialog({ kind: "move", session, target: session.projectId ?? projects[0]?.id ?? NO_PROJECT_ID })}
                        onDelete={() => setDialog({ kind: "delete-session", session })}
                        labels={{
                          pin: session.pinned ? t("unpin") : t("pin"),
                          archive: t("archive"),
                          rename: t("rename"),
                          move: t("moveToProject"),
                          delete: t("deleteSession"),
                          togglePin: session.pinned ? t("unpin") : t("pin"),
                          toggleArchive: t("archive"),
                        }}
                      />
                    ))
                  )}
                </div>
              ) : null}
            </div>
          )
        })}
        {!groups.length ? <p className="px-2 py-6 text-center text-xs text-muted-foreground">{t("empty")}</p> : null}
      </div>

      {dialog?.kind === "archived" ? (
        <ArchivedDrawer
          project={dialog.project}
          sessions={archivedFor(dialog.project)}
          onClose={() => setDialog(null)}
          onRestore={(id) => void restoreArchived(id)}
        />
      ) : (
      <ListDialog state={dialog} onClose={() => { if (!busy) setDialog(null) }} onSubmit={() => void submitDialog()}>
        {dialog?.kind === "rename-session" ? (
          <input
            autoFocus
            aria-label={t("rename")}
            value={dialog.value}
            onChange={(event) => setDialog({ ...dialog, value: event.target.value })}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault()
                void submitDialog()
              }
            }}
            className={FIELD_INPUT}
          />
        ) : null}
        {dialog?.kind === "rename-project" ? (
          <input
            autoFocus
            aria-label={t("rename")}
            value={dialog.value}
            onChange={(event) => setDialog({ ...dialog, value: event.target.value })}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault()
                void submitDialog()
              }
            }}
            className={FIELD_INPUT}
          />
        ) : null}
        {dialog?.kind === "move" ? (
          <select
            aria-label={t("moveToProject")}
            value={dialog.target}
            onChange={(event) => setDialog({ ...dialog, target: event.target.value })}
            className={FIELD_INPUT}
          >
            {projects.map((project) => (
              <option key={project.id} value={project.id}>{project.name}</option>
            ))}
          </select>
        ) : null}
      </ListDialog>
      )}
    </aside>
  )
}

function ProjectMenu({
  group,
  labels,
  onPin,
  onNew,
  onRename,
  onArchived,
  onArchive,
  onDelete,
}: {
  group: ProjectGroup
  labels: Record<string, string>
  onPin: () => void
  onNew: () => void
  onRename: () => void
  onArchived: () => void
  onArchive: () => void
  onDelete: () => void
}) {
  const root = group.project
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button
          type="button"
          aria-label={labels.options}
          title={labels.options}
          onClick={(event) => event.stopPropagation()}
          className="flex size-[26px] items-center justify-center rounded-md text-muted-foreground hover:bg-card hover:text-foreground"
        >
          <MoreHorizontal className="size-[15px]" aria-hidden="true" />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent
        align="end"
        sideOffset={4}
        collisionPadding={8}
        className="w-[184px] rounded-xl border border-border bg-popover p-1 shadow-[0_12px_36px_rgba(0,0,0,0.14)]"
      >
        {root ? (
          <>
            <MenuRow icon={<Pin className="size-4" />} onSelect={onPin}>
              {root.pinned ? labels.unpin : labels.pin}
            </MenuRow>
            <MenuRow icon={<Plus className="size-4" />} onSelect={onNew}>{labels.new}</MenuRow>
            <MenuRow icon={<Pencil className="size-4" />} onSelect={onRename}>{labels.rename}</MenuRow>
            <MenuRow icon={<List className="size-4" />} onSelect={onArchived}>{labels.archived}</MenuRow>
            <MenuRow icon={<Archive className="size-4" />} onSelect={onArchive}>{labels.archive}</MenuRow>
            <DropdownMenuSeparator className="mx-1.5 my-1" />
            <MenuRow danger icon={<Trash2 className="size-4" />} onSelect={onDelete}>{labels.delete}</MenuRow>
          </>
        ) : (
          <>
            <MenuRow icon={<Plus className="size-4" />} onSelect={onNew}>{labels.new}</MenuRow>
            <MenuRow icon={<List className="size-4" />} onSelect={onArchived}>{labels.archived}</MenuRow>
          </>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

function MenuRow({
  icon,
  children,
  danger,
  onSelect,
}: {
  icon: React.ReactNode
  children: React.ReactNode
  danger?: boolean
  onSelect: () => void
}) {
  return (
    <DropdownMenuItem
      onSelect={onSelect}
      className={cn("h-[34px] gap-2.5 rounded-lg px-2.5 text-[13px]", danger && "text-[#d93b3b] focus:text-[#d93b3b]")}
    >
      <span className={cn("flex size-4 shrink-0 items-center justify-center", danger ? "text-[#d93b3b]" : "text-muted-foreground")}>{icon}</span>
      {children}
    </DropdownMenuItem>
  )
}

function SessionRow({
  session,
  active,
  locale,
  statusText,
  labels,
  onOpen,
  onPin,
  onArchive,
  onRename,
  onMove,
  onDelete,
}: {
  session: WorkspaceSessionView
  active: boolean
  locale: string
  statusText: (key: string) => string
  labels: {
    pin: string
    archive: string
    rename: string
    move: string
    delete: string
    togglePin: string
    toggleArchive: string
  }
  onOpen: () => void
  onPin: () => void
  onArchive: () => void
  onRename: () => void
  onMove: () => void
  onDelete: () => void
}) {
  const longPress = React.useRef<number | null>(null)
  const suppressClick = React.useRef(false)
  const status = sessionStatus(session.status, session.unread, session.reviewState)
  const relative = relativeTime(session.lastActivityAt ?? session.sortAt, locale)
  const secondLine = [statusText(status.key), relative].filter(Boolean).join(" · ")

  const clearLongPress = () => {
    if (longPress.current !== null) {
      window.clearTimeout(longPress.current)
      longPress.current = null
    }
  }

  return (
    <ContextMenu>
      <ContextMenuTrigger asChild>
        <div
          role="button"
          tabIndex={0}
          data-session-entry={session.id}
          title={session.title ?? ""}
          onClick={() => {
            if (suppressClick.current) {
              suppressClick.current = false
              return
            }
            onOpen()
          }}
          onKeyDown={(event) => {
            if (event.key === "Enter" || event.key === " ") {
              event.preventDefault()
              onOpen()
            }
          }}
          onPointerDown={(event) => {
            if (event.pointerType !== "touch") return
            const target = event.currentTarget
            const x = event.clientX
            const y = event.clientY
            suppressClick.current = false
            longPress.current = window.setTimeout(() => {
              suppressClick.current = true
              target.dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, clientX: x, clientY: y }))
            }, 550)
          }}
          onPointerUp={clearLongPress}
          onPointerMove={clearLongPress}
          onPointerCancel={clearLongPress}
          onPointerLeave={clearLongPress}
          className={cn(
            "group/si relative flex w-full cursor-pointer items-start gap-2.5 rounded-lg py-1.5 pl-6 pr-2 text-left hover:bg-secondary",
            active && "bg-[#edf1fd] hover:bg-[#edf1fd]",
          )}
        >
          {session.pinned ? (
            <Pin className="absolute left-2 top-2.5 size-3 text-[#3b5bdb]" aria-hidden="true" />
          ) : null}
          <span className="mt-0.5 flex size-5 shrink-0 items-center justify-center [&_svg]:size-5">
            <SessionAgentIcon runtime={session.runtime} runtimeType={session.runtimeType} colored />
          </span>
          <span className="min-w-0 flex-1">
            <span className={cn("block truncate text-[13px] leading-[18px]", active && "font-semibold")}>
              {session.title ?? ""}
            </span>
            <span className="flex min-w-0 items-center gap-1.5 text-xs leading-[18px] text-muted-foreground">
              <span aria-hidden="true" className={cn("size-[7px] shrink-0 rounded-full", status.dot, status.pulse && "animate-pulse")} />
              <span className="min-w-0 truncate">{secondLine}</span>
            </span>
          </span>
          <span className="hidden shrink-0 items-center gap-1 self-center group-hover/si:flex group-focus-within/si:flex [@media(hover:none)]:flex">
            <button
              type="button"
              aria-label={labels.togglePin}
              title={labels.togglePin}
              onClick={(event) => {
                event.stopPropagation()
                onPin()
              }}
              className={cn(
                "flex size-7 items-center justify-center rounded-lg border bg-card text-muted-foreground hover:text-foreground",
                session.pinned ? "border-[#c9d4f7] text-[#3b5bdb]" : "border-border",
              )}
            >
              <Pin className="size-3.5" aria-hidden="true" />
            </button>
            <button
              type="button"
              aria-label={labels.toggleArchive}
              title={labels.toggleArchive}
              onClick={(event) => {
                event.stopPropagation()
                onArchive()
              }}
              className="flex size-7 items-center justify-center rounded-lg border border-border bg-card text-muted-foreground hover:text-foreground"
            >
              <Archive className="size-3.5" aria-hidden="true" />
            </button>
          </span>
        </div>
      </ContextMenuTrigger>
      <ContextMenuContent className="w-[184px] rounded-xl border border-border bg-popover p-1 shadow-[0_12px_36px_rgba(0,0,0,0.14)]">
        <ContextMenuItem onSelect={onPin} className="h-[34px] gap-2.5 rounded-lg px-2.5 text-[13px]">
          <Pin className="size-4 text-muted-foreground" />
          {labels.pin}
        </ContextMenuItem>
        <ContextMenuItem onSelect={onArchive} className="h-[34px] gap-2.5 rounded-lg px-2.5 text-[13px]">
          <Archive className="size-4 text-muted-foreground" />
          {labels.archive}
        </ContextMenuItem>
        <ContextMenuItem onSelect={onRename} className="h-[34px] gap-2.5 rounded-lg px-2.5 text-[13px]">
          <Pencil className="size-4 text-muted-foreground" />
          {labels.rename}
        </ContextMenuItem>
        <ContextMenuItem onSelect={onMove} className="h-[34px] gap-2.5 rounded-lg px-2.5 text-[13px]">
          <FolderInput className="size-4 text-muted-foreground" />
          {labels.move}
        </ContextMenuItem>
        <ContextMenuSeparator className="mx-1.5 my-1" />
        <ContextMenuItem onSelect={onDelete} className="h-[34px] gap-2.5 rounded-lg px-2.5 text-[13px] text-[#d93b3b] focus:text-[#d93b3b]">
          <Trash2 className="size-4 text-[#d93b3b]" />
          {labels.delete}
        </ContextMenuItem>
      </ContextMenuContent>
    </ContextMenu>
  )
}

function ArchivedList({
  project,
  sessions,
  onRestore,
}: {
  project: ProjectView
  sessions: WorkspaceSessionView[]
  onRestore: (sessionId: string) => void
}) {
  const t = useTranslations("dashboard.sessionList")
  return (
    <div className="mt-2 flex max-h-72 flex-col gap-1 overflow-y-auto">
      {sessions.length === 0 ? (
        <p className="py-2 text-xs text-muted-foreground">{t("noArchived")}</p>
      ) : (
        sessions.map((session) => (
          <div key={session.id} className="flex items-center gap-3 border-b border-border py-2.5 last:border-0">
            <span className="min-w-0 flex-1 truncate text-[13px]">{session.title}</span>
            <button type="button" className={DIALOG_BUTTON} onClick={() => onRestore(session.id)}>
              <ArchiveRestore className="mr-1 size-3.5" aria-hidden="true" />
              {t("restore")}
            </button>
          </div>
        ))
      )}
      <span className="sr-only">{project.name}</span>
    </div>
  )
}

function ArchivedDrawer({
  project,
  sessions,
  onClose,
  onRestore,
}: {
  project: ProjectView
  sessions: WorkspaceSessionView[]
  onClose: () => void
  onRestore: (sessionId: string) => void
}) {
  const t = useTranslations("dashboard.sessionList")
  return (
    <div role="dialog" aria-modal="true" aria-label={`${t("archivedList")} · ${project.name}`} className="fixed inset-0 z-[71] flex justify-end">
      <div aria-hidden="true" className="absolute inset-0 bg-[rgba(20,20,18,0.2)]" onClick={onClose} />
      <aside className="relative flex h-full w-[440px] max-w-full flex-col bg-card text-card-foreground shadow-[-12px_0_40px_rgba(0,0,0,0.12)]">
        <div className="flex shrink-0 items-center gap-2.5 border-b border-border px-[18px] py-3.5">
          <span className="min-w-0 flex-1 truncate text-[15px] font-semibold">{t("archivedList")} · {project.name}</span>
          <button
            type="button"
            aria-label="关闭"
            title="关闭"
            className="flex size-8 shrink-0 items-center justify-center rounded-lg text-muted-foreground hover:bg-secondary hover:text-foreground"
            onClick={onClose}
          >
            <X className="size-4" />
          </button>
        </div>
        <div className="min-h-0 flex-1 overflow-auto px-[18px] py-4">
          <ArchivedList project={project} sessions={sessions} onRestore={onRestore} />
        </div>
      </aside>
    </div>
  )
}

function ListDialog({
  state,
  onClose,
  onSubmit,
  children,
}: {
  state: DialogState
  onClose: () => void
  onSubmit: () => void
  children: React.ReactNode
}) {
  const t = useTranslations("dashboard.sessionList")
  const tCommon = useTranslations("common")
  if (!state) return null

  const title = (() => {
    switch (state.kind) {
      case "rename-session": return t("renameSession")
      case "rename-project": return t("renameProject")
      case "move": return t("moveToProject")
      case "delete-session": return t("deleteSessionTitle")
      case "delete-project": return t("deleteProjectTitle")
      case "archive-project": return t("archiveProjectTitle", { name: state.project.name })
      case "archived": return `${t("archivedList")} · ${state.project.name}`
      default: return ""
    }
  })()

  const submitLabel = state.kind === "delete-session" || state.kind === "delete-project"
    ? t("delete")
    : state.kind === "archive-project"
      ? t("archiveProject")
      : t("confirm")

  return (
    <div
      className="fixed inset-0 z-[80] flex items-center justify-center bg-[rgba(20,20,18,0.32)] p-4"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <div
        data-session-list-dialog
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="w-[420px] max-w-full rounded-[14px] bg-card p-5 text-card-foreground shadow-[0_20px_50px_rgba(0,0,0,0.2)]"
      >
        <div className="text-[15px] font-semibold">{title}</div>
        <DialogBody state={state} />
        {children}
        <div className="mt-[18px] flex justify-end gap-2">
          <button type="button" className={DIALOG_BUTTON} onClick={onClose}>
            {state.kind === "archived" ? tCommon("close") : tCommon("cancel")}
          </button>
          {state.kind === "archived" ? null : (
            <button
              type="button"
              className={state.kind === "delete-session" || state.kind === "delete-project" ? DIALOG_DANGER : DIALOG_PRIMARY}
              onClick={onSubmit}
            >
              {submitLabel}
            </button>
          )}
        </div>
      </div>
    </div>
  )
}

function DialogBody({ state }: { state: NonNullable<DialogState> }) {
  const t = useTranslations("dashboard.sessionList")
  switch (state.kind) {
    case "delete-session":
      return (
        <>
          <div className="mt-1.5 truncate text-xs text-muted-foreground" title={state.session.title ?? ""}>
            {t("quote", { title: state.session.title ?? "" })}
          </div>
          <div className="mt-1 text-xs text-[#a8a8a0]">{t("deleteSessionNote")}</div>
        </>
      )
    case "delete-project":
      return (
        <div className="mt-1.5 truncate text-xs text-muted-foreground" title={state.project.name}>
          {t("deleteProjectNote", { name: state.project.name, count: state.count ?? "…" })}
        </div>
      )
    case "archive-project":
      return <div className="mt-1.5 text-xs text-muted-foreground">{t("archiveProjectNote", { name: state.project.name })}</div>
    case "archived":
      return null
    case "move":
      return <div className="mt-1.5 text-xs text-muted-foreground">{t("moveNote")}</div>
    default:
      return null
  }
}
