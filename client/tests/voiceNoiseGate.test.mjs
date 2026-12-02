/**
 * Tests for the microphone noise gate.
 *
 * The gate is what makes the call usable in a real room: without it a fan, an
 * air conditioner or a keyboard is reported at the same level as a voice, so the
 * assistant ducks its own volume (now removed) or the turn opens by itself. With
 * it, everything below the learned floor is `0` and a voice above the floor
 * opens in about 200 ms.
 *
 *   node tests/voiceNoiseGate.test.mjs
 */
import assert from 'node:assert/strict'
import {
  GATE_HOLD_MS,
  GATE_MARGIN,
  GATE_RELEASE_MS,
  LEVEL_INTERRUPT_MS,
  createNoiseGate,
  shouldInterruptFromLevel
} from '../src/utils/voice/ducking.js'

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

function fakeClock() {
  let now = 0
  return {
    now: () => now,
    advance(ms) {
      now += ms
    }
  }
}

await test('the threshold sits a margin above the learned floor', () => {
  const gate = createNoiseGate({ now: () => 0 })
  assert.equal(gate.threshold(10), 18)
  // Never below the absolute minimum, even in a silent room.
  assert.equal(gate.threshold(0), 12)
})

await test('a fan never opens the gate', () => {
  const clock = fakeClock()
  const gate = createNoiseGate({ now: clock.now })
  // 3 s of room noise, 6 points above the floor: audible, not a voice.
  for (let i = 0; i < 37; i++) {
    assert.equal(gate.filter(16, 10), 0)
    clock.advance(80)
  }
  assert.equal(gate.isOpen(), false)
})

await test('a voice above the floor opens the gate and passes the level', () => {
  const clock = fakeClock()
  const gate = createNoiseGate({ now: clock.now })
  assert.equal(gate.filter(40, 10), 0, 'the first frame only starts the timer')
  clock.advance(GATE_HOLD_MS)
  assert.equal(gate.filter(40, 10), 40)
  assert.equal(gate.isOpen(), true)
})

await test('a door slam is too short to open the gate', () => {
  const clock = fakeClock()
  const gate = createNoiseGate({ now: clock.now })
  gate.filter(60, 10)
  clock.advance(120)
  gate.filter(60, 10)
  assert.equal(gate.isOpen(), false)
  // Back to the room noise: the timer must not accumulate across spikes.
  clock.advance(GATE_RELEASE_MS)
  assert.equal(gate.filter(14, 10), 0)
  assert.equal(gate.isOpen(), false)
})

await test('the gate stays open between syllables and closes after the release', () => {
  const clock = fakeClock()
  const gate = createNoiseGate({ now: clock.now })
  gate.filter(40, 10)
  clock.advance(GATE_HOLD_MS)
  assert.equal(gate.filter(40, 10), 40)
  // A 200 ms gap inside a sentence: still the same utterance (the gate stays
  // open and passes whatever arrives, it does not remember the loud sample).
  clock.advance(200)
  assert.ok(gate.filter(14, 10) > 0, 'a short gap must not close the gate')
  // Long silence closes it.
  clock.advance(GATE_RELEASE_MS)
  assert.equal(gate.filter(14, 10), 0)
  assert.equal(gate.isOpen(), false)
})

await test('reset closes the gate', () => {
  const clock = fakeClock()
  const gate = createNoiseGate({ now: clock.now })
  gate.filter(40, 10)
  clock.advance(GATE_HOLD_MS)
  assert.equal(gate.filter(40, 10), 40)
  gate.reset()
  assert.equal(gate.isOpen(), false)
  assert.equal(gate.filter(14, 10), 0)
})

await test('the gated signal is what decides an interruption', () => {
  const clock = fakeClock()
  const gate = createNoiseGate({ now: clock.now })
  const ambient = 12
  const margin = GATE_MARGIN
  // Room noise, sustained for seconds: gated to 0, so it can never interrupt.
  let loudMs = 0
  for (let i = 0; i < 40; i++) {
    const gated = gate.filter(ambient + margin - 2, ambient)
    if (gated) loudMs += 80
    clock.advance(80)
    assert.equal(
      shouldInterruptFromLevel({ level: gated, ambientLevel: ambient, loudMs }),
      false
    )
  }
  // A real voice starts: the gate opens and half a second later the turn is his.
  loudMs = 0
  for (let i = 0; i < 12; i++) {
    const gated = gate.filter(ambient + 22, ambient)
    if (gated) loudMs += 80
    const interrupts = shouldInterruptFromLevel({
      level: gated,
      ambientLevel: ambient,
      loudMs
    })
    if (interrupts) {
      assert.ok(loudMs >= LEVEL_INTERRUPT_MS)
      return
    }
    clock.advance(80)
  }
  throw new Error('the voice never interrupted the assistant')
})

if (failed) {
  console.error(`\n${failed} noise gate test(s) failed`)
  process.exit(1)
}
