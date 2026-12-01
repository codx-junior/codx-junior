/**
 * Regression of the reported Vue warning:
 *
 *   [Vue warn]: Duplicate keys found during update: "run"
 *     at <ChatTurnTimeline message= Object eventsOpen=false drawerOpen= ... >
 *     at <ChatEntry key=0 chat= Object message= Object ... >
 *
 * The bar of a turn renders one `div` per slice keyed by `segment.key`. The
 * segment was composed as `{ key: '<kind>-<index>', ...describeSegment(entry) }`
 * and `describeSegment` spreads the FAMILY visual of `utils/toolVisuals.js`,
 * which carries its own `key` ('run', 'read', 'think'…). The family key won, so
 * every call of the same family shared one `:key` and Vue patched the wrong
 * node while the turn streamed.
 *
 * The composition now lives in `src/utils/turnTimeline.js` (the real code the
 * component calls), so these tests exercise it with the REAL visuals.
 */
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { composeSegment, duplicateKeys, sliceKey } from '../src/utils/turnTimeline.js'
import { categoryVisual, toolVisual } from '../src/utils/toolVisuals.js'

const SFC = await readFile(
  new URL('../src/components/chat/ChatTurnTimeline.vue', import.meta.url),
  'utf8'
)

const geometry = index => ({ width: '10%', leftPct: index * 10, spanPct: 10 })

/** Two slices of the same family, the exact case of the warning. */
const twoRuns = [
  { kind: 'tool', ms: 900, tool: { tool: 'run_command', status: 'done', duration_ms: 900 } },
  { kind: 'tool', ms: 600, tool: { tool: 'docker_ps', status: 'done', duration_ms: 600 } }
]

test('two calls of the same family get two different keys', () => {
  const segments = twoRuns.map((entry, index) =>
    composeSegment(entry, index, geometry(index), toolVisual(entry.tool))
  )
  const { keys, duplicates } = duplicateKeys(segments)
  assert.deepEqual(duplicates, [], 'no duplicate :key, got ' + JSON.stringify(keys))
  assert.equal(new Set(keys).size, 2, 'each slice keeps its own identity')
  assert.ok(!keys.includes('run'), 'the family never leaks into the slice key')
})

test('the previous spread order is what produced the duplicate', () => {
  // Same inputs, buggy order: the family visual last.
  const buggy = twoRuns.map(
    (entry, index) => ({ ...entry, key: sliceKey(entry.kind, index), ...toolVisual(entry.tool) })
  )
  assert.deepEqual(
    duplicateKeys(buggy).duplicates,
    ['run'],
    'the old composition renders "run" twice — the reported warning'
  )
})

test('the family stays available as categoryKey for the colours', () => {
  const [run] = twoRuns.map((entry, index) =>
    composeSegment(entry, index, geometry(index), toolVisual(entry.tool))
  )
  assert.equal(run.categoryKey, 'run')
  assert.equal(run.key, 'tool-0')
  // The rest of the visual is untouched: the bar still knows it is an execute
  assert.equal(run.label, 'Execute')
  assert.match(run.classes, /bg-warning/)
})

test('every kind of slice is unique, including idle holes and phases', () => {
  const entries = [
    { kind: 'phase', ms: 3000 },
    { kind: 'idle', ms: 1200 },
    { kind: 'tool', ms: 800, tool: { tool: 'project_read_file', status: 'done' } },
    { kind: 'idle', ms: 400 },
    { kind: 'tool', ms: 700, tool: { tool: 'run_command', status: 'done' } },
    { kind: 'think', ms: 2000 }
  ]
  const visualOf = entry =>
    entry.kind === 'tool'
      ? toolVisual(entry.tool)
      : categoryVisual(entry.kind === 'phase' ? 'llm' : entry.kind)
  const segments = entries.map((entry, index) =>
    composeSegment(entry, index, geometry(index), visualOf(entry))
  )
  const { keys, duplicates } = duplicateKeys(segments)
  assert.deepEqual(duplicates, [], 'unique across kinds: ' + JSON.stringify(keys))
  assert.deepEqual(keys, [
    'phase-0',
    'idle-1',
    'tool-2',
    'idle-3',
    'tool-4',
    'think-5'
  ])
})

test('a running call keeps its key while the slice grows', () => {
  const entry = {
    kind: 'tool',
    ms: 5000,
    tool: { tool: 'docker_build', status: 'running', duration_ms: 0 }
  }
  // What `describeSegment` returns for a call in flight: the family of the tool
  // plus the flags of the status.
  const visual = { ...toolVisual(entry.tool), running: true, status: 'running' }
  const growing = composeSegment(entry, 1, { width: '8%', leftPct: 10, spanPct: 8 }, visual)
  const grown = composeSegment(entry, 1, { width: '42%', leftPct: 10, spanPct: 42 }, visual)
  assert.equal(growing.key, grown.key, 'the identity survives the geometry change')
  assert.equal(growing.classes, grown.classes, 'and it stays the same family colour')
  assert.equal(grown.running, true)
  assert.equal(grown.categoryKey, 'run')
})

test('a missing kind or visual never renders an undefined key', () => {
  assert.equal(composeSegment({ ms: 1 }, 0, geometry(0), null).key, 'slice-0')
  assert.equal(composeSegment({ ms: 1 }, 0, geometry(0), null).categoryKey, 'other')
  assert.equal(sliceKey(undefined, 3), 'slice-3')
})

test('the component composes every slice through the shared helper', () => {
  // Static guard: the two builders must not spread the visual themselves, the
  // order inside `composeSegment` is the fix.
  assert.match(SFC, /import \{ composeSegment \} from '\.\.\/\.\.\/utils\/turnTimeline\.js'/)
  assert.match(SFC, /return composeSegment\(entry, index, geometry, this\.describeSegment\(entry\)\)/)
  assert.equal(
    (SFC.match(/this\.sliceSegment\(/g) || []).length,
    2,
    'both the timed and the reconstructed waterfall use it'
  )
  assert.ok(
    !/\.\.\.this\.describeSegment\(/.test(SFC),
    'no builder spreads the family visual into the segment'
  )
})
