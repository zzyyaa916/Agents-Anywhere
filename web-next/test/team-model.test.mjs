import assert from "node:assert/strict"
import test from "node:test"

import {
  activityToSpeakMode,
  candidateTestsText,
  committeeActivityAt,
  decodeGroupKey,
  encodeGroupKey,
  extractConclusion,
  formatClockTime,
  parseDiffStat,
  relativeTimeParts,
  sortTeamGroups,
  speakModeDescriptionKey,
  speakModeLabel,
  speakModeLabelKey,
  speakModeToActivity,
  stripSkillPrefix,
  tokenizeCommitteeMessage,
} from "../src/features/team/model.ts"

const entry = (over) => ({
  key: over.key ?? over.id,
  kind: "task",
  id: over.id,
  name: over.name ?? over.id,
  projectName: "Agents-Anywhere",
  projectId: "p1",
  members: [],
  fuse: false,
  pendingCount: 0,
  lastMessage: "",
  lastActivityAt: null,
  ...over,
})
const ids = (rows) => rows.map((row) => row.id)

test("fuse and pending groups sort before normal groups, then by real activity time", () => {
  const rows = [
    entry({ id: "old", lastActivityAt: "2026-12-04T08:00:00Z" }),
    entry({ id: "fuse", fuse: true, lastActivityAt: "2026-12-01T08:00:00Z" }),
    entry({ id: "pending", pendingCount: 2, lastActivityAt: "2026-12-02T08:00:00Z" }),
    entry({ id: "recent", lastActivityAt: "2026-12-04T09:00:00Z" }),
    entry({ id: "no-time", lastActivityAt: null }),
  ]
  assert.deepEqual(ids(sortTeamGroups(rows)), ["fuse", "pending", "recent", "old", "no-time"])
})

test("groups without a server timestamp stay last and are never invented", () => {
  assert.equal(relativeTimeParts(null), null)
  assert.equal(relativeTimeParts("not-a-date"), null)
  assert.deepEqual(relativeTimeParts("2026-12-05T08:00:00Z", Date.parse("2026-12-05T08:00:30Z")), { unit: "justNow" })
  assert.deepEqual(relativeTimeParts("2026-12-05T07:55:00Z", Date.parse("2026-12-05T08:00:30Z")), { unit: "minutes", count: 5 })
  assert.deepEqual(relativeTimeParts("2026-12-05T05:00:00Z", Date.parse("2026-12-05T08:00:30Z")), { unit: "hours", count: 3 })
  assert.deepEqual(relativeTimeParts("2026-12-03T08:00:00Z", Date.parse("2026-12-05T08:00:30Z")), { unit: "days", count: 2 })
})

test("speaking modes map to the server's activity values and translated labels", () => {
  assert.equal(activityToSpeakMode("silent"), "silent")
  assert.equal(activityToSpeakMode("mentioned"), "mention_only")
  assert.equal(activityToSpeakMode("active"), "active")
  assert.equal(activityToSpeakMode(undefined), "mention_only")
  assert.equal(speakModeToActivity("silent"), "silent")
  assert.equal(speakModeToActivity("mention_only"), "mentioned")
  assert.equal(speakModeToActivity("active"), "active")
  assert.equal(speakModeLabelKey("mention_only"), "members.modes.mention_only.label")
  assert.equal(speakModeDescriptionKey("silent"), "members.modes.silent.description")
  assert.equal(speakModeLabel("active", (key) => ({ "members.modes.active.label": "积极参与" })[key] ?? key), "积极参与")
})

test("conclusion extraction only uses the real committee summary", () => {
  assert.equal(extractConclusion({}), null)
  assert.equal(extractConclusion({ summary: null }), null)
  assert.equal(extractConclusion({ summary: { text: "   " } }), null)
  const conclusion = extractConclusion({
    summary: {
      text: "各方观点\nA：x\n共识\n先跑测试",
      consensus: ["先跑测试", " "],
      disagreements: [{ sender: "a", content: "方案不同" }, { sender: 1, content: "bad" }],
    },
  })
  assert.equal(conclusion.text, "各方观点\nA：x\n共识\n先跑测试")
  assert.deepEqual(conclusion.consensus, ["先跑测试"])
  assert.deepEqual(conclusion.disagreements, [{ sender: "a", content: "方案不同" }])
})

