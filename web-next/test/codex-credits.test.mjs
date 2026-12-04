import assert from 'node:assert/strict'
import test from 'node:test'
import { registerSource } from './helpers/onboarding-source.mjs'
registerSource()
const m = await import('../src/features/codex-credits/model.ts')
const now = Date.parse('2026-12-04T00:00:00Z')
const acct = (credits, status = 'available') => ({ accountKey: 'k', connectorId: 'c', runtimeId: 'r', status, credits })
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
test('state: unavailable when no readable account, empty when no usable card', () => {
  assert.equal(m.creditsState(null), 'unavailable')
  assert.equal(m.creditsState({ accounts: [acct([], 'unavailable')], autoConsumeResetCredit: false }), 'unavailable')
  assert.equal(m.creditsState({ accounts: [acct([])], autoConsumeResetCredit: false }), 'empty')
})
test('outcome messages follow the spec', () => {
  assert.deepEqual(m.consumeMessage('reset'), { ok: true, text: '已使用重置卡，额度已重置' })
  assert.equal(m.consumeMessage('already_used').text, '这张卡已经用过了')
  assert.equal(m.consumeMessage('result_unknown').ok, false)
})
test('idempotency keys are unique', () => { assert.notEqual(m.newIdempotencyKey(), m.newIdempotencyKey()) })
