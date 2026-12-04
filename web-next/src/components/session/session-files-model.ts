import type { TimelineItem } from "@/features/dashboard/types"
import {
  buildTurnReviewDisplay,
  type ReviewFileAction,
} from "@/components/session/session-review-model"

/**
 * One changed file across a session, flattened from the per-turn review
 * projection. `path` is canonical (absolute when the session root is absolute),
 * `displayPath` is relative to the session root.
 */
export type SessionChangedFile = {
  path: string
  displayPath: string
  name: string
  dir: string
  action: ReviewFileAction
  additions: number
  deletions: number
  /** Latest diff seen for this file; empty when the runtime reported only a path. */
  diff: string
  orderSeq: number
}

type CollectOptions = {
  root?: string | null
  caseInsensitivePaths?: boolean
  turnInProgress?: boolean
}

/**
 * Session-wide changed-file list for the files panel. Per-turn reviews are
 * merged by path: counts add up, a file added and later deleted disappears, and
 * the newest diff wins. Ordered by first appearance.
 */
export function collectSessionChangedFiles(
  items: TimelineItem[],
  options: CollectOptions = {},
): SessionChangedFile[] {
  const display = buildTurnReviewDisplay(items, {
    root: options.root ?? null,
    caseInsensitivePaths: options.caseInsensitivePaths ?? false,
    turnInProgress: options.turnInProgress ?? false,
  })
  const reviews = [
    display.activeReview,
    ...display.completedTurns.map((turn) => turn.review),
  ].filter((review): review is NonNullable<typeof review> => review !== null)

  const merged = new Map<string, SessionChangedFile>()
  for (const review of reviews) {
    for (const file of review.files) {
      const key = options.caseInsensitivePaths ? file.path.toLocaleLowerCase() : file.path
      const diff = file.diffs.at(-1)?.diff ?? ""
      const existing = merged.get(key)
      if (!existing) {
        merged.set(key, {
          path: file.path,
          displayPath: file.displayPath,
          name: file.name,
          dir: directoryOf(file.displayPath, file.name),
          action: file.action,
          additions: file.additions,
          deletions: file.deletions,
          diff,
          orderSeq: file.firstOrderSeq,
        })
        continue
      }
      if (existing.action === "add" && file.action === "delete") {
        merged.delete(key)
        continue
      }
      existing.action = mergedAction(existing.action, file.action)
      existing.additions += file.additions
      existing.deletions += file.deletions
      if (diff) existing.diff = diff
      existing.orderSeq = Math.min(existing.orderSeq, file.firstOrderSeq)
    }
  }

  return [...merged.values()].sort(
    (left, right) => left.orderSeq - right.orderSeq || left.displayPath.localeCompare(right.displayPath),
  )
}

function mergedAction(current: ReviewFileAction, next: ReviewFileAction): ReviewFileAction {
  if (current === "add") return "add"
  if (current === "delete") return next === "add" ? "modify" : "delete"
  return next === "delete" ? "delete" : "modify"
}

function directoryOf(displayPath: string, name: string): string {
  if (displayPath === name) return ""
  return displayPath.slice(0, Math.max(0, displayPath.length - name.length)).replace(/[\\/]+$/, "")
}

/** The one-letter status tag used by the changed-files list and the file tree. */
export function changedFileTag(action: ReviewFileAction): "A" | "M" | "D" {
  if (action === "add") return "A"
  if (action === "delete") return "D"
  return "M"
}

export type PreviewLineKind = "add" | "del" | "context" | "meta"

export type PreviewLine = {
  kind: PreviewLineKind
  /** Old line number for deletions, new line number for adds/context, null for headers. */
  number: number | null
  text: string
}

const HUNK_HEADER = /^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@/

const DIFF_META_PREFIXES = [
  "diff --git",
  "index ",
  "--- ",
  "+++ ",
  "new file mode",
  "deleted file mode",
  "old mode",
  "new mode",
  "similarity index",
  "dissimilarity index",
  "rename from",
  "rename to",
  "Binary files",
]

/**
 * Split a unified diff into renderable lines with real line numbers. Header
 * lines carry no number; context and additions use the new-file number,
 * deletions the old-file number.
 */
export function diffPreviewLines(diff: string): PreviewLine[] {
  if (!diff) return []
  const lines = diff.replaceAll("\r\n", "\n").split("\n")
  if (lines.at(-1) === "") lines.pop()

  let oldLine = 0
  let newLine = 0
  const out: PreviewLine[] = []
  for (const line of lines) {
    if (DIFF_META_PREFIXES.some((prefix) => line.startsWith(prefix))) {
      out.push({ kind: "meta", number: null, text: line })
      continue
    }
    const hunk = HUNK_HEADER.exec(line)
    if (hunk) {
      oldLine = Number(hunk[1])
      newLine = Number(hunk[3])
      out.push({ kind: "meta", number: null, text: line })
      continue
    }
    if (line.startsWith("\\")) {
      out.push({ kind: "meta", number: null, text: line })
      continue
    }
    if (line.startsWith("+")) {
      out.push({ kind: "add", number: newLine || null, text: line.slice(1) })
      newLine += 1
      continue
    }
    if (line.startsWith("-")) {
      out.push({ kind: "del", number: oldLine || null, text: line.slice(1) })
      oldLine += 1
      continue
    }
    out.push({
      kind: "context",
      number: newLine || null,
      text: line.startsWith(" ") ? line.slice(1) : line,
    })
    oldLine += 1
    newLine += 1
  }
  return out
}

/** Plain file contents as numbered preview lines. */
export function textPreviewLines(text: string): PreviewLine[] {
  if (!text) return []
  const lines = text.replaceAll("\r\n", "\n").split("\n")
  if (lines.at(-1) === "") lines.pop()
  return lines.map((line, index) => ({ kind: "context", number: index + 1, text: line }))
}

const IMAGE_EXTENSIONS = new Set(["png", "jpg", "jpeg", "gif", "webp", "svg", "bmp", "ico"])

export function isImagePath(name: string): boolean {
  const extension = name.split(".").pop()?.toLocaleLowerCase() ?? ""
  return IMAGE_EXTENSIONS.has(extension)
}

export function isMarkdownPath(name: string): boolean {
  const extension = name.split(".").pop()?.toLocaleLowerCase() ?? ""
  return extension === "md" || extension === "markdown"
}
