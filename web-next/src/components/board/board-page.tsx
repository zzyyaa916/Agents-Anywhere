"use client"

import * as React from "react"
import { X } from "lucide-react"
import { useLocale, useTranslations } from "next-intl"
import { toast } from "sonner"

import { AiMark } from "@/components/ai-mark"
import { useAuth } from "@/components/auth/auth-context"
import { useWorkspace } from "@/components/workspace-context"
import {
  BOARD_COLUMNS,
  BOARD_FILTERS,
  BOARD_PHASE_OPTIONS,
  boardCardCanApprove,
  boardCardColumn,
  boardCardKey,
  boardColumnForState,
  boardPhaseEditable,
  filterBoardCards,
  flattenBoard,
  groupBoardCards,
  isBoardFuse,
  runtimeDisplayLabel,
  runtimeTypeFor,
  type BoardApiResponse,
  type BoardCard,
  type BoardColumnKey,
  type BoardFilter,
} from "@/features/board/model"
import { taskGroupsApi, type CandidateDiff } from "@/features/task-groups/api"
import { apiClient } from "@/lib/api"

function errorText(cause: unknown): string {
  return cause instanceof Error ? cause.message : String(cause)
}

function formatMoment(iso: string | null, locale: string): string {
  if (!iso) return ""
  const date = new Date(iso)
  if (!Number.isFinite(date.getTime())) return iso
  return new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short" }).format(date)
}

function boardCardLabel(
  card: BoardCard,
  runtimeTypes: ReadonlyMap<string, string>,
): string {
  const names = card.runtimes
    .map((runtimeId) => runtimeDisplayLabel(runtimeId, runtimeTypes))
    .filter(Boolean)
  return names.join("、")
}

