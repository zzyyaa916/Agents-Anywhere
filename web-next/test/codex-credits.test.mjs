import assert from 'node:assert/strict'
import test from 'node:test'
import { registerSource } from './helpers/onboarding-source.mjs'
registerSource()
const m = await import('../src/features/codex-credits/model.ts')
const now = Date.parse('2026-12-04T00:00:00Z')
const acct = (credits, status = 'available') => ({ accountKey: 'k', connectorId: 'c', runtimeId: 'r', status, credits })
test('an unread account cannot turn a partial empty result into a known zero-card state', () => {
  assert.equal(m.creditsState({ accounts: [acct([]), acct([], 'unavailable')], autoConsumeResetCredit: false }), 'unavailable')
  assert.equal(m.creditsState({ accounts: [acct([]), acct([])], autoConsumeResetCredit: false }), 'empty')
  assert.equal(m.creditsState({ accounts: [], autoConsumeResetCredit: false }), 'unavailable')
})
test('groups usable credits by expiry date, skips expired/used/no-id', () => {
  const g = m.groupUsableCredits([acct([
    { id: 'a', expiresAt: '2026-12-26T00:00:00Z', status: 'available' },
    { id: 'b', expiresAt: '2026-12-26T08:00:00Z', status: 'available' },
    { id: 'c', expiresAt: '2027-01-09T00:00:00Z', status: 'available' },
    { id: 'd', expiresAt: '2026-12-01T00:00:00Z', status: 'available' },
    { id: 'e', expiresAt: '2026-12-30T00:00:00Z', status: 'used' },
    { expiresAt: '2026-12-30T00:00:00Z', status: 'available' },
  ])], now)
  assert.deepEqual(g.map(x => [x.date, x.count]), [['2026-12-26', 2], ['2027-01-09', 1]])
})
test('accepts epoch milliseconds from the connector, not just ISO strings', () => {
  const g = m.groupUsableCredits([acct([
    { id: 'n1', expiresAt: Date.parse('2026-12-26T00:00:00Z'), status: 'available' },
    { id: 'n2', expiresAt: Date.parse('2026-12-26T12:00:00Z'), status: 'available' },
  ])], now)
  assert.deepEqual(g.map(x => [x.date, x.count]), [['2026-12-26', 2]])
})
test('expiry date uses Asia/Shanghai, so Beijing midnight keeps its own day', () => {
  const g = m.groupUsableCredits([acct([
    { id: 'bj', expiresAt: '2026-12-26T00:00:00+08:00', status: 'available' },
  ])], now)
  assert.deepEqual(g.map(x => x.date), ['2026-12-26'])
})
test('state: unavailable when no readable account, empty when no usable card', () => {
  assert.equal(m.creditsState(null), 'unavailable')
  assert.equal(m.creditsState({ accounts: [acct([], 'unavailable')], autoConsumeResetCredit: false }), 'unavailable')
  assert.equal(m.creditsState({ accounts: [acct([])], autoConsumeResetCredit: false }), 'empty')
})
test('outcomes map to i18n keys and only reset is success', () => {
  assert.deepEqual(m.consumeOutcomeKey('reset'), { ok: true, key: 'reset' })
  assert.deepEqual(m.consumeOutcomeKey('already_used'), { ok: false, key: 'alreadyUsed' })
  assert.equal(m.consumeOutcomeKey('result_unknown').ok, false)
})
test('idempotency keys are unique', () => { assert.notEqual(m.newIdempotencyKey(), m.newIdempotencyKey()) })
