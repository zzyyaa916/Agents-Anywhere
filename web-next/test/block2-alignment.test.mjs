import assert from "node:assert/strict"
import test from "node:test"

import {
  runtimeStatusLabelKey,
  sessionHeaderStatusKey,
  sessionRowMarkerKey,
} from "../src/components/session/session-status.ts"
import { collectPendingItems } from "../src/components/pending-items.ts"
import {
  collapsedToolRunLabel,
  formatToolDuration,
  isToolRunEntry,
  liveToolRunLabel,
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

test("pending items collect only real review, approval and group fuse rows", () => {
  const sessions = [
    { id: "s-fuse", title: "Merge worktree", status: "idle", reviewState: "decision_required" },
    { id: "s-review", title: "Type scale", status: "idle", reviewState: "pending_review" },
    { id: "s-approval", title: "Run command", status: "waiting_approval" },
    { id: "s-plain", title: "Idle work", status: "idle" },
    { id: "s-archived", title: "Old", status: "waiting_approval", archived: true },
  ]
  const board = {
    columns: [
      { state: "ready", cards: [{ id: "g-ready", kind: "groups", title: "Ready" }] },
      { state: "decision_required", cards: [{ id: "g-fuse", kind: "groups", title: "Group fuse" }] },
    ],
  }

  const items = collectPendingItems(sessions, board)
  assert.deepEqual(items.map((item) => item.kind), [
    "session-fuse",
    "session-review",
    "session-approval",
    "group-fuse",
  ])
  assert.deepEqual(items.map((item) => item.sessionId), ["s-fuse", "s-review", "s-approval", null])
  assert.equal(items.at(-1).groupId, "g-fuse")
  assert.equal(collectPendingItems([], null).length, 0)
})

test("a session with both pending review and waiting approval is counted once", () => {
  const items = collectPendingItems(
    [{ id: "s1", title: "Both", status: "waiting_approval", reviewState: "pending_review" }],
    null,
  )
  assert.equal(items.length, 1)
  assert.equal(items[0].kind, "session-review")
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

  assert.equal(
    collapsedToolRunLabel({ count: 2, firstTitle: "git status", duration: "07:23" }),
    "⚒ 2 次工具调用 · git status 等 · 用时 07:23",
  )
  assert.equal(
    collapsedToolRunLabel({ count: 1, firstTitle: "git status", duration: "00:05" }),
    "⚒ 1 次工具调用 · git status · 用时 00:05",
  )
  assert.equal(
    liveToolRunLabel({ duration: "00:12", currentTitle: "pnpm test" }),
    "思考中 · 已用 00:12 · 正在 pnpm test",
  )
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
