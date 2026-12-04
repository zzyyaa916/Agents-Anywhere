import assert from "node:assert/strict"
import test from "node:test"
import { registerSource } from "./helpers/onboarding-source.mjs"
registerSource()

const {
  changedFileTag,
  collectSessionChangedFiles,
  diffPreviewLines,
  isImagePath,
  isMarkdownPath,
  textPreviewLines,
} = await import("../src/components/session/session-files-model.ts")

function item({
  id,
  orderSeq,
  type = "artifact",
  role = null,
  content = {},
  source = { runtime: "codex" },
  updatedSeq = orderSeq,
  revision = 1,
}) {
  return {
    id,
    sessionId: "session-1",
    type,
    status: "done",
    role,
    content,
    source,
    orderSeq,
    revision,
    contentHash: `${id}:${revision}`,
    updatedSeq,
    createdAt: "2026-09-05T00:00:00Z",
    updatedAt: "2026-09-05T00:00:00Z",
    completedAt: null,
  }
}

function user(id, orderSeq) {
  return item({ id, orderSeq, type: "message", role: "user", content: { text: id } })
}

function fileChange(id, orderSeq, changes) {
  return item({ id, orderSeq, content: { kind: "file_change", changes } })
}

test("collects changed files across turns, merging counts and keeping the newest diff", () => {
  const items = [
    user("turn-a", 1),
    fileChange("change-a", 2, [
      { path: "web-next/src/styles/tokens.css", action: "modify", diff: "@@ -1 +1 @@\n-a\n+b" },
    ]),
    user("turn-b", 3),
    fileChange("change-b", 4, [
      { path: "web-next/src/styles/tokens.css", action: "modify", diff: "@@ -1,2 +1,3 @@\n-a\n-b\n+c\n+d\n+e" },
      { path: "web-next/src/review/inline.ts", action: "add", diff: "one\ntwo\n" },
    ]),
  ]
  const files = collectSessionChangedFiles(items, { root: "/repo" })
  assert.deepEqual(files.map((file) => file.displayPath), [
    "web-next/src/styles/tokens.css",
    "web-next/src/review/inline.ts",
  ])
  assert.deepEqual(
    {
      action: files[0].action,
      additions: files[0].additions,
      deletions: files[0].deletions,
      diff: files[0].diff,
    },
    {
      action: "modify",
      additions: 4,
      deletions: 3,
      diff: "@@ -1,2 +1,3 @@\n-a\n-b\n+c\n+d\n+e",
    },
  )
  assert.equal(files[1].action, "add")
  assert.equal(files[1].name, "inline.ts")
  assert.equal(files[1].dir, "web-next/src/review")
})

test("drops files added and later deleted, and keeps deletion as the final state", () => {
  const items = [
    user("turn-a", 1),
    fileChange("change-a", 2, [{ path: "scripts/new.sh", action: "add", diff: "echo hi" }]),
    user("turn-b", 3),
    fileChange("change-b", 4, [
      { path: "scripts/new.sh", action: "delete", diff: "echo hi" },
      { path: "docs/old.md", action: "delete", diff: "-gone" },
    ]),
  ]
  const files = collectSessionChangedFiles(items, { root: "/repo" })
  assert.deepEqual(files.map((file) => ({ path: file.displayPath, action: file.action })), [
    { path: "docs/old.md", action: "delete" },
  ])
})

test("turn boundaries prevent cross-turn deletion from hiding a re-added file", () => {
  const items = [
    user("turn-a", 1),
    fileChange("change-a", 2, [{ path: "src/state.ts", action: "modify", diff: "-a\n+b" }]),
    user("turn-b", 3),
    fileChange("change-b", 4, [{ path: "src/state.ts", action: "delete", diff: "-b" }]),
  ]
  const files = collectSessionChangedFiles(items, { root: "/repo" })
  assert.equal(files.length, 1)
  assert.equal(files[0].action, "delete")
})

test("active turn changes are included when the turn is still running", () => {
  const items = [
    user("turn-a", 1),
    fileChange("change-a", 2, [{ path: "src/a.ts", action: "modify", diff: "-a\n+b" }]),
  ]
  assert.equal(collectSessionChangedFiles(items, { root: "/repo" }).length, 1)
  assert.equal(collectSessionChangedFiles(items, { root: "/repo", turnInProgress: true }).length, 1)
})

test("tags map add/modify/delete to A/M/D", () => {
  assert.equal(changedFileTag("add"), "A")
  assert.equal(changedFileTag("modify"), "M")
  assert.equal(changedFileTag("delete"), "D")
})

test("diff preview assigns old numbers to deletions and new numbers to adds and context", () => {
  const lines = diffPreviewLines([
    "diff --git a/src/a.ts b/src/a.ts",
    "index 1111111..2222222 100644",
    "--- a/src/a.ts",
    "+++ b/src/a.ts",
    "@@ -10,3 +10,4 @@",
    " keep",
    "-old",
    "+new",
    "+extra",
    " tail",
  ].join("\n"))
  assert.deepEqual(lines, [
    { kind: "meta", number: null, text: "diff --git a/src/a.ts b/src/a.ts" },
    { kind: "meta", number: null, text: "index 1111111..2222222 100644" },
    { kind: "meta", number: null, text: "--- a/src/a.ts" },
    { kind: "meta", number: null, text: "+++ b/src/a.ts" },
    { kind: "meta", number: null, text: "@@ -10,3 +10,4 @@" },
    { kind: "context", number: 10, text: "keep" },
    { kind: "del", number: 11, text: "old" },
    { kind: "add", number: 11, text: "new" },
    { kind: "add", number: 12, text: "extra" },
    { kind: "context", number: 13, text: "tail" },
  ])
})

test("diff preview ignores diff headers that look like content additions", () => {
  const lines = diffPreviewLines("--- a/x\n+++ b/x\n@@ -1 +1 @@\n-x\n+y")
  assert.deepEqual(lines.map((line) => line.kind), ["meta", "meta", "meta", "del", "add"])
  assert.equal(lines[3].text, "x")
  assert.equal(lines[4].text, "y")
})

test("text preview numbers every line and drops a trailing newline", () => {
  assert.deepEqual(textPreviewLines("a\nb\n"), [
    { kind: "context", number: 1, text: "a" },
    { kind: "context", number: 2, text: "b" },
  ])
  assert.deepEqual(textPreviewLines(""), [])
})

test("image and markdown detection is extension based and case insensitive", () => {
  assert.equal(isImagePath("assets/cover.PNG"), true)
  assert.equal(isImagePath("src/App.tsx"), false)
  assert.equal(isMarkdownPath("docs/设计思路.MD"), true)
  assert.equal(isMarkdownPath("README.md"), true)
  assert.equal(isMarkdownPath("src/App.tsx"), false)
})
