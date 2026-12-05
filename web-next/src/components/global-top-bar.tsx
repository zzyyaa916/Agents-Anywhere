"use client"

import * as React from "react"
import { useTranslations } from "next-intl"

import { useAuth } from "@/components/auth/auth-context"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { useWorkspace, type AppPage } from "@/components/workspace-context"
import { apiClient } from "@/lib/api"
import { collectPendingItems, type PendingBoard, type PendingItem } from "@/components/pending-items"
import { cn } from "@/lib/utils"

const PAGE_LABEL: Record<AppPage, string> = {
  home: "chat",
  new: "chat",
  session: "chat",
  board: "board",
  tasks: "tasks",
  joint: "team",
  team: "team",
  usage: "usage",
  devices: "devices",
  device: "devices",
  settings: "settings",
  admin: "settings",
  "tokens-anywhere": "settings",
  "mobile-connections": "settings",
}

const DOT_CLASS: Record<PendingItem["kind"], string> = {
  "session-fuse": "bg-[#d93b3b]",
  "session-review": "bg-[#d9930d]",
  "session-approval": "bg-[#d9930d]",
  "group-fuse": "bg-[#d93b3b]",
}

function itemLabel(
  item: PendingItem,
  t: (key: "fuse" | "review" | "groupFuse", values: { title: string }) => string,
) {
  if (item.kind === "session-fuse") return t("fuse", { title: item.title })
  if (item.kind === "group-fuse") return t("groupFuse", { title: item.title })
  return t("review", { title: item.title })
}

/**
 * The frozen design's global top bar: only the current page name on the left
 * and the 待拍板 pill on the right. It spans the whole main area, including the
 * 288px session list, and never shows a server name or version.
 */
export function GlobalTopBar() {
  const { page, sessions, openSession, navigate } = useWorkspace()
  const { session: authSession } = useAuth()
  const tNav = useTranslations("nav")
  const t = useTranslations("dashboard.globalBar")
  const token = authSession?.accessToken ?? null
  const [board, setBoard] = React.useState<PendingBoard | null>(null)
  const [open, setOpen] = React.useState(false)
  const pageLabel = React.useMemo(() => tNav(PAGE_LABEL[page] ?? "chat"), [page, tNav])
  const pending = React.useMemo(() => collectPendingItems(sessions, board), [board, sessions])

  const readBoard = React.useCallback(() => {
    if (!token) return
    void apiClient
      .get<PendingBoard>("/task-groups/board", { token })
      .then((result) => setBoard(result))
      .catch(() => setBoard(null))
  }, [token])

  React.useEffect(() => {
    readBoard()
  }, [readBoard])

  const handleOpenChange = (next: boolean) => {
    setOpen(next)
    if (next) readBoard()
  }

  const openItem = (item: PendingItem) => {
    setOpen(false)
    if (item.sessionId) openSession(item.sessionId)
    else if (item.groupId) navigate("joint", item.groupId)
  }

  return (
    <header
      data-slot="global-top-bar"
      className="flex h-[50px] shrink-0 items-center gap-2.5 border-b border-border bg-card px-[18px] max-[820px]:px-3"
    >
      <span data-slot="global-page-name" className="text-[15px] font-semibold">
        {pageLabel}
      </span>
      <span className="flex-1" />

      <Popover open={open} onOpenChange={handleOpenChange}>
        <PopoverTrigger asChild>
          <button
            type="button"
            data-slot="pending-pill"
            className="inline-flex h-[30px] shrink-0 items-center gap-[7px] rounded-full border border-[#d6d6cf] bg-card px-3 text-[13px] hover:bg-secondary"
          >
            <span aria-hidden="true" className="size-[7px] shrink-0 rounded-full bg-[#d93b3b]" />
            {t("pending")}
            {pending.length > 0 ? (
              <span
                data-slot="pending-count"
                className="inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-[#d93b3b] px-[5px] text-[11px] leading-none text-white"
              >
                {pending.length}
              </span>
            ) : null}
          </button>
        </PopoverTrigger>
        <PopoverContent
          align="end"
          sideOffset={6}
          collisionPadding={8}
          className="w-[300px] max-w-[calc(100vw-16px)] rounded-xl border border-border bg-popover p-1.5 shadow-[0_12px_36px_rgba(0,0,0,0.14)]"
        >
          {pending.length === 0 ? (
            <p className="px-2.5 py-2 text-xs text-muted-foreground">{t("empty")}</p>
          ) : (
            <div className="flex max-h-[320px] flex-col gap-0.5 overflow-y-auto" role="list">
              {pending.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  role="listitem"
                  data-slot="pending-item"
                  data-pending-kind={item.kind}
                  className="flex min-h-[34px] w-full items-center gap-2.5 rounded-lg px-2.5 py-1 text-left text-[13px] hover:bg-secondary"
                  onClick={() => openItem(item)}
                >
                  <span aria-hidden="true" className={cn("size-[7px] shrink-0 rounded-full", DOT_CLASS[item.kind])} />
                  <span className="min-w-0 truncate">{itemLabel(item, t)}</span>
                </button>
              ))}
            </div>
          )}
        </PopoverContent>
      </Popover>
    </header>
  )
}
