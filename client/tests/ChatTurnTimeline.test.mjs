/**
 * `components/chat/ChatTurnTimeline.vue` — module-named guard for the segment keys.
 *
 * Vue reported `Duplicate keys found during update: "run"` because the family
 * visual of `utils/toolVisuals.js` (which carries its own `key`) was spread OVER
 * the unique slice key. `utils/turnTimeline.js#composeSegment` now assigns the
 * unique key last; the component must build every slice through it.
 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { categoryVisual } from '../src/utils/toolVisuals.js'
import { composeSegment, duplicateKeys } from '../src/utils/turnTimeline.js'

const root = path.dirname(fileURLToPath(import.meta.url))
const sfc = fs.readFileSync(
  path.join(root, '..', 'src', 'components', 'chat', 'ChatTurnTimeline.vue'),
  'utf8'
)

test('two execute calls of the same family get distinct keys', () => {
  const run = { kind: 'tool', tool: 'execute' }
  const visual = categoryVisual(run)
  const a = composeSegment(run, 0, { width: 10 }, visual)
  const b = composeSegment(run, 1, { width: 20 }, visual)
  assert.notEqual(a.key, b.key)
  assert.deepEqual(duplicateKeys([a, b]).duplicates, [])
})

test('the family key survives as categoryKey', () => {
  const visual = categoryVisual({ kind: 'tool', tool: 'execute' })
  const segment = composeSegment({ kind: 'tool', tool: 'execute' }, 0, {}, visual)
  assert.equal(segment.key, 'tool-0')
  assert.equal(segment.categoryKey, visual.key)
  assert.equal(segment.label, visual.label)
})

test('the component composes every slice through the shared helper', () => {
  assert.match(sfc, /import \{ composeSegment \} from '\.\.\/\.\.\/utils\/turnTimeline\.js'/)
  assert.match(sfc, /sliceSegment\(entry, index/)
  assert.doesNotMatch(sfc, /\.\.\.this\.describeSegment\(/)
})
