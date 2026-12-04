"use client"

import * as React from "react"
import { Archive, ArchiveRestore, Copy, FolderOpen, Pencil, Pin, PinOff, Trash2 } from "lucide-react"
import { toast } from "sonner"
import {
  ContextMenu,
  ContextMenuContent,
  ContextMenuItem,
  ContextMenuSeparator,
  ContextMenuTrigger,
} from "@/components/ui/context-menu"
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Separator } from "@/components/ui/separator"
import { SessionAgentIcon } from "@/components/sidebar/session-agent-icon"
import {
  SidebarMenuButton,
  SidebarMenuItem,
} from "@/components/ui/sidebar"
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip"
import { copyText } from "@/lib/clipboard"
import { cn } from "@/lib/utils"
import { useLocale, useTranslations } from "next-intl"
import { HistoryDeleteDialog } from "@/components/sidebar/history-delete-dialog"
import { useWorkspace } from "@/components/workspace-context"


export function SessionSidebarItem({
  item,
  meta = null,
  inset = false,
  previousConnectorId = null,
  isActive,
  onOpen,
  onTogglePin,
  onToggleArchive,
  onRename,
}: {
  item: { runtime: string; runtimeType?: string; id: string; lastActivityAt?: string | null; sortAt?: string | null; connectorId: string; projectId?: string | null; cwd?: string | null; title?: string | null; status: string; unread: boolean; pinned: boolean; archived: boolean }
  /** Optional `device · agent` identity line for sessions shown outside projects. */
  meta?: string | null
  inset?: boolean
  /** Device of the row above; a repeated device collapses to `^`. */
  previousConnectorId?: string | null
  isActive: boolean
  onOpen: () => void
  onTogglePin: () => void
  onToggleArchive: () => void
  onRename: (title: string) => Promise<boolean>
}) {
  const t = useTranslations("dashboard")
  const tSession = useTranslations("dashboard.session")
  const tCommon = useTranslations("common")
  const { connectors, projects, sidebarShowsSessions, sidebarCompactSessions } = useWorkspace()
  const deviceName = connectors.find((connector) => connector.id === item.connectorId)?.name ?? item.connectorId
  const projectName = projects.find((project) => project.id === item.projectId)?.name
    || item.cwd?.split(/[\\/]/).filter(Boolean).pop()
  const deviceLabel = previousConnectorId === item.connectorId ? "^" : deviceName
  const contextLabel = [projectName, deviceLabel].filter(Boolean).join(" · ")
  const showContext = sidebarShowsSessions && !sidebarCompactSessions && !inset && Boolean(contextLabel)
  const [deleteOpen, setDeleteOpen] = React.useState(false)
  const [renameOpen, setRenameOpen] = React.useState(false)
  const [titleDraft, setTitleDraft] = React.useState(item.title ?? "")
  const [renaming, setRenaming] = React.useState(false)
  const isBusy = item.status === "running" || item.status === "waiting" || item.status === "pending"
  const locale = useLocale()
  const statusLine = sessionStatusLine(item.status, item.unread, t)
  const relative = formatRelativeTime(item.lastActivityAt ?? item.sortAt ?? null, locale)
  const secondLine = [statusLine.label, relative, meta].filter(Boolean).join(" · ")

  React.useEffect(() => {
    if (!renameOpen) setTitleDraft(item.title ?? "")
  }, [item.title, renameOpen])

  const cancelRename = React.useCallback(() => {
    setTitleDraft(item.title ?? "")
    setRenameOpen(false)
  }, [item.title])

  const submitRename = React.useCallback(async () => {
    const nextTitle = titleDraft.trim()
    if (!nextTitle) {
      cancelRename()
      return
    }
    if (renaming) return
    if (nextTitle === item.title) {
      setRenameOpen(false)
      return
    }
    setRenaming(true)
    try {
      const ok = await onRename(nextTitle)
      if (ok) setRenameOpen(false)
      else toast.error(tSession("renameFailed"))
    } finally {
      setRenaming(false)
    }
  }, [cancelRename, item.title, onRename, renaming, tSession, titleDraft])

  const copySessionId = async () => {
    try {
      await copyText(item.id)
      toast.success(t("actions.copiedSessionId"))
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t("actions.copyFailed"))
    }
  }

  return (
    <>
      <ContextMenu>
        {/* Session rows bleed through the group and content padding so the
            selection reads as a full-width bar. */}
        <SidebarMenuItem
          className="group/session -mx-4"
        >
          <ContextMenuTrigger asChild>
            <div>
              <SidebarMenuButton
                isActive={isActive}
                onClick={onOpen}
                className={cn(
                  "rounded-none px-7 text-muted-foreground data-[active=true]:text-foreground",
                  "h-auto flex-col items-stretch gap-0.5 py-1.5",
                  inset && "pl-8.5 has-[>svg:first-child]:pl-8.5",
                  "group-hover/session:pr-[5.25rem] group-focus-within/session:pr-[5.25rem]",
                )}
              >
                <span className="flex min-w-0 w-full items-center gap-2">
                  <SessionAgentIcon runtime={item.runtime} runtimeType={item.runtimeType} colored />
                  <span className="min-w-0 flex-1 truncate text-[13px]" title={item.title ?? ""}>{item.title ?? ""}</span>
                </span>
                <span className="flex min-w-0 w-full items-center gap-1.5 pl-6 text-xs font-normal leading-4 text-muted-foreground">
                  <span
                    aria-hidden
                    className={cn("size-1.5 shrink-0 rounded-full", statusLine.dot, isBusy && "animate-pulse")}
                  />
                  <span className="min-w-0 truncate">{showContext ? [secondLine, contextLabel].join(" · ") : secondLine}</span>
                </span>
              </SidebarMenuButton>
            </div>
          </ContextMenuTrigger>

          {showContext ? (
            <div className="pointer-events-none absolute inset-x-7 bottom-0 group-last/session:hidden">
              <Separator />
            </div>
          ) : null}

          {(
            <TooltipProvider delayDuration={300}>
              <div
                className={cn(
                  "absolute right-5 top-1/2 hidden -translate-y-1/2 items-center gap-0.5",
                  "top-4",
                  "group-hover/session:flex group-focus-within/session:flex",
                )}
              >
                <Tooltip>
                  <TooltipTrigger asChild>
                    <button
                      type="button"
                      aria-label={item.pinned ? t("actions.unpinChat") : t("actions.pinChat")}
                      onClick={(e) => {
                        e.stopPropagation()
                        onTogglePin()
                      }}
                      className={cn(
                        "rounded p-1 transition-colors hover:bg-sidebar-accent/65 hover:text-foreground",
                        item.pinned ? "text-primary" : "text-muted-foreground",
                      )}
                    >
                      {item.pinned ? (
                        <PinOff className="size-3" />
                      ) : (
                        <Pin className="size-3" />
                      )}
                    </button>
                  </TooltipTrigger>
                  <TooltipContent side="top" sideOffset={4}>
                    {item.pinned ? t("actions.unpinChat") : t("actions.pinChat")}
                  </TooltipContent>
                </Tooltip>
                <Tooltip>
                  <TooltipTrigger asChild>
                    <button
                      type="button"
                      aria-label={item.archived ? t("actions.unarchiveChat") : t("actions.archiveChat")}
                      onClick={(e) => {
                        e.stopPropagation()
                        onToggleArchive()
                      }}
                      className="rounded p-1 text-muted-foreground transition-colors hover:bg-sidebar-accent/65 hover:text-foreground"
                    >
                      {item.archived ? (
                        <ArchiveRestore className="size-3" />
                      ) : (
                        <Archive className="size-3" />
                      )}
                    </button>
                  </TooltipTrigger>
                  <TooltipContent side="top" sideOffset={4}>
                    {item.archived ? t("actions.unarchiveChat") : t("actions.archiveChat")}
                  </TooltipContent>
                </Tooltip>
              </div>
            </TooltipProvider>
          )}
        </SidebarMenuItem>
        <ContextMenuContent className="w-52">
          <ContextMenuItem onSelect={onOpen}>
            <FolderOpen className="size-4" />
            {t("actions.open")}
          </ContextMenuItem>
          <ContextMenuItem onSelect={() => setRenameOpen(true)}>
            <Pencil className="size-4" />
            {t("actions.rename")}
          </ContextMenuItem>
          <ContextMenuItem onSelect={onTogglePin}>
            {item.pinned ? <PinOff className="size-4" /> : <Pin className="size-4" />}
            {item.pinned ? t("actions.unpin") : t("actions.pin")}
          </ContextMenuItem>
          <ContextMenuItem onSelect={onToggleArchive}>
            {item.archived ? (
              <ArchiveRestore className="size-4" />
            ) : (
              <Archive className="size-4" />
            )}
            {item.archived ? t("actions.unarchive") : t("actions.archive")}
          </ContextMenuItem>
          <ContextMenuSeparator />
          <ContextMenuItem onSelect={() => void copySessionId()}>
            <Copy className="size-4" />
            {t("actions.copySessionId")}
          </ContextMenuItem>
          <ContextMenuSeparator />
          <ContextMenuItem variant="destructive" onSelect={() => setDeleteOpen(true)}>
            <Trash2 className="size-4" />
            {t("historyDelete.confirm")}
          </ContextMenuItem>
        </ContextMenuContent>
      </ContextMenu>

      <HistoryDeleteDialog open={deleteOpen} onOpenChange={setDeleteOpen} id={item.id} name={item.title || item.id} />

      <Dialog open={renameOpen} onOpenChange={(open: boolean) => {
        if (open) {
          setTitleDraft(item.title ?? "")
          setRenameOpen(true)
        } else {
          cancelRename()
        }
      }}>
        <DialogContent className="sm:max-w-sm">
          <form
            className="space-y-4"
            onSubmit={(event) => {
              event.preventDefault()
              void submitRename()
            }}
          >
            <DialogHeader>
              <DialogTitle>{tSession("renameTitle")}</DialogTitle>
            </DialogHeader>
            <Input
              autoFocus
              value={titleDraft}
              onChange={(event) => setTitleDraft(event.currentTarget.value)}
              onKeyDown={(event) => {
                if (event.nativeEvent.isComposing) return
                if (event.key === "Escape") {
                  event.preventDefault()
                  cancelRename()
                }
              }}
              disabled={renaming}
              aria-label={tSession("renameTitle")}
            />
            <DialogFooter>
              <Button type="button" variant="outline" onClick={cancelRename} disabled={renaming}>
                {tCommon("cancel")}
              </Button>
              <Button type="submit" disabled={renaming || titleDraft.trim().length === 0}>
                {tCommon("save")}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </>
  )
}

