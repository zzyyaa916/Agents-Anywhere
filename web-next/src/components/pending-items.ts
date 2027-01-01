import { flattenBoard, groupBoardCards, type BoardApiResponse, type BoardCard } from "../features/board/model.ts"

export function collectPendingItems(board: BoardApiResponse | null) {
  return groupBoardCards(flattenBoard(board)).review.sort((a, b) =>
    (Date.parse(b.lastActivityAt ?? "") || 0) - (Date.parse(a.lastActivityAt ?? "") || 0))
}

export function decisionReason(card: BoardCard) {
  if (card.state === "conflict" || card.state === "merge_blocked") return "merge"
  if (card.state === "decision_required") return "decision"
  if (card.kind === "groups") return "choose"
  if (card.state === "waiting_approval") return "respond"
  return "review"
}

export function decisionTarget(card: BoardCard) {
  // A group's sessionId may be only its first candidate.
  return card.kind === "groups"
    ? { page: "team" as const, id: "t:" + card.id }
    : { page: "session" as const, id: card.sessionId || card.id }
}
