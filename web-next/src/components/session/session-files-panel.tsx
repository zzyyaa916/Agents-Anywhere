"use client"

import { useFileAccessSessionId } from "@/features/files/file-access-session"
import { FileAccessGrants } from "@/components/panels/file-access-grants"
import * as React from "react"
import {
  ArrowLeft,
  File as FileIcon,
  Folder,
  Loader2,
  X,
} from "lucide-react"
import { toast } from "sonner"
import { useTranslations } from "next-intl"

import { useWorkspace } from "@/components/workspace-context"
import type { TimelineItem, FsEntry } from "@/features/dashboard/types"
import { dashboardApi } from "@/features/dashboard/api"
import {
  changedFileTag,
  collectSessionChangedFiles,
  diffPreviewLines,
  isImagePath,
  isMarkdownPath,
  textPreviewLines,
  type PreviewLine,
} from "@/components/session/session-files-model"
import { copyText } from "@/lib/clipboard"
import { downloadBlob } from "@/lib/download"
import { cn } from "@/lib/utils"

const PREVIEW_MAX_BYTES = 512 * 1024

type Selection =
  | { kind: "diff"; path: string }
  | { kind: "file"; path: string; name: string }
  | null

type FilePreviewState = {
  path: string
  text: string
  binary: boolean
  loading: boolean
  error: string
}

