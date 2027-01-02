import assert from "node:assert/strict"
import test from "node:test"

import {
  runtimeStatusLabelKey,
  sessionHeaderStatusKey,
  sessionRowMarkerKey,
} from "../src/components/session/session-status.ts"
import { collectPendingItems, decisionReason, decisionTarget } from "../src/components/pending-items.ts"
import {
  formatToolDuration,
  isToolRunEntry,
  activityLabel,
  toolRunDurationMs,
  toolRunEntries,
  toolRunIsLive,
} from "../src/components/session/tool-run-summary.ts"

test("runtime statuses collapse to exactly the eight frozen labels", () => {
  const labels = new Set(
    ["running", "pending", "waiting", "waiting_approval", "idle", "limited", "error", "blocked", "disconnected", "stopping", "suspected_stuck"]
      .map((status) => runtimeStatusLabelKey(status)),
  )
  assert.deepEqual([...labels].sort(), [
    "error",
    "idle",
    "limited",
    "running",
    "stopping",
    "suspectedStuck",
    "waiting",
    "waitingApproval",
  ])
  assert.equal(runtimeStatusLabelKey("disconnected"), "stopping")
  assert.equal(runtimeStatusLabelKey("blocked"), "error")
})

test("a decision-required review overrides the header capsule but pending review stays a row marker", () => {
  assert.equal(sessionHeaderStatusKey("running", { reviewState: "decision_required" }), "fuse")
  assert.equal(sessionHeaderStatusKey("waiting_approval", { reviewState: "decision_required" }), "fuse")
  assert.equal(sessionHeaderStatusKey("waiting_approval", { reviewState: "pending_review" }), "waitingApproval")
  assert.equal(sessionHeaderStatusKey("stopping", { suspectedStuck: true }), "suspectedStuck")
  assert.equal(sessionRowMarkerKey("pending_review"), "pendingReview")
  assert.equal(sessionRowMarkerKey("decision_required"), null)
  assert.equal(sessionRowMarkerKey(null), null)
})

test("the decision badge follows the unfiltered review column, not stale session labels", () => {
  const board = { columns: [
    { state: "pending_review", cards: [
      { id: "auto", kind: "sessions", automaticColumn: "doing" },
      { id: "passed", kind: "sessions", automaticColumn: "done" },
      { id: "ask", kind: "sessions", sessionId: "target", automaticColumn: "review" },
    ] },
    { state: "decision_required", cards: [{ id: "resolved", kind: "sessions", automaticColumn: "done" }] },
    { state: "waiting_approval", cards: [{ id: "approve", kind: "sessions", lastActivityAt: "2026-01-01" }] },
    { state: "ready", cards: [{ id: "group", kind: "groups", sessionId: "candidate", automaticColumn: "review" }] },
  ] }
  const items = collectPendingItems(board)
  assert.deepEqual(items.map(c => c.id), ["approve", "ask", "group"])
  assert.deepEqual(items.map(decisionReason), ["respond", "review", "choose"])
  assert.deepEqual(decisionTarget(items[0]), { page: "session", id: "approve" })
  assert.deepEqual(decisionTarget(items[1]), { page: "session", id: "target" })
  assert.deepEqual(decisionTarget(items[2]), { page: "team", id: "t:group" })
  assert.equal(collectPendingItems(null).length, 0)
})

test("resolving a decision removes it, while real conflicts stay actionable", () => {
  const card = { id: "g", kind: "groups", automaticColumn: "review" }
  const board = { columns: [{ state: "conflict", cards: [card] }] }
  assert.equal(decisionReason(collectPendingItems(board)[0]), "merge")
  card.automaticColumn = "done"
  assert.deepEqual(collectPendingItems(board), [])
})

test("tool runs follow the frozen design copy and duration rules", () => {
  const done = [
    {
      id: "t1",
      type: "tool",
      status: "done",
      content: { kind: "command" },
      createdAt: "2026-12-05T00:00:00.000Z",
      completedAt: "2026-12-05T00:07:23.000Z",
    },
    {
      id: "t2",
      type: "artifact",
      status: "done",
      content: { kind: "file_change" },
      createdAt: "2026-12-05T00:01:00.000Z",
      completedAt: "2026-12-05T00:07:23.000Z",
    },
  ]
  assert.equal(formatToolDuration(443_000), "07:23")
  assert.equal(formatToolDuration(3_723_000), "1:02:03")
  assert.equal(toolRunIsLive(done), false)
  assert.equal(toolRunDurationMs(done), 443_000)
  assert.equal(toolRunEntries(done).length, 2)

  assert.equal(activityLabel(done,true),"调用了 1 次工具 · 已运行 1 条命令")
  assert.equal(activityLabel(done.slice(0,1),false),"已运行 1 条命令")
  assert.equal(activityLabel([],true),"正在思考")
})

test("a live tool run counts from its first entry until now, and diffs are never tool entries", () => {
  const items = [
    {
      id: "t1",
      type: "tool",
      status: "running",
      content: { kind: "command" },
      createdAt: "2026-12-05T00:00:00.000Z",
      completedAt: null,
    },
  ]
  assert.equal(toolRunIsLive(items), true)
  assert.equal(toolRunDurationMs(items, Date.parse("2026-12-05T00:00:12.000Z")), 12_000)
  assert.equal(isToolRunEntry({ type: "artifact", content: { kind: "diff" } }), false)
  assert.equal(isToolRunEntry({ type: "artifact", content: { kind: "file_change" } }), true)
  assert.equal(isToolRunEntry({ type: "system", content: { kind: "reasoning" } }), false)
})

test("only an active recovery gets its own chat status, with real work and approvals taking precedence", () => {
  for (const [type, label] of [["quota", "quotaRecovery"], ["balance", "balanceRecovery"]]) {
    const resume = { enabled: true, available: true, pending: { state: "waiting", type } }
    for (const status of ["limited", "error", "idle", "suspected_stuck"]) {
      assert.equal(sessionHeaderStatusKey(status, { resume }), label)
    }
    assert.equal(sessionHeaderStatusKey("limited", { resume, reviewState: "decision_required" }), "fuse")
    assert.equal(sessionHeaderStatusKey("running", { resume }), "running")
    assert.equal(sessionHeaderStatusKey("waiting_approval", { resume }), "waitingApproval")
    assert.equal(sessionHeaderStatusKey("stopping", { resume }), "stopping")
    assert.equal(sessionHeaderStatusKey("limited", { resume: { ...resume, enabled: false } }), "limited")
    assert.equal(sessionHeaderStatusKey("error", { resume: { ...resume, available: false } }), "error")
    resume.pending.state = "claimed"
    assert.equal(sessionHeaderStatusKey("error", { resume }), label)
    resume.pending.state = "sending"
    assert.equal(sessionHeaderStatusKey("idle", { resume }), "resuming")
    for (const end of ["cancelled", "unknown", "sent", "expired", "capped"]) {
      resume.pending.state = end
      assert.equal(sessionHeaderStatusKey("suspected_stuck", { resume }), "suspectedStuck")
    }
  }
})
