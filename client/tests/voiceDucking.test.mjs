/**
 * Tests for the noise rules of the voice call.
 *
 * Two guarantees, both of them user-visible and both of them regressed at least
 * once in this project:
 *
 * 1. **The volume never goes down.** The assistant speaks at a constant level;
 *    background noise must not attenuate the answer (it used to drop to 35 % and
 *    sounded broken).
 * 2. **Noise never interrupts, but a voice always can.** A recognizer no longer
 *    vetoes interruption: while TTS plays it mostly transcribes the assistant
 *    itself, so relying on it made the call impossible to cut.
 *
 *   node tests/voiceDucking.test.mjs
 */
import assert from 'node:assert/strict'
import {
  DUCK_HOLD_MS,
  DUCK_RESTORE_MS,
  DUCK_VOLUME,
  LEVEL_INTERRUPT_MS,
  createNoiseDucker,
  isNoiseLevel,
  micMonitoringAllowed,
  noiseThreshold,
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
  let seq = 0
  let timers = []
  return {
    now: () => now,
    setTimer: (fn, ms) => {
      const id = ++seq
      timers.push({ id, at: now + ms, fn })
      return id
    },
    clearTimer: id => {
      timers = timers.filter(timer => timer.id !== id)
    },
    advance(ms) {
      const target = now + ms
      let guard = 0
      for (;;) {
        const due = timers
          .filter(timer => timer.at <= target)
          .sort((a, b) => a.at - b.at)[0]
        if (!due) break
        timers = timers.filter(timer => timer.id !== due.id)
        now = due.at
        due.fn()
        if (++guard > 200) throw new Error('timer loop')
      }
      now = target
    },
    pending: () => timers.length
  }
}

await test('the assistant always speaks at full volume', () => {
  assert.equal(DUCK_VOLUME, 1)
  const clock = fakeClock()
  const applied = []
  const ducker = createNoiseDucker({
    now: clock.now,
    setTimer: clock.setTimer,
    clearTimer: clock.clearTimer,
    apply: volume => applied.push(volume)
  })
  assert.equal(ducker.volume(), 1)
  // A loud room: the state changes, the volume does not.
  ducker.noise(40, 10)
  clock.advance(DUCK_HOLD_MS)
  ducker.noise(40, 10)
  assert.equal(ducker.volume(), 1, 'noise must not lower the volume')
  assert.ok(applied.every(volume => volume === 1), `applied ${applied.join(',')}`)
})

await test('a room must be louder than the learned ambient level to be noise', () => {
  assert.equal(noiseThreshold(0), 16)
  assert.equal(noiseThreshold(20), 26)
  assert.equal(isNoiseLevel(15, 0), false)
  assert.equal(isNoiseLevel(17, 0), true)
  assert.equal(isNoiseLevel(24, 20), false)
})

await test('a muted microphone is never monitored', () => {
  assert.equal(micMonitoringAllowed({ muted: true, sessionStatus: 'active' }), false)
  assert.equal(micMonitoringAllowed({ muted: false, sessionStatus: 'ended' }), false)
  assert.equal(micMonitoringAllowed({ muted: false, sessionStatus: 'active' }), true)
})

await test('a voice above the floor interrupts even with a recognizer running', () => {
  // The recognizer used to veto this, which is what made barge-in impossible
  // while the assistant was speaking (it transcribes its own voice).
  assert.equal(
    shouldInterruptFromLevel({
      level: 42,
      ambientLevel: 12,
      loudMs: LEVEL_INTERRUPT_MS,
      hasRecognition: true
    }),
    true
  )
})

await test('noise and spikes never interrupt', () => {
  // A fan at the room floor + 6: audible, never a voice.
  assert.equal(shouldInterruptFromLevel({ level: 18, ambientLevel: 12, loudMs: 4000 }), false)
  // A door slam: loud, too short.
  assert.equal(shouldInterruptFromLevel({ level: 60, ambientLevel: 12, loudMs: 120 }), false)
  // A quiet voice far from the microphone.
  assert.equal(shouldInterruptFromLevel({ level: 24, ambientLevel: 12, loudMs: 3000 }), false)
})

await test('the constant volume survives noise, quiet and the end of the episode', () => {
  const clock = fakeClock()
  const applied = []
  const ducker = createNoiseDucker({
    now: clock.now,
    setTimer: clock.setTimer,
    clearTimer: clock.clearTimer,
    apply: volume => applied.push(volume)
  })
  // Quiet samples are ignored entirely.
  ducker.noise(4, 2)
  assert.equal(applied.length, 0)
  // A sustained noise episode marks the room as noisy but keeps volume at 1.
  ducker.noise(30, 10)
  clock.advance(DUCK_HOLD_MS)
  ducker.noise(30, 10)
  assert.equal(ducker.isDucked(), true)
  assert.equal(ducker.volume(), 1)
  // Quiet again: the episode ends, the volume never moved.
  clock.advance(DUCK_RESTORE_MS)
  assert.equal(ducker.isDucked(), false)
  assert.equal(ducker.volume(), 1)
  assert.ok(applied.every(volume => volume === 1), `applied ${applied.join(',')}`)
})

await test('real speech ends the noise episode immediately', () => {
  const clock = fakeClock()
  const ducker = createNoiseDucker({
    now: clock.now,
    setTimer: clock.setTimer,
    clearTimer: clock.clearTimer
  })
  ducker.noise(30, 10)
  clock.advance(DUCK_HOLD_MS)
  ducker.noise(30, 10)
  assert.equal(ducker.isDucked(), true)
  assert.equal(ducker.speech(), 1)
  assert.equal(ducker.isDucked(), false)
  assert.equal(ducker.volume(), 1)
})

await test('more noise postpones the end of the episode instead of cutting it', () => {
  const clock = fakeClock()
  const ducker = createNoiseDucker({
    now: clock.now,
    setTimer: clock.setTimer,
    clearTimer: clock.clearTimer
  })
  ducker.noise(30, 10)
  clock.advance(DUCK_HOLD_MS)
  ducker.noise(30, 10)
  // Noise keeps arriving: the restore is repeatedly postponed.
  clock.advance(DUCK_RESTORE_MS - 100)
  ducker.noise(30, 10)
  clock.advance(DUCK_RESTORE_MS - 100)
  assert.equal(ducker.isDucked(), true)
  assert.equal(ducker.volume(), 1)
})

await test('reset clears the pending timer and keeps the volume constant', () => {
  const clock = fakeClock()
  const applied = []
  const ducker = createNoiseDucker({
    now: clock.now,
    setTimer: clock.setTimer,
    clearTimer: clock.clearTimer,
    apply: volume => applied.push(volume)
  })
  ducker.noise(30, 10)
  clock.advance(DUCK_HOLD_MS)
  ducker.noise(30, 10)
  assert.equal(clock.pending(), 1)
  ducker.reset()
  assert.equal(clock.pending(), 0)
  assert.equal(ducker.isDucked(), false)
  assert.equal(ducker.volume(), 1)
  assert.ok(applied.every(volume => volume === 1))
})

await test('a broken volume sink never breaks the call', () => {
  const clock = fakeClock()
  const ducker = createNoiseDucker({
    now: clock.now,
    setTimer: clock.setTimer,
    clearTimer: clock.clearTimer,
    apply: () => { throw new Error('no player') }
  })
  ducker.noise(30, 10)
  clock.advance(DUCK_HOLD_MS)
  assert.doesNotThrow(() => ducker.noise(30, 10))
  assert.equal(ducker.volume(), 1)
})

if (failed) {
  console.error(`\n${failed} voice ducking test(s) failed`)
  process.exit(1)
}
