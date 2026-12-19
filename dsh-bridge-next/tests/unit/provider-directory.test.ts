import { test } from 'node:test'
import assert from 'node:assert/strict'
import { RuntimeCatalogs } from '../../src/host/dsh-runtime/catalogs.js'

test('provider changes invalidate cache and distinguish failure, offline and empty', async () => {
  let ids: string[] = []
  let code = ''
  const llm = {
    listProviders: () => ids.map(id => ({ id, name: id })),
    listModels: async (id: string) => {
      if (code) throw Object.assign(new Error(), { code })
      return id === 'empty' ? [] : [{ id: 'same' }]
    },
    resolveModelInfo: async () => ({ reasoning: { efforts: [{ id: 'high' }] } }),
  }
  const directory = new RuntimeCatalogs({ get: () => llm } as never, () => {})
  assert.equal((await directory.models()).metadata.status, 'unconfigured')
  ids = ['one', 'two']
  directory.invalidate()
  const models = (await directory.models()).models
  assert.equal(models.length, 2)
  assert.notEqual(models[0].selectionId, models[1].selectionId)
  assert.equal(models[0].reasoningItems[0].id, 'high')
  ids = ['two']
  directory.invalidate()
  assert.deepEqual((await directory.models()).models.map(m => m.metadata.provider), ['two'])
  code = 'OFFLINE'
  const stale = await directory.models(true)
  assert.equal(stale.metadata.status, 'offline')
  assert.equal(stale.models[0].enabled, false)
  code = 'INVALID'
  assert.equal((await directory.models(true)).metadata.status, 'failed')
  code = ''
  ids = ['empty']
  directory.invalidate()
  assert.equal((await directory.models()).metadata.status, 'empty')
})
