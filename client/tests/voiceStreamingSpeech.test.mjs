/**
 * Tests for the incremental sentence stream used by the fluent voice call.
 *
 *   node tests/voiceStreamingSpeech.test.mjs
 */
import assert from 'node:assert/strict'
import {
  createSpeechStream,
  takeSpeakableSentences
} from '../src/utils/voice/streamingSpeech.js'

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

await test('waits for the sentence ending instead of speaking a fragment', () => {
  assert.deepEqual(takeSpeakableSentences('Hola, estoy pens'), { chunks: [], rest: 'Hola, estoy pens' })
  assert.deepEqual(takeSpeakableSentences('Hola. ¿Qué tal?'), {
    chunks: ['Hola.', '¿Qué tal?'],
    rest: ''
  })
})

await test('keeps the unfinished tail for the next token', () => {
  assert.deepEqual(takeSpeakableSentences('Primera frase. Segunda en cu'), {
    chunks: ['Primera frase.'],
    rest: ' Segunda en cu'
  })
})

await test('final flushes the tail even without punctuation', () => {
  assert.deepEqual(takeSpeakableSentences('Primera frase. Y ahora', { final: true }), {
    chunks: ['Primera frase. Y ahora'],
    rest: ''
  })
})

await test('long sentences are split into engine friendly chunks', () => {
  const long = `${'palabra '.repeat(60)}.`
  const { chunks } = takeSpeakableSentences(long)
  assert.ok(chunks.length > 1)
  assert.ok(chunks.every(chunk => chunk.length <= 220))
})

await test('the stream speaks every completed sentence exactly once', () => {
  const stream = createSpeechStream()
  assert.deepEqual(stream.update('Hola'), [])
  assert.deepEqual(stream.update('Hola. ¿Cómo'), ['Hola.'])
  assert.deepEqual(stream.update('Hola. ¿Cómo estás?'), ['¿Cómo estás?'])
  // Re-sending the accumulated content must not repeat anything.
  assert.deepEqual(stream.update('Hola. ¿Cómo estás?'), [])
})

await test('the stream finishes the incomplete sentence only once', () => {
  const stream = createSpeechStream()
  stream.update('Estoy revisando. La respuesta')
  assert.deepEqual(stream.finish('Estoy revisando. La respuesta es sí.'), [
    'La respuesta es sí.'
  ])
  assert.deepEqual(stream.finish('Estoy revisando. La respuesta es sí.'), [])
})

await test('the safety cap stops a monologue and keeps the rest in the chat', () => {
  const stream = createSpeechStream({ maxSentences: 2 })
  const emitted = stream.update('Uno. Dos. Tres. Cuatro.')
  assert.deepEqual(emitted, ['Uno.', 'Dos.'])
  assert.equal(stream.isCapped(), true)
  assert.deepEqual(stream.update('Uno. Dos. Tres. Cuatro. Cinco.'), [])
})

await test('markdown is never spoken but the answer keeps advancing', () => {
  const stream = createSpeechStream()
  assert.deepEqual(stream.update('**Hola**. '), ['Hola.'])
  assert.deepEqual(stream.update('**Hola**. ¿Qué tal?'), ['¿Qué tal?'])
})

await test('a reset starts a new turn without previous text', () => {
  const stream = createSpeechStream()
  stream.update('Uno.')
  stream.reset()
  assert.deepEqual(stream.update('Dos.'), ['Dos.'])
})

if (failed) {
  console.error(`\n${failed} test(s) failed`)
  process.exit(1)
}
console.log('\nall streaming speech tests passed')
