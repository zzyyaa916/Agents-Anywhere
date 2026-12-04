export type PendingItemKind =
  | "session-fuse"
  | "session-review"
  | "session-approval"
  | "group-fuse"

export type PendingItem = {
  id: string
  kind: PendingItemKind
  title: string
  sessionId: string | null
  groupId: string | null
}

type PendingSession = {
  id: string
  title?: string | null
  status: string
  reviewState?: string | null
  archived?: boolean
}

type PendingBoardCard = {
  id: string
  kind: string
  title: string
}

type PendingBoardColumn = {
  state: string
  cards: PendingBoardCard[]
}

export type PendingBoard = {
  columns?: PendingBoardColumn[]
}

/**
 * Collect the real pending decisions the design's 待拍板 popover can show.
 *
 * Sources are the review-loop state on sessions (pending_review /
 * decision_required), sessions blocked on an approval, and ready task groups
 * whose review loop needs a decision. Nothing is synthesized when a source has
 * no rows.
 */
export function collectPendingItems(
  sessions: PendingSession[],
  board: PendingBoard | null | undefined,
): PendingItem[] {
  const items: PendingItem[] = []
  const seen = new Set<string>()

  for (const session of sessions) {
    if (session.archived || seen.has(session.id)) continue
    const title = session.title?.trim() || session.id
    if (session.reviewState === "decision_required") {
      seen.add(session.id)
      items.push({ id: `session-fuse:${session.id}`, kind: "session-fuse", title, sessionId: session.id, groupId: null })
      continue
    }
    if (session.reviewState === "pending_review") {
      seen.add(session.id)
      items.push({ id: `session-review:${session.id}`, kind: "session-review", title, sessionId: session.id, groupId: null })
      continue
    }
    if (session.status === "waiting_approval") {
      seen.add(session.id)
      items.push({ id: `session-approval:${session.id}`, kind: "session-approval", title, sessionId: session.id, groupId: null })
    }
  }

  for (const column of board?.columns ?? []) {
    if (column.state !== "decision_required") continue
    for (const card of column.cards ?? []) {
      if (card.kind !== "groups") continue
      items.push({
        id: `group-fuse:${card.id}`,
        kind: "group-fuse",
        title: card.title?.trim() || card.id,
        sessionId: null,
        groupId: card.id,
      })
    }
  }

  return items
}
