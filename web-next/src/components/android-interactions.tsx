"use client"

import * as React from "react"
import { toast } from "sonner"

interface DocumentPort {
  postMessage(data: string): void
  onmessage: ((event: MessageEvent<string>) => void) | null
}
declare global {
  interface Window {
    aaClientMenu?: { postMessage(data: string): void }
    aaDocument?: DocumentPort
    aaBack?: () => boolean
  }
}

// The Android document picker owns the destination. Send one bounded chunk at
// a time, only after the user picks a URI and the previous write completes.
function exportDocument(event: Event) {
  const { blob, filename } = (event as CustomEvent<{ blob: Blob; filename: string }>).detail
  const port = window.aaDocument
  event.preventDefault()
  if (!port) { toast.error("当前系统 WebView 不支持保存，请更新系统 WebView"); return }
  if (port.onmessage) { toast.info("请先完成上一次保存"); return }
  let offset = 0
  port.onmessage = async ({ data }) => {
    if (data !== "ready") {
      port.onmessage = null
      if (data === "saved") toast.success("已保存")
      if (data === "error") toast.error("文件保存失败")
      return
    }
    if (offset === blob.size) { port.postMessage("finish"); return }
    try {
      const bytes = new Uint8Array(await blob.slice(offset, offset + 48 * 1024).arrayBuffer())
      offset += bytes.length
      port.postMessage("chunk:" + btoa(String.fromCharCode(...bytes)))
    } catch { port.postMessage("abort") }
  }
  port.postMessage("save:" + (filename || "download").slice(0, 160))
}

const query = (slot: string) => document.querySelector<HTMLElement>(`[data-slot="${slot}"]`)
export function handleBack() {
  if (query("section-menu")) {
    query("mobile-nav")?.querySelector<HTMLButtonElement>("button[aria-expanded=true]")?.click()
    return true
  }
  // Header panels stay mounted between uses. Only the top visible overlay
  // owns Back. A closed review panel must not swallow navigation forever.
  const modal = Array.from(document.querySelectorAll<HTMLElement>(
    '[role=dialog], [role=alertdialog], [role=menu], [data-slot=popover-content], [role=listbox]',
  )).reverse().find(element => !element.closest('[inert],[aria-hidden=true]') && element.getClientRects().length)
  if (modal) {
    const close = modal.querySelector<HTMLElement>('[data-slot=board-detail-close],[data-slot=task-dialog-cancel],[data-slot=session-dialog-cancel],[data-slot=dialog-close],[aria-label="关闭"]')
    if (close) close.click()
    else (document.activeElement || document).dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", code: "Escape", bubbles: true, cancelable: true }))
    return true
  }
  const prev = query("creation-actions")?.querySelector<HTMLButtonElement>("button")
  if (prev && !prev.disabled) { prev.click(); return true }
  const files = document.querySelector<HTMLButtonElement>('[data-slot=session-files-toggle][aria-pressed=true]')
  if (files) { files.click(); return true }
  const button = query("team-group-back") ?? query("session-back")
  if (button && button.getClientRects().length) { button.click(); return true }
  if (query("session-home") && window.aaClientMenu) {
    window.aaClientMenu.postMessage("menu")
    return true
  }
  return false
}

export function AndroidInteractions() {
  React.useEffect(() => {
    window.aaBack = handleBack
    window.addEventListener("aa-save", exportDocument)
    const keepFocusVisible = () => {
      const input = document.activeElement
      if (input instanceof HTMLElement && input.matches('input, textarea, [contenteditable=true]')) {
        requestAnimationFrame(() => input.scrollIntoView({ block: "nearest", inline: "nearest" }))
      }
    }
    window.addEventListener("resize", keepFocusVisible)
    return () => {
      delete window.aaBack
      window.removeEventListener("aa-save", exportDocument)
      window.removeEventListener("resize", keepFocusVisible)
    }
  }, [])
  return null
}
