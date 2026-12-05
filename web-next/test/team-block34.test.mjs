import assert from "node:assert/strict"
import test from "node:test"

import {
  commonSkillsByUse,
  filterSkills,
  memberSessionLookup,
  replaceSlashSkill,
  slashSkillQuery,
  teamGroupNeedsDecision,
} from "../src/features/team/model.ts"
import {
  BOARD_PHASE_OPTIONS,
  boardCardCanApprove,
  boardCardColumn,
  boardPhaseEditable,
} from "../src/features/board/model.ts"

test("only fuse and real pending decisions earn the red group badge", () => {
  assert.equal(teamGroupNeedsDecision({ fuse: false, pendingCount: 0 }), false)
  assert.equal(teamGroupNeedsDecision({ fuse: true, pendingCount: 0 }), true)
  assert.equal(teamGroupNeedsDecision({ fuse: false, pendingCount: 1 }), true)
})

test("common skills are the real top four by use count", () => {
  const skills = [
    { name: "review", useCount: 9, description: "" },
    { name: "debug", useCount: 4, description: "" },
    { name: "deploy", useCount: 7, description: "" },
    { name: "docs", useCount: 2, description: "" },
    { name: "rare", useCount: 1, description: "" },
    { name: "unused", useCount: 0, description: "" },
    { name: "missing", description: "" },
  ]
  assert.deepEqual(commonSkillsByUse(skills).map((skill) => skill.name), ["review", "deploy", "debug", "docs"])
  assert.deepEqual(commonSkillsByUse([{ name: "b", useCount: 0 }, { name: "a", useCount: 0 }]).map((skill) => skill.name), ["a", "b"])
})

test("skill search reads the name and the real description", () => {
  const skills = [
    { name: "review", description: "审查改动", useCount: 1 },
    { name: "deploy", description: "发布 release", useCount: 1 },
  ]
  assert.deepEqual(filterSkills(skills, "REV").map((skill) => skill.name), ["review"])
  assert.deepEqual(filterSkills(skills, "release").map((skill) => skill.name), ["deploy"])
  assert.equal(filterSkills(skills, "").length, 2)
  assert.equal(filterSkills(skills, "nope").length, 0)
})

test("the trailing slash token opens skills without mistaking absolute paths", () => {
  assert.deepEqual(slashSkillQuery("/"), { query: "", start: 0 })
  assert.deepEqual(slashSkillQuery("please /rev"), { query: "rev", start: 7 })
  assert.equal(slashSkillQuery("/tmp/a.ts"), null)
  assert.equal(slashSkillQuery("no slash"), null)
  assert.equal(replaceSlashSkill("please /rev", 7, "review"), "please /review ")
})

test("member session lookup is exact and explains missing or archived sessions", () => {
  const sessions = [
    { id: "s1", runtimeId: "rt_codex", archived: true },
    { id: "s2", runtimeId: "rt_claude", archived: false },
  ]
  assert.equal(memberSessionLookup({ runtimeId: "rt_claude" }, sessions).session?.id, "s2")
  assert.equal(memberSessionLookup({ runtimeId: "rt_codex" }, sessions).reason, "archived")
  assert.equal(memberSessionLookup({ runtimeId: "rt_dsh" }, sessions).reason, "missing")
  assert.equal(memberSessionLookup({ runtimeId: "" }, sessions).reason, "unknownRuntime")
})

test("board detail phase is editable only for task-group cards", () => {
  assert.equal(boardPhaseEditable({ kind: "groups" }), true)
  assert.equal(boardPhaseEditable({ kind: "sessions" }), false)
  assert.deepEqual(BOARD_PHASE_OPTIONS, ["todo", "doing", "review", "done"])
  assert.equal(boardCardColumn({ state: "ready", boardColumn: "done" }), "done")
  assert.equal(boardCardColumn({ state: "pending_review" }), "review")
})

test("审核通过 is offered only for group cards shown in the review column", () => {
  assert.equal(boardCardCanApprove({ kind: "groups", state: "ready", boardColumn: "review" }), true)
  assert.equal(boardCardCanApprove({ kind: "groups", state: "ready", boardColumn: "doing" }), false)
  assert.equal(boardCardCanApprove({ kind: "sessions", state: "pending_review" }), false)
})
