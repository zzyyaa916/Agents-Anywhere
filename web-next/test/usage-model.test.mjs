import assert from 'node:assert/strict'
import test from 'node:test'
import { registerSource } from './helpers/onboarding-source.mjs'

registerSource()
const m = await import('../src/features/usage/model.ts')

const row = (currency, total, status = 'available') => ({
  connectorId: 'c', runtimeId: 'r', status, balances: [{ currency, total }],
})

test('DSH balance only sums CNY and never applies the ¥10 rule to other currencies', () => {
  assert.deepEqual(m.dshBalanceSummary([row('USD', '100')]), { state: 'unknown', amount: null })
  assert.deepEqual(m.dshBalanceSummary([row('USD', '100'), row('CNY', '6.5')]), { state: 'insufficient', amount: 6.5 })
  assert.deepEqual(m.dshBalanceSummary([row('CNY', '9.99'), row('CNY', '0.01')]), { state: 'normal', amount: 10 })
  assert.deepEqual(m.dshBalanceSummary([]), { state: 'unknown', amount: null })
})

test('quota gradients follow the design thresholds', () => {
  assert.match(m.quotaBarGradient(9.9), /#f08c8c/)
  assert.match(m.quotaBarGradient(10), /#f5c97a/)
  assert.match(m.quotaBarGradient(29.9), /#f5c97a/)
  assert.match(m.quotaBarGradient(30), /#7fd3a2/)
})

test('cost formatting uses the response currency and never labels USD as ¥', () => {
  assert.equal(m.formatCost('12.3', 'CNY'), '¥12.30')
  assert.equal(m.formatCost('12.3', 'USD'), '$12.30')
  assert.equal(m.formatCost(null, 'CNY'), '—')
  assert.equal(m.formatCost('1.5', 'EUR'), '1.50 EUR')
})

test('update source keeps the real probe/cache marker', () => {
  assert.equal(m.usageSource({ kind: 'weekly', source: 'probe' }), 'probe')
  assert.equal(m.usageSource({ kind: 'weekly', source: 'event' }), 'cache')
  assert.equal(m.usageSource({ kind: 'weekly', source: 'cache' }), 'cache')
  assert.equal(m.usageSource({ kind: 'weekly' }), null)
})

test('AI display names and token formatting are stable', () => {
  assert.equal(m.aiDisplayName('claude'), 'Claude Code')
  assert.equal(m.aiDisplayName('dsh'), 'DeepSeek Harness')
  assert.equal(m.formatTokens(12345), '12,345')
})

test('unknown, malformed and mirrored balances cannot inflate CNY', () => {
  const wallet={...row('CNY','6'),accountKey:'same'}
  assert.deepEqual(m.dshBalanceSummary([wallet,wallet]),{state:'insufficient',amount:6})
  assert.deepEqual(m.dshBalanceSummary([row('CNY','error'),row('CNY','99','unknown')]),{state:'unknown',amount:null})
})
