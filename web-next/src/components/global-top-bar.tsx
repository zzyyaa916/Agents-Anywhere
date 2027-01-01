"use client"

import * as React from "react"
import { useTranslations } from "next-intl"

import { ChevronRight } from "lucide-react"
import { AiMark } from "@/components/ai-mark"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { useWorkspace, type AppPage } from "@/components/workspace-context"
import { useLiveBoard } from "@/features/board/live-board"
import { boardCardKey, runtimeDisplayLabel, runtimeTypeFor } from "@/features/board/model"
import { collectPendingItems, decisionReason, decisionTarget } from "@/components/pending-items"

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

export function GlobalTopBar() {
  const { page, runtimes, openSession, navigate } = useWorkspace()
  const tNav = useTranslations("nav")
  const t = useTranslations("dashboard.globalBar")
  const common = useTranslations("common")
  const { board, error, loading, refresh } = useLiveBoard()
  const [open, setOpen] = React.useState(false)
  const pageLabel = tNav(PAGE_LABEL[page] ?? "chat")
  const pending = React.useMemo(() => collectPendingItems(board), [board])
  const runtimeTypes = React.useMemo(
    () => new Map(runtimes.map(r => [r.runtimeId, r.runtimeType])), [runtimes],
  )

  const handleOpenChange = (next: boolean) => {
    setOpen(next)
    if (next) refresh()
  }

  return (
    <header
      data-slot="global-top-bar"
      className="flex h-[50px] shrink-0 items-center gap-2.5 border-b border-border bg-card px-[18px] max-[820px]:px-3"
    >
      <h1 data-slot="global-page-name" className="text-[15px] font-semibold">
        {pageLabel}
      </h1>
      <span className="flex-1" />

      <Popover open={open} onOpenChange={handleOpenChange}>
        <PopoverTrigger asChild>
          <button
            type="button"
            data-slot="pending-pill"
            className="inline-flex h-[30px] shrink-0 items-center gap-[7px] rounded-full border border-[#d6d6cf] bg-card px-3 text-[13px] cursor-pointer hover:bg-secondary data-[state=open]:bg-secondary"
          >
            {t("pending")}
            {pending.length > 0 ? (
              <span
                data-slot="pending-count" aria-live="polite"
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
          aria-label={t("pending")}
          className="w-[376px] max-w-[calc(100vw-16px)] max-h-[var(--radix-popover-content-available-height)] gap-0 overflow-hidden rounded-2xl border border-border bg-popover p-0 shadow-[0_12px_36px_rgba(0,0,0,0.12)]"
        >
          <div className="flex items-center gap-2 border-b border-border px-4 py-3 text-sm font-semibold">
            {t("heading")}
            {pending.length > 0 && <span className="text-xs font-normal text-muted-foreground">{pending.length}</span>}
          </div>
          {error && (
            <div role="status" className="flex items-center justify-between px-4 py-2 text-xs text-muted-foreground">
              {t("unavailable")}
              <button type="button" onClick={refresh} className="underline">{common("retry")}</button>
            </div>
          )}
          {!pending.length && !error && (
            <p className="px-4 py-6 text-center text-sm text-muted-foreground">{loading ? common("loading") : t("empty")}</p>
          )}
          {pending.length > 0 && (
            <ul className="min-h-0 max-h-[min(430px,65dvh)] divide-y divide-border overflow-y-auto overscroll-contain p-1.5">
              {pending.map(card => {
                const id = card.runtimes[0] ?? null
                const reason = decisionReason(card)
                const name = card.kind === "groups" ? t("group") : runtimeDisplayLabel(id, runtimeTypes)
                return (
                  <li key={boardCardKey(card)}>
                    <button
                      type="button"
                      data-slot="pending-item"
                      data-card-id={card.id}
                      className="group flex w-full cursor-pointer items-center gap-2.5 rounded-xl px-2.5 py-3 text-left hover:bg-secondary focus-visible:bg-secondary focus-visible:outline-none"
                      onClick={() => {
                        const target = decisionTarget(card)
                        setOpen(false)
                        if (target.page === "session") openSession(target.id)
                        else navigate("team", target.id)
                      }}
                    >
                      <span className="inline-flex shrink-0 items-center">
                        {(card.runtimes.length ? card.runtimes.slice(0, 2) : [null]).map((rid, i) => (
                          <AiMark key={i} runtimeId={rid} runtimeType={rid ? runtimeTypeFor(rid, runtimeTypes) : null}
                            size={24} className={i ? "-ml-2 ring-2 ring-popover" : ""} />
                        ))}
                      </span>
                      <span className="flex min-w-0 flex-1 flex-col gap-1.5">
                        <span title={card.title} className="truncate text-[14px] font-medium">{card.title || card.id}</span>
                        <span className="flex min-w-0 items-center gap-2 text-xs">
                          <span className="truncate text-muted-foreground">{[name, card.project].filter(Boolean).join(" · ")}</span>
                          <span className="ml-auto shrink-0 rounded-md bg-[#fdf0ee] px-1.5 py-0.5 text-[11px] text-[#b33229]">{t(reason)}</span>
                        </span>
                      </span>
                      <ChevronRight aria-hidden className="size-4 shrink-0 text-muted-foreground group-hover:text-foreground" />
                    </button>
                  </li>
                )
              })}
            </ul>
          )}
        </PopoverContent>
      </Popover>
    </header>
  )
}