function BoardCardView({
  card,
  runtimeTypes,
  onDragStart,
  onDragEnd,
  onClick,
}: {
  card: BoardCard
  runtimeTypes: ReadonlyMap<string, string>
  onDragStart: (event: React.DragEvent<HTMLButtonElement>, card: BoardCard) => void
  onDragEnd: () => void
  onClick: (card: BoardCard) => void
}) {
  const t = useTranslations("board")
  const runtimes = card.runtimes.length > 0 ? card.runtimes : [null]
  const visible = runtimes.slice(0, 3)
  const label = boardCardLabel(card, runtimeTypes)
  const fuse = isBoardFuse(card.state)
  return (
    <button
      type="button"
      draggable
      data-slot="board-card"
      data-card-id={card.id}
      data-card-kind={card.kind}
      data-card-state={card.state}
      onDragStart={(event) => onDragStart(event, card)}
      onDragEnd={onDragEnd}
      onClick={() => onClick(card)}
      className="mb-2 block w-full cursor-grab rounded-[10px] border border-[#e6e6e1] bg-white p-[10px_11px] text-left hover:border-[#d6d6cf] active:cursor-grabbing"
      title={card.title}
    >
      <div className="mb-1.5 line-clamp-2 text-[13px] font-medium leading-[1.45] text-[#1c1c1a]">{card.title}</div>
      <div className="flex items-center gap-1.5 text-[12px] text-[#85857e]">
        <span className="inline-flex shrink-0 items-center">
          {visible.map((runtimeId, index) => (
            <AiMark
              key={`${runtimeId ?? "unknown"}-${index}`}
              runtimeId={runtimeId}
              runtimeType={runtimeId ? runtimeTypeFor(runtimeId, runtimeTypes) : null}
              size={18}
              className={index === 0 ? "" : "-ml-[5px] ring-2 ring-white"}
            />
          ))}
        </span>
        <span className="min-w-0 truncate">{label || t("card.unknownAi")}</span>
        <span className="flex-1" />
        {fuse ? (
          <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-[#fdeeee] px-[7px] py-0.5 text-[12px] leading-[18px] text-[#b42b2b]">
            <span className="size-[7px] rounded-full bg-[#d93b3b]" aria-hidden="true" />
            {t("card.fuse")}
          </span>
        ) : (
          <span className="max-w-[52%] shrink-0 truncate text-[12px] text-[#a8a8a0]">
            {card.project || t("card.noProject")}
          </span>
        )}
      </div>
    </button>
  )
}

function DiffPreview({
  card,
  token,
}: {
  card: BoardCard
  token: string
}) {
  const t = useTranslations("board")
  const [diff, setDiff] = React.useState<CandidateDiff | null>(null)
  const [state, setState] = React.useState<"loading" | "ready" | "unavailable">("loading")

  React.useEffect(() => {
    if (card.kind !== "groups") {
      setState("unavailable")
      return
    }
    let cancelled = false
    setState("loading")
    setDiff(null)
    void (async () => {
      try {
        const group = await taskGroupsApi.get(token, card.id)
        const slot = group.candidates.findIndex((candidate) => Boolean(candidate.sessionId))
        if (slot < 0) {
          if (!cancelled) setState("unavailable")
          return
        }
        const result = await taskGroupsApi.diff(token, card.id, slot)
        if (!cancelled) {
          setDiff(result)
          setState("ready")
        }
      } catch {
        if (!cancelled) setState("unavailable")
      }
    })()
    return () => {
      cancelled = true
    }
  }, [card.id, card.kind, token])

  return (
    <div data-slot="board-detail-diff">
      <div className="mb-1.5 text-[12px] text-[#85857e]">{t("detail.recentDiff")}</div>
      {state === "loading" ? (
        <p className="text-[12px] text-[#a8a8a0]">{t("detail.diffLoading")}</p>
      ) : state === "unavailable" ? (
        <p className="rounded-lg border border-[#e6e6e1] bg-[#f7f7f5] px-3 py-2 text-[12px] text-[#85857e]">
          {card.kind === "groups" ? t("detail.noDiff") : t("detail.diffSessionHint")}
        </p>
      ) : diff ? (
        <>
          {diff.stat ? (
            <p className="mb-1.5 truncate font-mono text-[11px] text-[#85857e]" title={diff.stat}>{diff.stat}</p>
          ) : null}
          <pre
            data-slot="board-detail-diff-body"
            className="max-h-[280px] overflow-auto rounded-lg border border-[#e6e6e1] bg-[#fafaf8] py-2 text-[12px] leading-[1.55]"
          >
            {diff.diff.split("\n").map((line, index) => {
              const add = line.startsWith("+") && !line.startsWith("+++")
              const remove = line.startsWith("-") && !line.startsWith("---")
              return (
                <span
                  key={index}
                  className={
                    add ? "block bg-[#eaf6ef] px-2.5 text-[#17794a]"
                    : remove ? "block bg-[#fdeeee] px-2.5 text-[#b42b2b]"
                    : "block px-2.5 text-[#55554e]"
                  }
                >
                  {line || " "}
                </span>
              )
            })}
          </pre>
        </>
      ) : (
        <p className="text-[12px] text-[#a8a8a0]">{t("detail.noDiff")}</p>
      )}
    </div>
  )
}

function BoardDetail({
  card,
  token,
  locale,
  runtimeTypes,
  runtimeNames,
  onClose,
  onOpenSession,
  onPhaseChange,
}: {
  card: BoardCard
  token: string
  locale: string
  runtimeTypes: ReadonlyMap<string, string>
  runtimeNames: ReadonlyMap<string, string>
  onClose: () => void
  onOpenSession: (sessionId: string) => void
  onPhaseChange: (card: BoardCard, phase: BoardColumnKey) => Promise<void>
}) {
  const t = useTranslations("board")
  const tr = React.useCallback(
    (key: string, values?: Record<string, string | number>) => t(key as never, values as never),
    [t],
  )

  React.useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose()
    }
    window.addEventListener("keydown", handler)
    return () => window.removeEventListener("keydown", handler)
  }, [onClose])

  const stateKey = `states.${card.state}`
  const stateLabel = t.has(stateKey as never) ? tr(stateKey) : card.state
  const runtimeLabels = card.runtimes
    .map((runtimeId) =>
      runtimeNames.get(runtimeId)?.trim() || runtimeDisplayLabel(runtimeId, runtimeTypes),
    )
    .filter(Boolean)
    .join("、")
  const activity = formatMoment(card.lastActivityAt, locale)
  const editable = boardPhaseEditable(card)
  const canApprove = boardCardCanApprove(card)
  const [phase, setPhase] = React.useState<BoardColumnKey>(() => boardCardColumn(card))
  const [phaseBusy, setPhaseBusy] = React.useState(false)
  const [phaseError, setPhaseError] = React.useState("")

  React.useEffect(() => {
    setPhase(boardCardColumn(card))
    setPhaseError("")
  }, [card])

  async function changePhase(next: BoardColumnKey) {
    if (!editable || phaseBusy || next === phase) return
    const previous = phase
    setPhase(next)
    setPhaseBusy(true)
    setPhaseError("")
    try {
      await onPhaseChange(card, next)
    } catch (cause) {
      setPhase(previous)
      setPhaseError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setPhaseBusy(false)
    }
  }

  return (
    <>
      <div
        data-slot="board-detail-mask"
        aria-hidden="true"
        className="fixed inset-0 z-[70] bg-[rgba(20,20,18,0.2)]"
        onClick={onClose}
      />
      <aside
        data-slot="board-detail"
        role="dialog"
        aria-modal="true"
        aria-labelledby="board-detail-title"
        className="fixed inset-y-0 right-0 z-[71] flex w-[440px] max-w-full flex-col bg-white shadow-[-12px_0_40px_rgba(0,0,0,0.12)]"
      >
        <header className="flex items-center gap-2.5 border-b border-[#e6e6e1] px-[18px] py-3.5">
          <h2 id="board-detail-title" className="min-w-0 flex-1 truncate text-[15px] font-semibold text-[#1c1c1a]" title={card.title}>
            {card.title}
          </h2>
          <button
            type="button"
            aria-label={t("detail.close")}
            data-slot="board-detail-close"
            className="inline-flex size-8 shrink-0 items-center justify-center rounded-lg text-[#85857e] hover:bg-[#f2f2ef] hover:text-[#1c1c1a]"
            onClick={onClose}
          >
            <X className="size-[18px]" />
          </button>
        </header>

        <div className="flex-1 overflow-auto px-[18px] py-4">
          <div className="flex items-center gap-2 text-[13px] text-[#1c1c1a]">
            {card.runtimes.slice(0, 3).map((runtimeId, index) => (
              <AiMark
                key={`${runtimeId}-${index}`}
                runtimeId={runtimeId}
                runtimeType={runtimeTypeFor(runtimeId, runtimeTypes)}
                size={24}
              />
            ))}
            <span className="min-w-0 truncate font-medium">{runtimeLabels || t("card.unknownAi")}</span>
            <span className="text-[#a8a8a0]">·</span>
            <span className="min-w-0 truncate text-[#85857e]">{card.project || t("card.noProject")}</span>
          </div>

          <div className="mt-4">
            <div className="mb-1 text-[12px] text-[#85857e]">{t("detail.status")}</div>
            {editable ? (
              <select
                data-slot="board-detail-phase"
                aria-label={t("detail.status")}
                className="min-h-[34px] w-full rounded-lg border border-[#d6d6cf] bg-white px-2.5 text-[13px] text-[#1c1c1a] outline-none focus:border-[#3b5bdb] disabled:opacity-60"
                value={phase}
                disabled={phaseBusy}
                onChange={(event) => void changePhase(event.target.value as BoardColumnKey)}
              >
                {BOARD_PHASE_OPTIONS.map((option) => (
                  <option key={option} value={option}>{t(`columns.${option}` as never)}</option>
                ))}
              </select>
            ) : (
              <div
                data-slot="board-detail-status"
                className="flex min-h-[34px] items-center rounded-lg border border-[#e6e6e1] bg-[#f7f7f5] px-2.5 text-[13px] text-[#1c1c1a]"
              >
                {stateLabel}
              </div>
            )}
            <p className="mt-1.5 text-[12px] leading-[1.5] text-[#a8a8a0]" data-slot="board-detail-phase-hint">
              {editable ? t("detail.phaseEditable") : t("detail.sessionReadonlyReason")}
            </p>
            {phaseError ? <p role="alert" className="mt-1 text-[12px] text-[#b42b2b]">{phaseError}</p> : null}
          </div>

          <div className="mt-4 space-y-2.5 text-[13px]">
            <div className="flex gap-3">
              <span className="w-16 shrink-0 text-[12px] text-[#85857e]">{t("detail.project")}</span>
              <span className="min-w-0 flex-1 break-words text-[#1c1c1a]">{card.project || t("card.noProject")}</span>
            </div>
            <div className="flex gap-3">
              <span className="w-16 shrink-0 text-[12px] text-[#85857e]">{t("detail.runtimes")}</span>
              <span className="min-w-0 flex-1 break-words text-[#1c1c1a]">
                {runtimeLabels || t("card.unknownAi")}
              </span>
            </div>
            <div className="flex gap-3">
              <span className="w-16 shrink-0 text-[12px] text-[#85857e]">{t("detail.lastActivity")}</span>
              <span className="min-w-0 flex-1 text-[#1c1c1a]">{activity || t("detail.never")}</span>
            </div>
          </div>

          <div className="mt-4 flex gap-2">
            {card.sessionId ? (
              <button
                type="button"
                data-slot="board-detail-open-session"
                className="inline-flex h-8 items-center justify-center rounded-lg border border-[#d6d6cf] bg-white px-3 text-[13px] hover:bg-[#f2f2ef]"
                onClick={() => onOpenSession(card.sessionId!)}
              >
                {t("detail.openSession")}
              </button>
            ) : (
              <p className="text-[12px] text-[#85857e]">{t("detail.noSession")}</p>
            )}
            {canApprove ? (
              <button
                type="button"
                data-slot="board-detail-approve"
                className="inline-flex h-8 items-center justify-center rounded-lg bg-[#1c1c1a] px-3 text-[13px] font-medium text-white hover:bg-black disabled:opacity-40"
                disabled={phaseBusy}
                onClick={() => void changePhase("done")}
              >
                {phaseBusy ? t("detail.approving") : t("detail.approve")}
              </button>
            ) : null}
          </div>

          <div className="mt-5 border-t border-[#e6e6e1] pt-4">
            <DiffPreview card={card} token={token} />
          </div>
        </div>
      </aside>
    </>
  )
}