type DashboardT = (key: string) => string

/** Second-line status: a small dot plus a short label, per the design's capsule rule. */
export function sessionStatusLine(status: string, unread: boolean, t: DashboardT): { label: string; dot: string } {
  switch (status) {
    case "running":
    case "pending":
    case "waiting":
      return { label: t(`sessionStatus.${status}`), dot: "bg-emerald-500" }
    case "stopping":
      return { label: t("sessionStatus.stopping"), dot: "bg-amber-500" }
    case "waiting_approval":
      return { label: t("sessionStatus.waitingApproval"), dot: "bg-amber-500" }
    case "limited":
      return { label: "限额等待", dot: "bg-amber-500" }
    case "blocked":
      return { label: t("sessionStatus.blocked"), dot: "bg-red-500" }
    case "error":
      return { label: t("sessionStatus.error"), dot: "bg-red-500" }
    default:
      return unread
        ? { label: t("sessionStatus.unread"), dot: "bg-blue-500" }
        : { label: t("sessionStatus.idle"), dot: "bg-muted-foreground/40" }
  }
}

/** "3 分钟前" style label; empty when the timestamp is missing or invalid. */
export function formatRelativeTime(iso: string | null, locale: string, now: number = Date.now()): string {
  if (!iso) return ""
  const then = Date.parse(iso)
  if (Number.isNaN(then)) return ""
  const seconds = Math.round((then - now) / 1000)
  const abs = Math.abs(seconds)
  const rtf = new Intl.RelativeTimeFormat(locale, { numeric: "auto" })
  if (abs < 60) return rtf.format(0, "second")
  if (abs < 3600) return rtf.format(Math.round(seconds / 60), "minute")
  if (abs < 86400) return rtf.format(Math.round(seconds / 3600), "hour")
  if (abs < 86400 * 30) return rtf.format(Math.round(seconds / 86400), "day")
  return new Date(then).toLocaleDateString(locale, { month: "numeric", day: "numeric" })
}
