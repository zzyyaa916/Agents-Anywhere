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
test('selection keeps the parent ref and pins the chosen skill name', () => {
  const chosen = m.selectionCandidate(
    { name: 'repo', source: 'https://github.com/o/repo', ref: 'feature/x' },
    { name: 'frontend-design', source: 'https://github.com/o/repo', directory: 'skills/frontend-design' },
  )
  assert.equal(chosen.ref, 'feature/x')
  assert.equal(chosen.skill, 'frontend-design')
  assert.equal(chosen.directory, 'skills/frontend-design')
})
test('root-level selection still pins the skill name when directory is empty', () => {
  const chosen = m.selectionCandidate(
    { name: 'repo', source: 'https://github.com/o/repo' },
    { name: 'root-skill', directory: '' },
  )
  assert.equal(chosen.skill, 'root-skill')
  assert.equal(chosen.directory, '')
})
test('backend error codes become i18n keys', () => {
  assert.equal(m.skillErrorKey(new Error('skill_already_installed')), 'alreadyInstalled')
  assert.equal(m.skillErrorKey(new Error('Device skill operation unavailable; refresh device capabilities')), 'deviceUnavailable')
  assert.equal(m.skillErrorKey(new Error('boom')), null)
})
test('short source', () => {
  assert.equal(m.shortSource('https://github.com/a/b'), 'github.com/a/b')
  assert.equal(m.shortSource('device'), '本机自带')
})
