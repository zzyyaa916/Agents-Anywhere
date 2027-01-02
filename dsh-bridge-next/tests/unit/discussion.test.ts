import assert from 'node:assert/strict'
import test from 'node:test'
import { RuntimeRouter, type SessionReader } from '../../src/host/dsh-runtime/router.js'

test('discussion uses the selected route, no persistent session and no tools', async () => {
  let count = 0
  const llm = { async *stream(options: Record<string, unknown>) {
    assert.deepEqual(options.tools, [])
    assert.equal(options.provider, 'selected')
    assert.equal(options.model, 'flash')
    assert.equal(options.sessionId, undefined)
    assert.equal(options.reasoningEffort, 'high')
    ++count
    if (count === 2) yield {type:'tool-call-delta'}
    yield {type:'block-end',block:{type:'text',text:'reply'}}
    yield {type:'finish',reason:{kind:'stop'}}
  }}
  const native = { ctx:{get:()=>llm}, catalogs:{models:async()=>({models:[{
    id:'choice',enabled:true,metadata:{provider:'selected',model:'flash'},reasoningItems:[{id:'high',enabled:true}]
  }]})}}
  const router = new RuntimeRouter({native} as unknown as SessionReader, 'test')
  const send = (model:string) => router.request('committeeText', {model,effort:'high',prompt:'question'}, new AbortController().signal)
  await assert.rejects(send('unknown'), /invalid_selection/)
  assert.deepEqual(await send('choice'), {content:'reply',usage:{}})
  await assert.rejects(send('choice'), /tool_call_refused/)
})
