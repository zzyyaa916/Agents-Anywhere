"use client"
import * as React from "react"
import { Dialog } from "radix-ui"
import { X } from "lucide-react"

/** Frozen design: overlay 70, drawer 71; confirmations remain above both. */
export function DesignDrawer({
  open,
  onOpenChange,
  title,
  children,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  children: React.ReactNode
}) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-[70] bg-black/20" />
        <Dialog.Content
          aria-describedby={undefined}
          className="block5-drawer fixed inset-y-0 right-0 z-[71] flex w-[440px] max-w-full flex-col bg-card text-sm shadow-[-12px_0_40px_rgba(0,0,0,.12)] outline-none"
        >
          <div className="flex items-center gap-2.5 border-b px-[18px] py-3.5">
            <Dialog.Title className="min-w-0 flex-1 truncate text-[15px] font-semibold">
              {title}
            </Dialog.Title>
            <Dialog.Close
              aria-label="关闭"
              className="flex size-7 items-center justify-center rounded-md hover:bg-muted"
            >
              <X className="size-[18px]" />
            </Dialog.Close>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto px-[18px] py-4">{children}</div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
