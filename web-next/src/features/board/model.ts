/**
 * Pure model helpers for the #/board view.
 *
 * The server publishes one column per session/task-group state. The frozen
 * design shows four columns, so the mapping is explicit and tested here rather
 * than being spread through the component.
 */

export type BoardColumnKey = "todo" | "doing" | "review" | "done"

export const BOARD_COLUMNS: readonly { key: BoardColumnKey; labelKey: string }[] = [
  { key: "todo", labelKey: "columns.todo" },
  { key: "doing", labelKey: "columns.doing" },
  { key: "review", labelKey: "columns.review" },
  { key: "done", labelKey: "columns.done" },
] as const

export type BoardApiCard = {
  id: string
  sessionId: string | null
  kind: string
  title: string
  project: string
  runtimes: string[]
  lastActivityAt: string | null
  automaticColumn?: BoardColumnKey
  /** R1: server work revision for session cards; never moves backwards. */
  workRevision?: number | null
}

export type BoardApiColumn = {
  state: string
  label: string
  sessions: number
  groups: number
  cards: BoardApiCard[]
}

export type BoardApiResponse = {
  projects?: Record<string, string>
  runtimes?: string[]
  columns?: BoardApiColumn[]
}

export type BoardCard = BoardApiCard & {
  /** The server state that produced this card, e.g. `running` or `merged`. */
  state: string
  stateLabel: string
}

/** Server-derived business progress; legacy manual placement is never read. */
export function boardCardColumn(card: Pick<BoardCard, "state" | "automaticColumn">): BoardColumnKey {
  return card.automaticColumn ?? boardColumnForState(card.state)
}

export type RuntimeFamily = "claude" | "codex" | "dsh"
export type BoardFilter = "all" | RuntimeFamily

export const BOARD_FILTERS: readonly { value: BoardFilter; labelKey: string }[] = [
  { value: "all", labelKey: "filters.all" },
  { value: "claude", labelKey: "filters.claude" },
  { value: "codex", labelKey: "filters.codex" },
  { value: "dsh", labelKey: "filters.dsh" },
] as const

/** Map every server state onto exactly one of the four frozen columns. */
export function boardColumnForState(state: string): BoardColumnKey {
  switch (state) {
    case "pending_review":
    case "reviewing":
    case "needs_changes":
    case "decision_required":
    case "conflict":
    case "merge_blocked":
      return "review"
    case "merged":
      return "done"
    case "idle":
    case "ready":
    case "pending":
    case "waiting":
    case "preparing":
      return "todo"
    case "running":
    case "stopping":
    case "waiting_approval":
    case "error":
    case "limited":
    case "blocked":
    case "merging":
      return "doing"
    default:
      return "todo"
  }
}

/** Red 熔断 capsule: states that are waiting for the user to make a call. */
export function isBoardFuse(state: string): boolean {
  return state === "decision_required" || state === "merge_blocked" || state === "conflict"
}

/**
 * Runtime provider family for the segmented filter.
 *
 * Runtime IDs are instance IDs (`rti_...`); the workspace runtime inventory
 * supplies the provider type. Legacy IDs are provider-equal, so the fallback
 * still works when no inventory has arrived yet.
 */
export function runtimeFamily(
  runtimeId: string | null | undefined,
  runtimeType?: string | null,
): RuntimeFamily | null {
  const text = `${runtimeId ?? ""} ${runtimeType ?? ""}`.toLowerCase().replace(/[\s_-]/g, "")
  if (!text.trim()) return null
  if (text.includes("claude")) return "claude"
  if (text.includes("deepseek") || text.includes("dsh")) return "dsh"
  if (text.includes("codex")) return "codex"
  return null
}

export function flattenBoard(board: BoardApiResponse | null | undefined): BoardCard[] {
  const cards: BoardCard[] = []
  for (const column of board?.columns ?? []) {
    for (const card of column.cards ?? []) {
      cards.push({
        ...card,
        runtimes: Array.isArray(card.runtimes) ? card.runtimes : [],
        state: column.state,
        stateLabel: column.label,
      })
    }
  }
  return cards
}

export function filterBoardCards(
  cards: readonly BoardCard[],
  filter: BoardFilter,
  runtimeTypes: ReadonlyMap<string, string>,
): BoardCard[] {
  if (filter === "all") return [...cards]
  return cards.filter((card) =>
    card.runtimes.some(
      (runtimeId) => runtimeFamily(runtimeId, runtimeTypes.get(runtimeId)) === filter,
    ),
  )
}

export function groupBoardCards(
  cards: readonly BoardCard[],
): Record<BoardColumnKey, BoardCard[]> {
  const grouped: Record<BoardColumnKey, BoardCard[]> = {
    todo: [],
    doing: [],
    review: [],
    done: [],
  }
  for (const card of cards) grouped[boardCardColumn(card)].push(card)
  return grouped
}

/** The card's primary runtime; groups may list several worktree runtimes. */
export function primaryRuntime(card: BoardCard): string | null {
  return card.runtimes[0] ?? null
}

export function runtimeDisplayLabel(
  runtimeId: string | null,
  runtimeTypes: ReadonlyMap<string, string>,
): string {
  if (!runtimeId) return ""
  const family = runtimeFamily(runtimeId, runtimeTypes.get(runtimeId))
  if (family === "claude") return "Claude Code"
  if (family === "codex") return "Codex"
  if (family === "dsh") return "DeepSeek Harness"
  return runtimeTypes.get(runtimeId) || runtimeId
}

export function runtimeTypeFor(
  runtimeId: string | null,
  runtimeTypes: ReadonlyMap<string, string>,
): string | null {
  if (!runtimeId) return null
  return runtimeTypes.get(runtimeId) ?? runtimeFamily(runtimeId) ?? runtimeId
}

export function boardCardKey(card: BoardCard): string {
  return `${card.kind}:${card.id}`
}

/**
 * R1 stale-snapshot guard. A session card whose workRevision is lower than one
 * already shown belongs to an older snapshot (the newer one has seen new work),
 * so the previously shown card is kept instead of a stale completion.
 */
export function mergeBoardSnapshot(previous: BoardApiResponse | null, next: BoardApiResponse): BoardApiResponse {
  if (!previous?.columns || !next.columns) return next
  const known = new Map<string, { card: BoardApiCard; column: BoardApiColumn }>()
  for (const column of previous.columns) {
    for (const card of column.cards) known.set(`${card.kind}:${card.id}`, { card, column })
  }
  const stale = new Set<string>()
  for (const column of next.columns) {
    for (const card of column.cards) {
      const before = known.get(`${card.kind}:${card.id}`)?.card.workRevision
      if (typeof before === "number" && typeof card.workRevision === "number" && card.workRevision < before) {
        stale.add(`${card.kind}:${card.id}`)
      }
    }
  }
  if (!stale.size) return next
  const columns = next.columns.map((column) => ({
    ...column,
    cards: column.cards.filter((card) => !stale.has(`${card.kind}:${card.id}`)),
  }))
  for (const key of stale) {
    const kept = known.get(key)
    if (!kept) continue
    const target = columns.find((column) => column.state === kept.column.state)
    if (target) target.cards.push(kept.card)
    else columns.push({ ...kept.column, cards: [kept.card] })
  }
  return { ...next, columns }
}
