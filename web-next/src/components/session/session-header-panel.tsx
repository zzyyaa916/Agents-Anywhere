"use client"

import * as React from "react"
import { X } from "lucide-react"

import { cn } from "@/lib/utils"

/**
 * Header-owned panel for the session controls. The content stays mounted while
 * closed (hidden) so the controls keep their loaded state and can be opened
 * without re-fetching; this replaces the old in-timeline accordions.
 *
 * `center` matches the design's dialog card; `right` matches its drawer. Both
 * sit above the right-side drawer layer (z-71) so confirmations stay visible.
 */
export function SessionHeaderPanel({
  open,
  onClose,
  title,
  side = "center",
  children,
}: {
  open: boolean
  onClose: () => void
  title: string
  side?: "center" | "right"
  children: React.ReactNode
}) {
  const panelRef = React.useRef<HTMLDivElement | null>(null)

  React.useEffect(() => {
    if (!open) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault()
        onClose()
      }
    }
    window.addEventListener("keydown", onKeyDown)
    const frame = window.requestAnimationFrame(() => {
      const focusable = panelRef.current?.querySelector<HTMLElement>(
        "button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex='-1'])",
      )
      focusable?.focus()
    })
    return () => {
      window.removeEventListener("keydown", onKeyDown)
      window.cancelAnimationFrame(frame)
    }
  }, [onClose, open])

  return (
    <div
      role="dialog"
      aria-modal={open || undefined}
      aria-label={title}
      aria-hidden={!open}
      inert={!open || undefined}
      className={cn(
        "fixed inset-0",
        side === "right" ? "z-[71]" : "z-[80]",
        open ? "flex" : "hidden",
        side === "right" ? "justify-end" : "items-center justify-center p-4",
      )}
    >
      <div
        aria-hidden="true"
        className={cn(
          "absolute inset-0",
          side === "right" ? "bg-[rgba(20,20,18,0.2)]" : "bg-[rgba(20,20,18,0.32)]",
        )}
        onClick={onClose}
      />
      <div
        ref={panelRef}
        className={cn(
          "relative flex min-h-0 flex-col overflow-hidden border-border bg-card text-card-foreground",
          side === "right"
            ? "h-full w-full max-w-[440px] border-l shadow-[-12px_0_40px_rgba(0,0,0,0.12)] max-[820px]:max-w-none"
            : "w-[420px] max-w-full rounded-[14px] border p-5 shadow-[0_20px_50px_rgba(0,0,0,0.2)]",
        )}
      >
        <div
          className={cn(
            "flex shrink-0 items-center gap-2.5",
            side === "right" ? "border-b border-border px-[18px] py-3.5" : "",
          )}
        >
          <span className="min-w-0 flex-1 truncate text-[15px] font-semibold">{title}</span>
          {side === "right" ? (
            <button
              type="button"
              aria-label="关闭"
              title="关闭"
              className="flex size-8 shrink-0 items-center justify-center rounded-lg text-muted-foreground hover:bg-secondary hover:text-foreground"
              onClick={onClose}
            >
              <X className="size-4" />
            </button>
          ) : null}
        </div>
        <div className={cn("min-h-0 flex-1 overflow-auto", side === "right" ? "px-[18px] py-4" : "mt-3")}>{children}</div>
      </div>
    </div>
  )
}
