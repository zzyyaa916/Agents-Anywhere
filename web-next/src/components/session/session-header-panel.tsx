"use client"

import * as React from "react"
import { X } from "lucide-react"

import { cn } from "@/lib/utils"

/**
 * Header-owned panel for the session controls. The content stays mounted while
 * closed (hidden) so the controls keep their loaded state and can be opened
 * without re-fetching; this replaces the old in-timeline accordions.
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
        "fixed inset-0 z-50",
        open ? "flex" : "hidden",
        side === "right" ? "justify-end" : "items-center justify-center p-4",
      )}
    >
      <div
        aria-hidden="true"
        className="absolute inset-0 bg-black/25"
        onClick={onClose}
      />
      <div
        ref={panelRef}
        className={cn(
          "relative flex min-h-0 flex-col overflow-hidden border-border bg-card text-card-foreground shadow-xl",
          side === "right"
            ? "h-full w-full max-w-[440px] border-l max-[820px]:max-w-none"
            : "max-h-[82vh] w-full max-w-[520px] rounded-2xl border",
        )}
      >
        <div className="flex h-12 shrink-0 items-center gap-2 border-b border-border px-4">
          <span className="min-w-0 truncate text-[15px] font-semibold">{title}</span>
          <span className="flex-1" />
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
        <div className="min-h-0 flex-1 overflow-auto p-4">{children}</div>
      </div>
    </div>
  )
}