export function SessionFilesPanel({
  token,
  connectorId,
  connectorDeviceOs,
  root,
  items,
  turnInProgress = false,
  onClose,
}: {
  token: string
  connectorId: string
  connectorDeviceOs?: string | null
  root: string
  items: TimelineItem[]
  turnInProgress?: boolean
  onClose: () => void
}) {
  const fileSessionId = useFileAccessSessionId()
  const t = useTranslations("dashboard.session.filesPanel")
  const { appendPathToComposer } = useWorkspace()
  const isWindows = connectorDeviceOs === "windows"
  const [tab, setTab] = React.useState<"changes" | "all">("changes")
  const [selection, setSelection] = React.useState<Selection>(null)
  const changes = React.useMemo(
    () => collectSessionChangedFiles(items, {
      root,
      caseInsensitivePaths: isWindows,
      turnInProgress,
    }),
    [items, isWindows, root, turnInProgress],
  )

  const [dirs, setDirs] = React.useState<Map<string, FsEntry[]>>(() => new Map())
  const [expanded, setExpanded] = React.useState<Set<string>>(() => new Set())
  const [rootPath, setRootPath] = React.useState<string | null>(null)
  const [treeLoading, setTreeLoading] = React.useState(false)
  const [treeError, setTreeError] = React.useState("")
  const requested = React.useRef(new Set<string>())
  const generation = React.useRef(0)
  const [treeEpoch, setTreeEpoch] = React.useState(0)
  const [preview, setPreview] = React.useState<FilePreviewState | null>(null)

  const loadDir = React.useCallback(async (path: string) => {
    if (!token || !connectorId) return
    const requestGeneration = generation.current
    const key = path.trim() || "."
    if (requested.current.has(key)) return
    requested.current.add(key)
    setTreeLoading(true)
    setTreeError("")
    try {
      const response = await dashboardApi.connectorFsList(token, connectorId, { root, path: key }, fileSessionId)
      if (requestGeneration !== generation.current) return
      const resolved = response.result.path || key
      setDirs((current) => {
        const next = new Map(current)
        next.set(resolved, response.result.entries)
        if (resolved !== key) next.set(key, response.result.entries)
        return next
      })
      setRootPath((current) => current ?? resolved)
    } catch (error) {
      requested.current.delete(key)
      if (requestGeneration === generation.current) {
        setTreeError(error instanceof Error ? error.message : String(error))
      }
    } finally {
      if (requestGeneration === generation.current) setTreeLoading(false)
    }
  }, [connectorId, root, token, fileSessionId])

  React.useEffect(() => {
    if (tab !== "all" || rootPath !== null) return
    void loadDir(".")
  }, [loadDir, rootPath, tab, treeEpoch])

  React.useEffect(() => {
    if (selection?.kind !== "file") {
      setPreview(null)
      return
    }
    const target = selection
    let cancelled = false
    if (isImagePath(target.name)) {
      setPreview({ path: target.path, text: "", binary: true, loading: false, error: "" })
      return
    }
    setPreview({ path: target.path, text: "", binary: false, loading: true, error: "" })
    void dashboardApi
      .connectorFsReadText(token, connectorId, root, target.path, PREVIEW_MAX_BYTES, fileSessionId)
      .then((result) => {
        if (!cancelled) {
          setPreview({
            path: target.path,
            text: result.content,
            binary: result.binary,
            loading: false,
            error: "",
          })
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setPreview({
            path: target.path,
            text: "",
            binary: false,
            loading: false,
            error: error instanceof Error ? error.message : String(error),
          })
        }
      })
    return () => {
      cancelled = true
    }
  }, [connectorId, root, selection, token, fileSessionId])

  const selectedChange = selection?.kind === "diff"
    ? changes.find((file) => file.path === selection.path) ?? null
    : null
  const selectedName = selection?.kind === "file"
    ? selection.name
    : selectedChange?.displayPath.split("/").pop() ?? ""

  const toggleDir = (entry: FsEntry) => {
    setExpanded((current) => {
      const next = new Set(current)
      if (next.has(entry.path)) next.delete(entry.path)
      else next.add(entry.path)
      return next
    })
    if (!dirs.has(entry.path)) void loadDir(entry.path)
  }

  const relativePath = React.useCallback((path: string) => {
    const normalizedRoot = root.replaceAll("\\", "/").replace(/\/+$/, "")
    const normalizedPath = path.replaceAll("\\", "/")
    if (!normalizedRoot || normalizedRoot === ".") return normalizedPath
    if (normalizedPath === normalizedRoot) return normalizedPath
    const prefix = `${normalizedRoot}/`
    return normalizedPath.startsWith(prefix) ? normalizedPath.slice(prefix.length) : normalizedPath
  }, [root])

  const changedPaths = React.useMemo(() => {
    const set = new Set<string>()
    const normalize = (value: string) => {
      const path = value.replaceAll("\\", "/").replace(/\/+$/, "")
      return isWindows ? path.toLocaleLowerCase() : path
    }
    for (const file of changes) set.add(normalize(file.path))
    return set
  }, [changes, isWindows])

  const referencePath = selection?.kind === "file"
    ? relativePath(selection.path)
    : selectedChange?.displayPath ?? ""
  const copyContent = selection?.kind === "diff"
    ? selectedChange?.diff ?? ""
    : preview?.text ?? ""

  const copy = async () => {
    if (!copyContent) return
    try {
      await copyText(copyContent)
      toast.success(t("copied"))
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t("copyFailed"))
    }
  }

  const download = () => {
    if (!copyContent) return
    downloadBlob(new Blob([copyContent], { type: "text/plain;charset=utf-8" }), selectedName)
    toast.success(t("downloadStarted", { name: selectedName }))
  }

  const reference = () => {
    if (!referencePath) return
    if (!appendPathToComposer(referencePath)) {
      toast.error(t("referenceFailed"))
      return
    }
    toast.success(t("referenced"))
  }

  const openDiff = (path: string) => setSelection({ kind: "diff", path })
  const openFile = (entry: FsEntry) => setSelection({ kind: "file", path: entry.path, name: entry.name })

  const renderTree = (path: string, depth: number): React.ReactNode => {
    const entries = dirs.get(path)
    if (!entries) return null
    const sorted = entries.slice().sort((left, right) => {
      const leftDir = left.type === "directory"
      const rightDir = right.type === "directory"
      if (leftDir !== rightDir) return leftDir ? -1 : 1
      return left.name.localeCompare(right.name)
    })
    return sorted.map((entry) => {
      const directory = entry.type === "directory"
      const open = expanded.has(entry.path)
      const changed = !directory && changedPaths.has(
        isWindows ? entry.path.toLocaleLowerCase() : entry.path.replaceAll("\\", "/"),
      )
      return (
        <React.Fragment key={entry.path}>
          <button
            type="button"
            data-tree-entry={entry.path}
            className="flex min-h-8 w-full items-center gap-1.5 py-1 pr-3 text-left text-[13px] hover:bg-secondary"
            style={{ paddingLeft: 12 + depth * 14 }}
            onClick={() => (directory ? toggleDir(entry) : openFile(entry))}
          >
            <span className="w-2.5 shrink-0 text-[10px] text-[#a8a8a0]">{directory ? (open ? "▾" : "▸") : ""}</span>
            {directory
              ? <Folder className="size-[15px] shrink-0 text-muted-foreground" />
              : <FileIcon className="size-[15px] shrink-0 text-[#a8a8a0]" />}
            <span className="min-w-0 flex-1 truncate">{entry.name}</span>
            {changed ? <span className="w-4 shrink-0 text-center text-[10px] font-semibold text-[#d9930d]">M</span> : null}
          </button>
          {directory && open ? renderTree(entry.path, depth + 1) : null}
        </React.Fragment>
      )
    })
  }

  const previewLines: PreviewLine[] = selection?.kind === "diff"
    ? diffPreviewLines(selectedChange?.diff ?? "").filter((line) => line.kind !== "meta")
    : preview?.text
      ? textPreviewLines(preview.text)
      : []
  const showMarkdown = selection?.kind === "file" && preview && !preview.loading && !preview.error
    && !preview.binary && isMarkdownPath(selectedName)
  const showImage = selection?.kind === "file" && isImagePath(selectedName)

  return (
    <aside
      aria-label={t("label")}
      data-slot="session-files-panel"
      className="flex w-[380px] shrink-0 flex-col border-l border-border bg-card text-card-foreground max-[880px]:fixed max-[880px]:inset-x-0 max-[880px]:bottom-14 min-[821px]:bottom-0 max-[880px]:top-0 max-[880px]:z-[55] max-[880px]:w-auto max-[880px]:border-l-0 max-[880px]:shadow-[-12px_0_40px_rgba(0,0,0,0.12)]"
    >
      <div className="flex shrink-0 items-center gap-2 border-b border-border px-3 py-[9px]">
        <div className="inline-flex gap-0.5 rounded-[9px] bg-secondary p-[3px]">
          <button
            type="button"
            aria-pressed={tab === "changes"}
            className={cn(
              "rounded-[7px] px-3 py-1 text-[13px] text-muted-foreground",
              tab === "changes" && "bg-white font-semibold text-foreground shadow-[0_1px_2px_rgba(0,0,0,0.08)]",
            )}
            onClick={() => { setTab("changes"); setSelection(null) }}
          >
            {t("changes")} <span className="text-[#a8a8a0]">{changes.length || ""}</span>
          </button>
          <button
            type="button"
            aria-pressed={tab === "all"}
            className={cn(
              "rounded-[7px] px-3 py-1 text-[13px] text-muted-foreground",
              tab === "all" && "bg-white font-semibold text-foreground shadow-[0_1px_2px_rgba(0,0,0,0.08)]",
            )}
            onClick={() => { setTab("all"); setSelection(null) }}
          >
            {t("all")}
          </button>
        </div>
        <span className="flex-1" />
        <button
          type="button"
          aria-label={t("collapse")}
          title={t("collapse")}
          className="flex size-8 items-center justify-center rounded-lg text-muted-foreground hover:bg-secondary hover:text-foreground"
          onClick={onClose}
        >
          <X className="size-4" />
        </button>
      </div>

      {tab === "all" && !selection ? (
        <FileAccessGrants token={token ?? null} sessionId={fileSessionId} onChanged={() => {
          // Authorized roots changed: drop cached listings and reload from the root.
          generation.current += 1
          requested.current.clear()
          setDirs(new Map())
          setTreeLoading(false)
          setTreeError("")
          setRootPath(null)
          setTreeEpoch((value) => value + 1)
        }} />
      ) : null}

      <div className="min-h-0 flex-1 overflow-auto">
        {selection ? (
          <div className="flex min-h-full flex-col">
            <div className="sticky top-0 z-10 flex items-center gap-1.5 border-b border-border bg-card px-2.5 py-2 text-[13px]">
              <button
                type="button"
                aria-label={t("back")}
                title={t("back")}
                className="flex size-[26px] shrink-0 items-center justify-center rounded-md text-muted-foreground hover:bg-secondary hover:text-foreground"
                onClick={() => setSelection(null)}
              >
                <ArrowLeft className="size-[15px]" />
              </button>
              <span className="min-w-0 flex-1 truncate" title={selection.path}>
                <b className="font-semibold">{selectedName}</b>{" "}
                <span className="text-[#a8a8a0]">{selection.kind === "diff" ? "diff" : relativePath(selection.path)}</span>
              </span>
              <button
                type="button"
                disabled={!copyContent}
                className="inline-flex h-7 shrink-0 items-center rounded-lg border border-border px-2.5 text-xs hover:bg-secondary disabled:opacity-40"
                onClick={() => void copy()}
              >
                {t("copy")}
              </button>
              <button
                type="button"
                disabled={!copyContent}
                className="inline-flex h-7 shrink-0 items-center rounded-lg border border-border px-2.5 text-xs hover:bg-secondary disabled:opacity-40"
                onClick={download}
              >
                {t("download")}
              </button>
            </div>

            {selection.kind === "file" && preview?.loading ? (
              <div className="flex items-center justify-center py-16 text-muted-foreground">
                <Loader2 className="size-4 animate-spin" />
              </div>
            ) : selection.kind === "file" && preview?.error ? (
              <div className="px-4 py-10 text-center text-sm text-muted-foreground">{preview.error}</div>
            ) : showImage ? (
              <div className="m-4 flex h-[200px] items-center justify-center rounded-[10px] bg-gradient-to-br from-[#dfe7fb] to-[#f7e3d6] text-xs text-muted-foreground">
                {t("imagePreview", { name: selectedName })}
              </div>
            ) : showMarkdown ? (
              <MarkdownPreview text={preview?.text ?? ""} />
            ) : previewLines.length === 0 ? (
              <div className="px-4 py-10 text-center text-sm text-muted-foreground">
                {selection.kind === "diff" ? t("diffUnavailable") : t("emptyFile")}
              </div>
            ) : (
              <pre className="m-0 py-2 font-mono text-[12px] leading-[1.65]">
                {previewLines.map((line, index) => (
                  <span
                    key={`${index}:${line.text}`}
                    className={cn(
                      "block whitespace-pre pr-3",
                      line.kind === "add" && "bg-[#eaf6ef]",
                      line.kind === "del" && "bg-[#fdeeee]",
                    )}
                  >
                    <span className="inline-block w-9 shrink-0 select-none pr-2.5 text-right text-[#a8a8a0]">{index + 1}</span>
                    <span className={cn(
                      "min-w-0",
                      line.kind === "add" && "text-[#17794a]",
                      line.kind === "del" && "text-[#b42b2b]",
                    )}>
                      {line.kind === "add" ? "+" : line.kind === "del" ? "-" : ""}
                      {line.text || " "}
                    </span>
                  </span>
                ))}
              </pre>
            )}

            <div className="border-t border-border p-2.5">
              <button
                type="button"
                className="inline-flex h-7 items-center rounded-lg border border-border px-2.5 text-xs hover:bg-secondary"
                onClick={reference}
              >
                {t("reference")}
              </button>
            </div>
          </div>
        ) : tab === "changes" ? (
          changes.length === 0 ? (
            <div className="px-4 py-16 text-center text-xs text-muted-foreground">{t("noChanges")}</div>
          ) : (
            <>
              <div className="px-3 pb-1 pt-2.5 text-xs text-[#a8a8a0]">
                {t("changedHint", { count: changes.length })}
              </div>
              {changes.map((file) => (
                <button
                  key={file.path}
                  type="button"
                  data-change-entry={file.path}
                  className="flex min-h-8 w-full items-center gap-2 px-3 py-1.5 text-left text-[13px] hover:bg-secondary"
                  onClick={() => openDiff(file.path)}
                >
                  <span
                    className={cn(
                      "w-4 shrink-0 text-center text-[10px] font-semibold",
                      file.action === "add" && "text-[#1f9d55]",
                      file.action === "delete" && "text-[#d93b3b]",
                      file.action === "modify" && "text-[#d9930d]",
                    )}
                  >
                    {changedFileTag(file.action)}
                  </span>
                  <span className="min-w-0 flex-1 truncate">
                    {file.name}{" "}
                    {file.dir ? <span className="text-xs text-[#a8a8a0]">{file.dir}</span> : null}
                  </span>
                  <span className="shrink-0 text-xs tabular-nums text-[#17794a]">+{file.additions}</span>
                  <span className="shrink-0 text-xs tabular-nums text-[#b42b2b]">−{file.deletions}</span>
                </button>
              ))}
            </>
          )
        ) : (
          <>
            <div className="truncate px-3 pb-1 pt-2.5 text-xs text-[#a8a8a0]" title={rootPath ?? root}>
              {rootPath ?? root}
            </div>
            {treeError ? (
              <div role="status" className="px-4 py-10 text-center text-sm text-muted-foreground">{treeError}</div>
            ) : rootPath === null ? (
              <div className="flex items-center justify-center py-16 text-muted-foreground">
                <Loader2 className="size-4 animate-spin" />
              </div>
            ) : (
              <div className="pb-3" role="tree" aria-label={t("fileTree")}>{renderTree(rootPath, 0)}</div>
            )}
            {treeLoading ? <div className="px-3 pb-2 text-xs text-[#a8a8a0]">{t("loadingFolder")}</div> : null}
          </>
        )}
      </div>
    </aside>
  )
}

function MarkdownPreview({ text }: { text: string }) {
  return (
    <div className="mdv px-4 py-3 text-[14px]">
      {text.split("\n").map((line, index) => {
        if (line.startsWith("## ")) {
          return <h2 key={index} className="mb-1.5 mt-3 text-[14px] font-semibold first:mt-0">{line.slice(3)}</h2>
        }
        if (line.startsWith("# ")) {
          return <h1 key={index} className="mb-2 text-[16px] font-semibold first:mt-0">{line.slice(2)}</h1>
        }
        if (!line.trim()) return null
        return <p key={index} className="mb-1.5">{line}</p>
      })}
    </div>
  )
}
