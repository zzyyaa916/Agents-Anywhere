"use client"
import * as React from "react"
import { useWorkspace } from "@/components/workspace-context"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"

export function PageTopbar({ title }: { title: string }) {
  const { sessions, openSession } = useWorkspace()
  const pending = sessions.filter(
    (session) =>
      session.status === "waiting_approval" ||
      session.reviewState === "decision_required" ||
      session.reviewState === "pending_review" ||
      session.quotaLimit?.state === "limited",
  )
  const [open, setOpen] = React.useState(false)
  return (
    <header className="flex h-[50px] shrink-0 items-center gap-2.5 border-b bg-card px-[18px]">
      <span className="text-[15px] font-semibold">{title}</span>
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger className="ml-auto inline-flex h-[30px] items-center gap-[7px] rounded-full border px-3 text-[13px]">
          待拍板
          {pending.length ? (
            <span className="inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-[#d93b3b] px-[5px] text-[11px] text-white">
              {pending.length}
            </span>
          ) : null}
        </PopoverTrigger>
        <PopoverContent align="end" className="max-h-80 w-72 overflow-auto p-1 text-xs">
          {pending.length ? (
            pending.map((session) => (
              <button
                key={session.id}
                className="block w-full truncate rounded-md px-3 py-2 text-left hover:bg-muted"
                onClick={() => {
                  openSession(session.id)
                  setOpen(false)
                }}
              >
                {session.title || "会话"}
              </button>
            ))
          ) : (
            <p className="px-3 py-2 text-muted-foreground">暂无待拍板事项</p>
          )}
        </PopoverContent>
      </Popover>
    </header>
  )
}
