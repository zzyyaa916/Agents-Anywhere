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
  boardColumn?: BoardColumnKey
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

/** The column a card is actually shown in; a manual group phase wins. */
export function boardCardColumn(card: Pick<BoardCard, "state" | "boardColumn">): BoardColumnKey {
  return card.boardColumn ?? boardColumnForState(card.state)
}

/** Only task-group cards have a real phase PATCH endpoint. */
export function boardPhaseEditable(card: Pick<BoardCard, "kind">): boolean {
  return card.kind === "groups"
}

/** The design's 审核通过 action is the real "advance to done" phase PATCH. */
export function boardCardCanApprove(card: Pick<BoardCard, "kind" | "state" | "boardColumn">): boolean {
  return card.kind === "groups" && boardCardColumn(card) === "review"
}

/** All four editable phases; session cards never use this list. */
export const BOARD_PHASE_OPTIONS: readonly BoardColumnKey[] = ["todo", "doing", "review", "done"]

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
    case "idle":
    case "merged":
      return "done"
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
    case "ready":
      return "doing"
    default:
      return "doing"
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
  for (const card of cards) grouped[card.boardColumn ?? boardColumnForState(card.state)].push(card)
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
