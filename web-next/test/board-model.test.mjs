import assert from "node:assert/strict"
import test from "node:test"

import { registerSource } from "./helpers/onboarding-source.mjs"

const source = registerSource()
const {
  BOARD_COLUMNS,
  boardColumnForState,
  filterBoardCards,
  flattenBoard,
  groupBoardCards,
  isBoardFuse,
  runtimeFamily,
  runtimeDisplayLabel,
} = await import("../src/features/board/model.ts")
source.deregister()

function card(id, state, runtimes, extra = {}) {
  return {
    id,
    sessionId: id,
    kind: "sessions",
    title: id,
    project: "Agents-Anywhere",
    runtimes,
    lastActivityAt: "2026-12-05T00:00:00Z",
    state,
    stateLabel: state,
    ...extra,
  }
}

test("every board state maps onto exactly one frozen column", () => {
  const cases = {
    todo: ["pending", "waiting", "preparing"],
    doing: [
      "running",
      "stopping",
      "waiting_approval",
      "error",
      "limited",
      "blocked",
      "merging",
      "ready",
      "some-future-state",
    ],
    review: [
      "pending_review",
      "reviewing",
      "needs_changes",
      "decision_required",
      "conflict",
      "merge_blocked",
    ],
    done: ["idle", "merged"],
  }
  for (const [column, states] of Object.entries(cases)) {
    for (const state of states) assert.equal(boardColumnForState(state), column, state)
  }
  assert.deepEqual(
    BOARD_COLUMNS.map((column) => column.key),
    ["todo", "doing", "review", "done"],
  )
})

test("board cards flatten and group by the four columns with counts", () => {
  const board = {
    columns: [
      {
        state: "running",
        label: "运行中",
        sessions: 1,
        groups: 0,
        cards: [card("s1", "running", ["rti_claude_1"])],
      },
      {
        state: "decision_required",
        label: "熔断待拍板",
        sessions: 0,
        groups: 1,
        cards: [card("g1", "decision_required", ["rti_codex_1"], { kind: "groups" })],
      },
      { state: "idle", label: "空闲", sessions: 1, groups: 0, cards: [card("s2", "idle", ["dsh"])] },
    ],
  }
  const cards = flattenBoard(board)
  const grouped = groupBoardCards(cards)
  assert.deepEqual(Object.fromEntries(Object.entries(grouped).map(([key, value]) => [key, value.map((row) => row.id)])), {
    todo: [],
    doing: ["s1"],
    review: ["g1"],
    done: ["s2"],
  })
  assert.equal(isBoardFuse("decision_required"), true)
  assert.equal(isBoardFuse("conflict"), true)
  assert.equal(isBoardFuse("running"), false)
})

test("runtime filter uses provider types from instance IDs and keeps unknown AI unrouted", () => {
  const runtimeTypes = new Map([
    ["rti_claude_1", "claude"],
    ["rti_codex_1", "codex"],
    ["rti_dsh_1", "dsh"],
  ])
  const cards = [
    card("claude", "idle", ["rti_claude_1"]),
    card("codex", "idle", ["rti_codex_1"]),
    card("dsh", "idle", ["rti_dsh_1"]),
    card("group", "running", ["rti_claude_1", "rti_codex_1"]),
    card("acp", "idle", ["rti_acp_1"]),
  ]
  assert.deepEqual(filterBoardCards(cards, "all", runtimeTypes).map((row) => row.id), [
    "claude",
    "codex",
    "dsh",
    "group",
    "acp",
  ])
  assert.deepEqual(filterBoardCards(cards, "claude", runtimeTypes).map((row) => row.id), [
    "claude",
    "group",
  ])
  assert.deepEqual(filterBoardCards(cards, "codex", runtimeTypes).map((row) => row.id), [
    "codex",
    "group",
  ])
  assert.deepEqual(filterBoardCards(cards, "dsh", runtimeTypes).map((row) => row.id), ["dsh"])
  assert.equal(runtimeFamily("legacy-claude", null), "claude")
  assert.equal(runtimeFamily("rti_unknown_1", "opencode"), null)
  assert.equal(runtimeDisplayLabel("rti_dsh_1", runtimeTypes), "DeepSeek Harness")
  assert.equal(runtimeDisplayLabel("legacy-codex", new Map()), "Codex")
})


test("manual board placement overrides the derived state column", () => {
  const grouped = groupBoardCards([
    { id: "g1", kind: "groups", title: "g", project: "p", runtimes: [], lastActivityAt: null, state: "ready", stateLabel: "ready", boardColumn: "todo" },
  ])
  assert.deepEqual(grouped.todo.map((card) => card.id), ["g1"])
  assert.deepEqual(grouped.doing, [])
})
