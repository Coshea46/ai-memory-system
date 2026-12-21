import test from 'node:test'
import assert from 'node:assert/strict'
import {rank, registry, mailAccessSettings, mailSettings} from '../src/search.js'

const models = [{id: 'one', name: 'Home', history: ['private'], account_ids: ['secret']}, {id: 'two', name: 'Work'}]
const mail = {settings: mailSettings, accessSettings: mailAccessSettings}
const entries = registry([mail], models)

test('prefix, typo and phrase aliases identify both settings and distinct destinations', () => {
  for (const [query, focus] of [['approv', 'approval'], ['permision', 'grant'], ['how long', 'retention']]) {
    const results = rank(entries, query)
    assert.deepEqual(results.map(r => r.focus), [focus, focus])
    assert.notEqual(results[0].route, results[1].route)
    assert.notEqual(results[0].breadcrumb, results[1].breadcrumb)
  }
})

test('label then prefix before alias and typo', () => {
  const candidate = (label, aliases = []) => ({label, aliases, breadcrumb: '', description: ''})
  const list = [candidate('appoval'), candidate('ask', ['approval']), candidate('approval status'), candidate('Approval')]
  assert.deepEqual(rank(list, 'approval'), list.toReversed())
})

test('only control labels, safe links and display names are indexed', () => {
  assert.doesNotMatch(JSON.stringify(entries), /secret|private/)
  assert.equal(rank(entries, 'Work approval')[0].route, 'ai/two')
  assert.equal(registry([], models).some(entry => entry.route.includes('mail')), false)
  assert.equal(registry([mail], [{...models[0], revoked: true}]).filter(r => r.route.startsWith('ai/')).length, 1)
})