test("group keys round-trip both real record types and legacy ids stay decodable", () => {
  assert.deepEqual(decodeGroupKey(encodeGroupKey("committee", "abc")), { kind: "committee", id: "abc" })
  assert.deepEqual(decodeGroupKey(encodeGroupKey("task", "def")), { kind: "task", id: "def" })
  assert.deepEqual(decodeGroupKey(encodeGroupKey("group", "ghi")), { kind: "group", id: "ghi" })
  assert.equal(decodeGroupKey("legacy-task-group"), null)
})

test("committee timestamps come from messages and never from the round number", () => {
  const committee = {
    createdAt: "2026-12-01T08:00:00Z",
    lastActivityAt: "2026-12-02T08:00:00Z",
    messages: [
      { createdAt: "2026-12-01T09:00:00Z" },
      { createdAt: "2026-12-03T08:00:00Z" },
      { createdAt: null },
    ],
  }
  assert.equal(committeeActivityAt(committee), "2026-12-03T08:00:00Z")
  assert.equal(committeeActivityAt({ createdAt: "2026-12-01T08:00:00Z", messages: [] }), "2026-12-01T08:00:00Z")
  assert.equal(committeeActivityAt({ messages: [] }), null)
  const expectedClock = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", hour12: false }).format(Date.parse("2026-12-03T08:07:00Z"))
  assert.equal(formatClockTime("2026-12-03T08:07:00Z", "en-GB"), expectedClock)
  assert.equal(formatClockTime(null), "")
  assert.equal(formatClockTime("not-a-date"), "")
})

test("candidate test labels distinguish passed, failed, not run and missing", () => {
  const t = (key, values) => {
    const labels = {
      "work.testsPassed": "通过",
      "work.testsFailed": "失败",
      "work.testsNotRun": "未跑",
      "work.testsPassedCount": `通过 ${values?.count}`,
      "work.testsFailedCount": `失败 ${values?.count}`,
    }
    return labels[key] ?? key
  }
  assert.equal(candidateTestsText({ status: "failed", counts: { passed: 8, failed: 1 } }, t), "失败 · 通过 8 · 失败 1")
  assert.equal(candidateTestsText({ status: "passed" }, t), "通过")
  assert.equal(candidateTestsText({ status: "not_run" }, t), "未跑")
  assert.equal(candidateTestsText(null, t), "未跑")
  assert.equal(candidateTestsText(undefined, t), "未跑")
})

test("diff stat parsing reads the real git --stat summary and ignores prose", () => {
  assert.deepEqual(parseDiffStat(" scripts/a.sh | 4 ++--\n 1 file changed, 2 insertions(+), 2 deletions(-)"), { files: 1, additions: 2, deletions: 2 })
  assert.deepEqual(parseDiffStat(" 3 files changed, 10 insertions(+), 4 deletions(-)"), { files: 3, additions: 10, deletions: 4 })
  assert.deepEqual(parseDiffStat("普通对话没有代码差异。"), { files: 0, additions: 0, deletions: 0 })
  assert.deepEqual(parseDiffStat(""), { files: 0, additions: 0, deletions: 0 })
})

test("@ mention and /skill tokens are highlighted without changing the text", () => {
  const members = [{ runtime: "codex", runtimeId: "codex", name: "Codex" }, { runtime: "claude", runtimeId: "claude", name: "Claude Code" }]
  const tokens = tokenizeCommitteeMessage("按 /review 处理：@Codex 看下 /tmp/a.ts 和 @Claude Code", members)
  assert.deepEqual(tokens.filter((token) => token.type === "mention").map((token) => token.value), ["@Codex", "@Claude Code"])
  assert.deepEqual(tokens.filter((token) => token.type === "skill").map((token) => token.value), ["/review"])
  assert.equal(tokens.map((token) => token.value).join(""), "按 /review 处理：@Codex 看下 /tmp/a.ts 和 @Claude Code")
  assert.equal(stripSkillPrefix("按 /review 处理：\n正文", ["review"]), "正文")
  assert.equal(stripSkillPrefix("正文", []), "正文")
})
