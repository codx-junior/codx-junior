/**
 * Adaptive end-of-speech for the recorder engine.
 *
 * The capture used to commit an utterance after a fixed 1.4 s of silence
 * (`SILENCE_MS`), which is either too slow in a quiet room or too short next to
 * a fan. `createEndpointDetector` learns the noise floor of the room and scales
 * the silence window with the signal-to-noise ratio, which is the client side
 * of the server VAD (`api/codx/junior/voice/vad.py`).
 *
 *   node tests/voiceAdaptiveEndpoint.test.mjs
 */
import assert from 'node:assert/strict'

const { createEndpointDetector } = await import('../src/utils/voice/capture.js')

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

/** Feed `times` level readings, one every `step` ms, and return the last signal. */
function feed(detector, level, { from = 0, step = 100, times = 1 } = {}) {
  let signal = null
  for (let i = 0; i < times; i++) signal = detector.update(level, from + i * step)
  return signal
}

await test('a quiet room ends the turn in about a third of the old window', async () => {
  const detector = createEndpointDetector()
  feed(detector, 2, { times: 40 }) // the room: a whisper of background noise
  const onset = detector.update(30, 4000) // the user speaks up

  assert.equal(onset.speaking, true)
  // Old behaviour: 1400 ms. Clean voice must not wait that long any more.
  assert.ok(
    onset.silenceMs <= 600,
    `expected a short window, got ${onset.silenceMs} ms`
  )
  assert.equal(
    detector.update(1, 4000 + onset.silenceMs - 50).endpoint,
    false,
    'a pause shorter than the window must not close the turn'
  )
  assert.equal(
    detector.update(1, 4000 + onset.silenceMs + 20).endpoint,
    true,
    'once the window passes with no voice the turn closes'
  )
})

await test('a noisy room does not mistake its own noise for speech', async () => {
  const detector = createEndpointDetector()
  feed(detector, 14, { times: 60 }) // a fan / a café
  const signal = detector.update(18, 6000)

  assert.equal(
    signal.speaking,
    false,
    `noise at level 18 is below the learned threshold ${signal.threshold}`
  )
  assert.ok(signal.threshold > 18, 'the floor raised the threshold above the noise')
})

await test('voice barely above the noise keeps the long window', async () => {
  const detector = createEndpointDetector()
  feed(detector, 10, { times: 60 })
  const onset = detector.update(19, 8000)

  assert.equal(onset.speaking, true)
  assert.ok(
    onset.silenceMs >= 1300,
    `expected the tolerant window, got ${onset.silenceMs} ms`
  )
})

await test('reset starts a fresh utterance without losing the learned floor', async () => {
  const detector = createEndpointDetector()
  feed(detector, 2, { times: 40 })
  detector.update(30, 1000)
  const floorBefore = detector.getNoiseFloor()

  detector.reset(2000)
  const after = detector.update(2, 2000)

  assert.equal(after.speaking, false, 'a new utterance starts in silence')
  assert.ok(
    Math.abs(after.noiseFloor - floorBefore) < 1,
    'the room knowledge survives the reset'
  )
})

await test('a long answer keeps the microphone open while the user speaks', async () => {
  const detector = createEndpointDetector()
  feed(detector, 2, { times: 40 })
  let now = 3000
  let signal = detector.update(28, now)
  // 4 s of continuous speech, a reading every 100 ms.
  for (let i = 0; i < 40; i++) {
    now += 100
    signal = detector.update(28, now)
    assert.equal(signal.endpoint, false, 'speech must never close the turn')
  }
  assert.equal(signal.speaking, true)
})

if (failed) {
  console.error(`\n${failed} adaptive endpoint test(s) failed`)
  process.exit(1)
}
