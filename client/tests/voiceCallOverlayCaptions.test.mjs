/**
 * Tests for the voice call caption list rules (newest first + scroll anchoring).
 *
 *   node tests/voiceCallOverlayCaptions.test.mjs
 */
import assert from 'node:assert/strict'
import {
  captionList,
  captionScrollTarget,
  captionsSignature
} from '../src/utils/voice/captions.js'

let failed = 0

async function test(name, fn) {
  try {
    await fn()
    console.log(`ok - ${name}`)
  } catch (err) {
    failed++
    console.error(`not ok - ${name}`)
    console.error(`  ${err.message}`)
  }
}

const user = { doc_id: 'u1', role: 'user', content: 'what is the status?' }
const reply = { doc_id: 'a1', role: 'assistant', content: 'Two tasks are open.' }
const tool = { doc_id: 't1', role: 'tool', content: 'tool output' }
const empty = { doc_id: 'a2', role: 'assistant', content: '   ' }

await test('lists the newest exchange first', () => {
  const list = captionList([user, reply])
  assert.deepEqual(
    list.map(message => message.doc_id),
    ['a1', 'u1']
  )
})

await test('keeps only conversational turns with text', () => {
  const list = captionList([tool, user, empty, reply])
  assert.deepEqual(
    list.map(message => message.doc_id),
    ['a1', 'u1']
  )
})

await test('does not mutate the chronological messages', () => {
  const messages = [user, reply]
  captionList(messages)
  assert.deepEqual(
    messages.map(message => message.doc_id),
    ['u1', 'a1']
  )
})

await test('handles missing input', () => {
  assert.deepEqual(captionList(), [])
  assert.deepEqual(captionList(null), [])
})

await test('signature changes when a message is inserted at the top', () => {
  const before = captionList([user, reply])
  const after = captionList([user, reply, { doc_id: 'u2', role: 'user', content: 'and?' }])
  assert.notEqual(captionsSignature(before), captionsSignature(after))
})

await test('signature follows a growing answer and the interim text', () => {
  const short = captionList([user, reply])
  const long = captionList([user, { ...reply, content: 'Two tasks are open, one is late.' }])
  assert.notEqual(captionsSignature(short), captionsSignature(long))
  assert.notEqual(captionsSignature(short), captionsSignature(short, 'and'))
  assert.equal(captionsSignature(short), captionsSignature(captionList([user, reply])))
})

await test('never moves the panel while the user is at the top', () => {
  assert.equal(captionScrollTarget({ scrollTop: 0, scrollHeight: 300, nextScrollHeight: 380 }), null)
  assert.equal(captionScrollTarget({ scrollHeight: 300, nextScrollHeight: 380 }), null)
})

await test('keeps the reading position when rows are inserted above', () => {
  assert.equal(
    captionScrollTarget({ scrollTop: 120, scrollHeight: 300, nextScrollHeight: 380 }),
    200
  )
})

await test('ignores a content shrink', () => {
  assert.equal(
    captionScrollTarget({ scrollTop: 120, scrollHeight: 300, nextScrollHeight: 260 }),
    120
  )
})

if (failed) {
  console.error(`\n${failed} voice call caption test(s) failed`)
  process.exit(1)
}
