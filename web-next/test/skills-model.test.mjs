import assert from 'node:assert/strict'
import test from 'node:test'
import { registerSource } from './helpers/onboarding-source.mjs'
registerSource()
const m = await import('../src/features/skills/model.ts')
const S = (name, useCount = 0, description = '') => ({ name, useCount, description, isDefault: false })
test('leading skill only when installed and followed by space or end', () => {
  const list = [S('pdf'), S('code-review')]
  assert.equal(m.leadingSkill('/pdf 合并这两个文件', list), 'pdf')
  assert.equal(m.leadingSkill('/pdf', list), 'pdf')
  assert.equal(m.leadingSkill('/pdfx 合并', list), null)
  assert.equal(m.leadingSkill('请用 /pdf', list), null)
  assert.equal(m.leadingSkill('/Users/me/a.pdf', list), null)
})
test('slash query while typing the name', () => {
  assert.equal(m.slashQuery('/rev'), 'rev')
  assert.equal(m.slashQuery('/'), '')
  assert.equal(m.slashQuery('/rev x'), null)
})
test('filter ranks prefix, then contains, then description; ties by use count', () => {
  const list = [S('simplify', 1), S('code-review', 9), S('review-x', 2), S('pdf', 0, 'review pdfs')]
  assert.deepEqual(m.filterSkills(list, 'rev').map(s => s.name), ['review-x', 'code-review', 'pdf'])
  assert.deepEqual(m.filterSkills(list, '').map(s => s.name), ['code-review', 'review-x', 'simplify', 'pdf'])
})
test('backend error codes become Chinese messages', () => {
  assert.equal(m.skillErrorText(new Error('skill_already_installed')), '这个技能已经装过了')
  assert.equal(m.skillErrorText(new Error('Device skill operation unavailable; refresh device capabilities')), '设备不在线，或这个 AI 不支持技能操作')
  assert.equal(m.skillErrorText(new Error('boom')), '操作失败，请稍后重试')
})
test('short source', () => {
  assert.equal(m.shortSource('https://github.com/a/b'), 'github.com/a/b')
  assert.equal(m.shortSource('device'), '本机自带')
})
