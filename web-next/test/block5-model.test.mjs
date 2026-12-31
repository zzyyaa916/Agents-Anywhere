import assert from 'node:assert/strict'
import test from 'node:test'
import { registerSource } from './helpers/onboarding-source.mjs'
registerSource()
const { enrollmentCommand, gigabytes } = await import('../src/features/devices/model.ts')
const { matchesSkillTarget, stripDeletedSkill } = await import('../src/features/skills/changes.ts')
const { shouldSteer } = await import('../src/features/ai-preferences.ts')
const { notificationKind } = await import('../src/features/local-notifications.ts')
const { parseSettingsTab, settingsNavigation, settingsNavigationGroups } = await import('../src/components/settings/settings-navigation.ts')

test('enrollment uses the issued command and rejects SSH argument injection', () => {
  const command = 'curl -fsSL https://host/install.sh | bash -s -- --token issued-token'
  assert.equal(enrollmentCommand(command, 'server', '', ''), command)
  assert.equal(enrollmentCommand(command, 'pc', 'ubuntu', '127.0.0.1'), `ssh ubuntu@127.0.0.1 "${command}"`)
  for (const host of ['-oProxyCommand=evil', 'host;id', 'host\nother', 'host$(id)', '', 'bad host']) assert.equal(enrollmentCommand(command, 'pc', 'ubuntu', host), null)
  assert.equal(enrollmentCommand(command, 'pc', 'user;id', 'host'), null)
  assert.ok(enrollmentCommand('echo "$HOME" `id`', 'pc', 'ubuntu', 'host').includes('\\$HOME'))
})
test('missing resource values remain unknown rather than fake zero', () => {
  assert.equal(gigabytes(undefined), '—')
  assert.equal(gigabytes(0), '0.0 GB')
  assert.equal(gigabytes(24 * 1024 ** 3), '24.0 GB')
})
test('device-wide skill removal matches all its runtimes and never another device', () => {
  assert.equal(matchesSkillTarget({ connectorId: 'one', runtimeId: null }, 'one', 'claude'), true)
  assert.equal(matchesSkillTarget({ connectorId: 'one', runtimeId: 'codex' }, 'one', 'claude'), false)
  assert.equal(matchesSkillTarget({ connectorId: 'one' }, 'two', 'codex'), false)
  assert.equal(matchesSkillTarget({}, 'one', 'codex'), true)
})
test('skill removal clears references while preserving other commands and paths', () => {
  assert.equal(stripDeletedSkill('/pdf combine files', 'pdf'), 'combine files')
  assert.equal(stripDeletedSkill('/pdfx work /pdf/a /pdf', 'pdf'), '/pdfx work /pdf/a ')
  assert.equal(stripDeletedSkill('/code.review work /code-review', 'code.review'), 'work /code-review')
  assert.equal(stripDeletedSkill('ordinary text', 'pdf'), 'ordinary text')
})
test('Enter preference swaps shortcuts only when steer capability is usable', () => {
  for (const mode of ['queue', 'steer']) for (const modifier of [false, true]) assert.equal(shouldSteer(mode, modifier, false), false)
  assert.equal(shouldSteer('queue', false, true), false)
  assert.equal(shouldSteer('queue', true, true), true)
  assert.equal(shouldSteer('steer', false, true), true)
  assert.equal(shouldSteer('steer', true, true), false)
})
test('local notifications report transitions, never initial inventory or duplicates', () => {
  const session = { id: 'one', title: 'task', status: 'running' }
  assert.equal(notificationKind(undefined, { ...session, status: 'idle' }), null)
  assert.equal(notificationKind(session, { ...session, status: 'idle' }), 'complete')
  assert.equal(notificationKind({ ...session, status: 'idle' }, { ...session, status: 'idle' }), null)
  assert.equal(notificationKind(session, { ...session, reviewState: 'decision_required' }), 'decision')
  assert.equal(notificationKind(session, { ...session, quotaLimit: { state: 'limited' } }), 'decision')
  assert.equal(notificationKind({ ...session, status: 'waiting_approval' }, { ...session, status: 'waiting_approval' }), null)
})
test('settings personal and AI tabs follow frozen order and preserve old links', () => {
  assert.deepEqual(settingsNavigationGroups, ['personal','ai'])
  assert.deepEqual(settingsNavigation.filter(x => x.group === 'personal').map(x => x.id), ['account','about','appearance','notifications','this-device','archived-sessions','logs'])
  assert.deepEqual(settingsNavigation.filter(x => x.group === 'ai').map(x => x.id), ['ai','model-configs','mcp','extensions'])
  assert.equal(parseSettingsTab('skills'), 'extensions')
  assert.equal(parseSettingsTab('service-models'), 'model-configs')
  assert.equal(parseSettingsTab('unknown'), 'account')
})

const { usageRefreshState } = await import('../src/features/usage-refresh.ts')
test('usage refresh respects server backoff and preserves explicit pending status', () => {
  const serverTime = '2030-01-01T00:00:00Z', nextAllowedAt = '2030-01-01T00:01:00Z'
  assert.equal(usageRefreshState({ serverTime, refresh: { status: 'retry', nextAllowedAt } }, false, false, 0).disabled, true)
  assert.equal(usageRefreshState({ serverTime, refresh: { status: 'retry', nextAllowedAt } }, false, false, 61).disabled, false)
  assert.equal(usageRefreshState({ serverTime, refresh: { status: 'running' } }, false, false, 0).label, '请求中…')
  assert.equal(usageRefreshState({ serverTime, refresh: { status: 'circuit', nextAllowedAt } }, false, false, 0).label, '今日探针已熔断，明日恢复')
  assert.equal(usageRefreshState(null, false, true, 0).label, '稍后重试')
  assert.equal(usageRefreshState(null, false, false, 0).label, '刷新')
})

test("expired retry and offline status restore the refresh label", () => {
  for (const status of ["offline", "retry"]) {
    const data = { serverTime: "2026-01-01T00:00:00Z", refresh: {status, nextAllowedAt: "2026-01-01T00:00:10Z"} }
    assert.equal(usageRefreshState(data, false, false, 11).label, "刷新")
  }
})
