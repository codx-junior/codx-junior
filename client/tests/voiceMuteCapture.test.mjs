/**
 * A mute press must never swallow what the user already said.
 *
 * The capture keeps the pending transcript when it pauses, and the mute press
 * asks for `pause({ flush: true })`, so the words are delivered even when the
 * microphone is stopped right after the recognizer produced them.
 *
 *   node tests/voiceMuteCapture.test.mjs
 */
import assert from 'node:assert/strict'

class FakeRecognition {
  constructor() {
    this.started = false
    this.stoppedWith = null
    FakeRecognition.instances.push(this)
  }

  start() {
    this.started = true
  }

  stop() {
    this.stoppedWith = 'stop'
  }

  abort() {
    this.stoppedWith = 'abort'
  }
}
FakeRecognition.instances = []

globalThis.SpeechRecognition = FakeRecognition
delete globalThis.webkitSpeechRecognition

const { createVoiceCapture } = await import('../src/utils/voice/capture.js')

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

/** Feed one final result into the fake recognizer of a capture. */
function emitFinal(recognition, text) {
  recognition.onresult({
    resultIndex: 0,
    results: [{ isFinal: true, length: 1, 0: { transcript: text } }]
  })
}

function newCapture(collect) {
  return createVoiceCapture({
    language: 'es-ES',
    onFinal: text => collect.finals.push(text),
    onInterim: text => collect.interims.push(text),
    onError: error => { throw error }
  })
}

await test('the text recognized before the mute press is delivered', async () => {
  const collect = { finals: [], interims: [] }
  const capture = newCapture(collect)
  await capture.start()
  const recognition = FakeRecognition.instances.at(-1)
  assert.equal(recognition.started, true)

  // The recognizer already produced a final result...
  emitFinal(recognition, 'arregla el splash del móvil')
  // ...and the user mutes the microphone before the debounce fires.
  capture.pause({ flush: true })

  assert.deepEqual(collect.finals, ['arregla el splash del móvil'])
})

await test('a pause for the assistant does not emit a half sentence, but keeps it', async () => {
  const collect = { finals: [], interims: [] }
  const capture = newCapture(collect)
  await capture.start()
  const recognition = FakeRecognition.instances.at(-1)

  emitFinal(recognition, 'pon el volumen')
  // The assistant starts speaking: the capture pauses without handing the turn
  // over (a barge-in would cut the answer).
  capture.pause()
  assert.deepEqual(collect.finals, [])

  // The mute press arrives right after the transcript: the text was kept and
  // is delivered now instead of being discarded.
  capture.pause({ flush: true })
  assert.deepEqual(collect.finals, ['pon el volumen'])
})

await test('a muted capture keeps the text for the next delivery', async () => {
  const collect = { finals: [], interims: [] }
  const capture = newCapture(collect)
  await capture.start()
  const recognition = FakeRecognition.instances.at(-1)

  emitFinal(recognition, 'y el audio del asistente')
  capture.pause({ flush: true })
  capture.pause({ flush: true })
  // Delivered exactly once: nothing is duplicated by a second mute press.
  assert.deepEqual(collect.finals, ['y el audio del asistente'])
})

await test('a mute press stops the recognizer gently, so the assistant keeps speaking', async () => {
  const collect = { finals: [], interims: [] }
  const capture = newCapture(collect)
  await capture.start()
  const recognition = FakeRecognition.instances.at(-1)

  capture.pause({ flush: true })

  // `stop()` ends the recognition alone; `abort()` would tear the audio session
  // down and cut the assistant's own voice (the reported "mute stops the
  // assistant" defect).
  assert.equal(recognition.stoppedWith, 'stop')
})

await test('a pause drops what the recognizer still emits instead of barging in', async () => {
  const collect = { finals: [], interims: [] }
  const capture = newCapture(collect)
  await capture.start()
  const recognition = FakeRecognition.instances.at(-1)

  emitFinal(recognition, 'sube el volumen')
  capture.pause({ flush: true })
  assert.deepEqual(collect.finals, ['sube el volumen'])

  // The handlers are detached: a late result cannot become a second turn nor
  // a barge-in on the answer the assistant is speaking now.
  assert.equal(recognition.onresult, null)
  assert.equal(recognition.onend, null)
  assert.deepEqual(collect.finals, ['sube el volumen'])
})

await test('ending the call still aborts the recognizer', async () => {
  const collect = { finals: [], interims: [] }
  const capture = newCapture(collect)
  await capture.start()
  const recognition = FakeRecognition.instances.at(-1)

  capture.stop()
  assert.equal(recognition.stoppedWith, 'abort')
})

if (failed) {
  console.error(`\n${failed} voice mute capture test(s) failed`)
  process.exit(1)
}