export function BoardPage() {
  const t = useTranslations("board")
  const locale = useLocale()
  const { session } = useAuth()
  const { navigate, openSession, runtimes } = useWorkspace()
  const token = session?.accessToken ?? ""
  const [board, setBoard] = React.useState<BoardApiResponse | null>(null)
  const [loading, setLoading] = React.useState(true)
  const [error, setError] = React.useState("")
  const [filter, setFilter] = React.useState<BoardFilter>("all")
  const [dragOver, setDragOver] = React.useState<BoardColumnKey | null>(null)
  const [dragBlocker, setDragBlocker] = React.useState("")
  const [selected, setSelected] = React.useState<BoardCard | null>(null)
  const draggingRef = React.useRef<BoardCard | null>(null)
  const suppressClickRef = React.useRef(false)

  React.useEffect(() => {
    if (!token) {
      setLoading(false)
      return
    }
    let cancelled = false
    let timer: ReturnType<typeof setTimeout> | undefined
    setLoading(true)
    const read = async () => {
      try {
        const result = await apiClient.get<BoardApiResponse>("/task-groups/board", { token })
        if (cancelled) return
        setBoard(result)
        setError("")
      } catch (cause) {
        if (!cancelled) setError(errorText(cause))
      } finally {
        if (!cancelled) {
          setLoading(false)
          timer = setTimeout(read, 10_000)
        }
      }
    }
    void read()
    return () => {
      cancelled = true
      if (timer) clearTimeout(timer)
    }
  }, [token])

  const runtimeTypes = React.useMemo(
    () => new Map(runtimes.map((runtime) => [runtime.runtimeId, runtime.runtimeType])),
    [runtimes],
  )
  const runtimeNameById = React.useMemo(
    () =>
      new Map(
        runtimes.map((runtime) => [
          runtime.runtimeId,
          runtime.name?.trim() || runtime.displayName || runtime.runtimeType,
        ]),
      ),
    [runtimes],
  )
  const cards = React.useMemo(() => filterBoardCards(flattenBoard(board), filter, runtimeTypes), [board, filter, runtimeTypes])
  const grouped = React.useMemo(() => groupBoardCards(cards), [cards])

  const handleDragStart = (event: React.DragEvent<HTMLButtonElement>, card: BoardCard) => {
    draggingRef.current = card
    suppressClickRef.current = true
    event.dataTransfer.effectAllowed = "move"
    event.dataTransfer.setData("text/plain", boardCardKey(card))
  }

  const handleDragEnd = () => {
    draggingRef.current = null
    setDragOver(null)
    window.setTimeout(() => {
      suppressClickRef.current = false
    }, 0)
  }

  const handleDrop = async (event: React.DragEvent<HTMLElement>, column: BoardColumnKey) => {
    event.preventDefault()
    setDragOver(null)
    const card = draggingRef.current
    draggingRef.current = null
    suppressClickRef.current = false
    if (!card) return
    const current = card.boardColumn ?? boardColumnForState(card.state)
    if (current === column) return
    if (!token) {
      const message = t("drag.sessionBlocked")
      setDragBlocker(message)
      toast.message(message)
      return
    }
    setDragBlocker("")
    const previous = card.boardColumn
    const paint = (value: BoardColumnKey | undefined) => setBoard((current) => current ? {
      ...current,
      columns: current.columns?.map((col) => ({ ...col, cards: col.cards.map((row) => row.id === card.id && row.kind === card.kind ? { ...row, boardColumn: value } : row) })),
    } : current)
    paint(column)
    try {
      if (card.kind === "groups") await taskGroupsApi.setPhase(token, card.id, column)
      else await apiClient.patch(`/sessions/${encodeURIComponent(card.id)}/phase`, { phase: column }, { token })
      toast.success(t("drag.moved"))
    } catch (cause) {
      paint(previous)
      const message = errorText(cause)
      setDragBlocker(t("drag.failed", { message }))
      toast.error(message)
    }
  }

  const handleCardClick = (card: BoardCard) => {
    if (suppressClickRef.current) {
      suppressClickRef.current = false
      return
    }
    setSelected(card)
  }

  const updateCardPhase = React.useCallback(async (card: BoardCard, phase: BoardColumnKey) => {
    if (!token) throw new Error(t("drag.sessionBlocked"))
    const paint = (value: BoardColumnKey | undefined) => {
      setBoard((current) => current ? {
        ...current,
        columns: current.columns?.map((col) => ({
          ...col,
          cards: col.cards.map((row) => row.id === card.id && row.kind === card.kind
            ? { ...row, boardColumn: value }
            : row),
        })),
      } : current)
      setSelected((current) => current && boardCardKey(current) === boardCardKey(card)
        ? { ...current, boardColumn: value }
        : current)
    }
    paint(phase)
    try {
      if (card.kind === "groups") await taskGroupsApi.setPhase(token, card.id, phase)
      else await apiClient.patch(`/sessions/${encodeURIComponent(card.id)}/phase`, { phase }, { token })
      // The server is authoritative: re-read the board after the PATCH.
      const result = await apiClient.get<BoardApiResponse>("/task-groups/board", { token })
      setBoard(result)
      const fresh = flattenBoard(result).find((row) => boardCardKey(row) === boardCardKey(card))
      setSelected(fresh ?? null)
      toast.success(t("detail.phaseSaved"))
    } catch (cause) {
      paint(card.boardColumn)
      throw cause instanceof Error ? cause : new Error(String(cause))
    }
  }, [t, token])

  return (
    <div
      data-slot="board-page"
      className="flex min-h-0 flex-1 flex-col overflow-auto bg-[#f7f7f5] pb-14 max-[820px]:pb-[calc(56px+env(safe-area-inset-bottom))] min-[821px]:pb-0"
    >
      <div className="mx-auto w-full max-w-[1240px] px-6 pb-10 pt-5 max-[820px]:px-3 max-[820px]:pb-6 max-[820px]:pt-3.5">
        <header className="mb-4 flex flex-wrap items-end gap-3">
          <div className="min-w-0 flex-1">
            <h1 className="text-[15px] font-semibold text-[#1c1c1a]">{t("title")}</h1>
            <p className="mt-0.5 text-[12px] text-[#85857e]">{t("description")}</p>
          </div>
          <div className="max-[820px]:-mx-3 max-[820px]:w-[calc(100%+24px)] max-[820px]:overflow-x-auto max-[820px]:px-3">
            <div className="inline-flex min-w-max gap-0.5 rounded-[9px] bg-[#f2f2ef] p-[3px]" role="group" aria-label={t("filters.label")}>
              {BOARD_FILTERS.map((item) => {
                const active = filter === item.value
                return (
                  <button
                    key={item.value}
                    type="button"
                    aria-pressed={active}
                    data-slot="board-filter"
                    data-filter={item.value}
                    className={
                      active
                        ? "rounded-[7px] bg-white px-3 py-1 text-[13px] font-semibold text-[#1c1c1a] shadow-[0_1px_2px_rgba(0,0,0,0.08)]"
                        : "rounded-[7px] px-3 py-1 text-[13px] text-[#85857e] hover:text-[#1c1c1a]"
                    }
                    onClick={() => setFilter(item.value)}
                  >
                    {t(item.labelKey as never)}
                  </button>
                )
              })}
            </div>
          </div>
          <button
            type="button"
            data-slot="board-new"
            className="inline-flex h-8 items-center justify-center rounded-lg border border-[#1c1c1a] bg-[#1c1c1a] px-3 text-[13px] font-medium text-white hover:bg-black"
            onClick={() => navigate("new")}
          >
            {t("new")}
          </button>
        </header>

        {error ? (
          <p role="alert" className="mb-3 rounded-lg border border-[#f3c9c9] bg-[#fdeeee] px-3 py-2 text-[12px] text-[#b42b2b]">
            {error}
          </p>
        ) : null}
        {dragBlocker ? (
          <p
            role="status"
            data-slot="board-drag-blocker"
            className="mb-3 rounded-lg border border-[#f1d9a8] bg-[#fdf5e4] px-3 py-2 text-[12px] text-[#9a6a08]"
          >
            {dragBlocker}
          </p>
        ) : null}

        <div
          data-slot="board-columns"
          className="grid grid-cols-[repeat(4,minmax(220px,1fr))] gap-3 overflow-x-auto max-[820px]:grid-cols-[repeat(4,78vw)] max-[820px]:gap-2.5"
        >
          {BOARD_COLUMNS.map((column) => {
            const rows = grouped[column.key]
            return (
              <section
                key={column.key}
                data-slot="board-column"
                data-column={column.key}
                className={
                  dragOver === column.key
                    ? "min-h-[300px] rounded-xl bg-[#f2f2ef] p-2.5 outline-2 outline-dashed outline-offset-[-2px] outline-[#3b5bdb]"
                    : "min-h-[300px] rounded-xl bg-[#f2f2ef] p-2.5"
                }
                onDragOver={(event) => {
                  event.preventDefault()
                  event.dataTransfer.dropEffect = "move"
                  if (dragOver !== column.key) setDragOver(column.key)
                }}
                onDragLeave={(event) => {
                  if (!event.currentTarget.contains(event.relatedTarget as Node | null)) {
                    setDragOver((current) => (current === column.key ? null : current))
                  }
                }}
                onDrop={(event) => handleDrop(event, column.key)}
              >
                <h2 className="mb-2 flex items-center gap-1.5 px-0.5 text-[13px] font-semibold text-[#1c1c1a]">
                  {t(column.labelKey as never)}
                  <span className="text-[12px] font-normal text-[#85857e]" data-slot="board-column-count">
                    {rows.length}
                  </span>
                </h2>
                <div data-slot="board-column-cards">
                  {rows.map((card) => (
                    <BoardCardView
                      key={boardCardKey(card)}
                      card={card}
                      runtimeTypes={runtimeTypes}
                      onDragStart={handleDragStart}
                      onDragEnd={handleDragEnd}
                      onClick={handleCardClick}
                    />
                  ))}
                </div>
              </section>
            )
          })}
        </div>

        {loading && cards.length === 0 ? (
          <p role="status" className="py-8 text-center text-[12px] text-[#85857e]">
            {t("loading")}
          </p>
        ) : null}
      </div>

      {selected ? (
        <BoardDetail
          card={selected}
          token={token}
          locale={locale}
          runtimeTypes={runtimeTypes}
          runtimeNames={runtimeNameById}
          onClose={() => setSelected(null)}
          onOpenSession={(sessionId) => {
            setSelected(null)
            openSession(sessionId)
          }}
          onPhaseChange={updateCardPhase}
        />
      ) : null}
    </div>
  )
}
