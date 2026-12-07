import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import ts from 'typescript'

// Exercise the actual private path parser without adding a product-only test export.
const source = ts.createSourceFile('markdown-text.tsx', readFileSync(new URL('../src/components/markdown-text.tsx', import.meta.url), 'utf8'), ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX)
const names = new Set(['markdownFilePath', 'isMarkdownFilePath', 'stripLineSuffix'])
const functions = source.statements.filter(node => ts.isFunctionDeclaration(node) && names.has(node.name?.text)).map(node => node.getText(source)).join('\n')
assert.equal(source.statements.filter(node => ts.isFunctionDeclaration(node) && names.has(node.name?.text)).length, names.size)
const compiled = ts.transpileModule(functions + '\nexport { markdownFilePath }', { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText
const { markdownFilePath } = await import('data:text/javascript;base64,' + Buffer.from(compiled).toString('base64'))

for (const [input, expected] of [
  ['main.ts:10', 'main.ts'], ['a.md:12:3', 'a.md'], ['main.ts:10?raw=1#L10', 'main.ts'],
  ['dir/a.md:10', 'dir/a.md'], ['./a.md:12', './a.md'], ['中文 文件.md:12', '中文 文件.md'],
  ['main.ts%3A10', 'main.ts'], ['literal%2520.md:12', 'literal%20.md'],
  ['what%3F.md:10', 'what?.md'], ['issue%23.md:10', 'issue#.md'],
  ['C:\\repo\\main.ts:10', 'C:\\repo\\main.ts'],
]) {
  test('file line reference keeps its preview: ' + input, () => assert.equal(markdownFilePath(input), expected))
}
for (const input of ['javascript:alert(1)', 'javascript%3Aalert(1)', 'data:text/html,evil', 'vbscript:1',
  'file:///a.md:10', 'https://example.invalid/a.md:10', 'vscode:main.ts:10', '\\\\server\\a.md:10',
  '//server/a.md:10', 'a.md%00:10', 'a.md%ZZ:10']) {
  test('line suffix does not admit unsafe URI or path: ' + input, () => assert.equal(markdownFilePath(input), null))
}
