import assert from "node:assert/strict"
import test from "node:test"

import { newSessionStepList, projectEntryState } from "../src/features/new-session/entry.ts"

const online = [{ id: "c1", status: "online" }]
const offline = [{ id: "c1", status: "offline" }]

test("missing connector blocks the project shortcut", () => {
  const state = projectEntryState({ connectorId: "" }, online)
  assert.equal(state.issue, "projectMissingConnector")
  assert.equal(state.canProceed, false)
})

test("removed device blocks the project shortcut", () => {
  const state = projectEntryState({ connectorId: "gone" }, online)
  assert.equal(state.issue, "projectDeviceRemoved")
  assert.equal(state.canProceed, false)
})

test("offline device blocks the project shortcut", () => {
  const state = projectEntryState({ connectorId: "c1" }, offline)
  assert.equal(state.issue, "projectDeviceOffline")
  assert.equal(state.canProceed, false)
})

test("online device is not an entry error even when it has no AI", () => {
  const state = projectEntryState({ connectorId: "c1" }, online)
  assert.equal(state.issue, null)
  assert.equal(state.canProceed, true)
})

test("changing location restores the four-step flow", () => {
  assert.deepEqual(newSessionStepList(true), [1, 4])
  assert.deepEqual(newSessionStepList(false), [1, 2, 3, 4])
})
