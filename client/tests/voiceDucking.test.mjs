/**
 * Tests for the noise ducking rules of the voice call.
 *
 * Noise must lower the assistant's own volume and let the answer continue; only
 * real user speech (a recognizer hit) may interrupt it. A muted microphone is
 * never monitored, so noise cannot start a turn either.
 *
 *   node tests/voiceDucking.test.mjs
 */
import assert from 'node:assert/strict'
import {
  DUCK_HOLD_MS,
  DUCK_RESTORE_MS,
  DUCK_VOLUME,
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

function makeDucker() {
  const clock = fakeClock()
  const applied = []
  const ducker = createNoiseDucker({
    now: clock.now,
    setTimer: clock.setTimer,
    clearTimer: clock.clearTimer,
    apply: volume => applied.push(volume)
  })
  return { clock, applied, ducker }
}

// ── rules ────────────────────────────────────────────────────────────────

await test('a room must be louder than the learned ambient level to be noise', () => {
  assert.equal(noiseThreshold(0), 16)
  assert.equal(noiseThreshold(20), 26)
  assert.equal(isNoiseLevel(15, 0), false)
  assert.equal(isNoiseLevel(16, 0), true)
  assert.equal(isNoiseLevel(25, 20), false)
  assert.equal(isNoiseLevel(26, 20), true)
  assert.equal(isNoiseLevel(undefined, 10), false)
})

await test('a muted microphone is never monitored', () => {
  assert.equal(micMonitoringAllowed({ muted: true, sessionStatus: 'active' }), false)
  assert.equal(micMonitoringAllowed({ muted: false, sessionStatus: 'active' }), true)
  assert.equal(micMonitoringAllowed({ muted: false, sessionStatus: 'ended' }), false)
  // Noise with the mic muted: no listener, so no turn and no interruption.
  assert.equal(micMonitoringAllowed({ muted: true, sessionStatus: 'ended' }), false)
})

await test('noise never interrupts when a recognizer can identify speech', () => {
  assert.equal(
    shouldInterruptFromLevel({ level: 99, ambientLevel: 0, hasRecognition: true, loudMs: 60000 }),
    false
  )
})

await test('without a recognizer only a loud sustained signal interrupts', () => {
  assert.equal(
    shouldInterruptFromLevel({ level: 46, ambientLevel: 0, hasRecognition: false, loudMs: 300 }),
    false
  )
  assert.equal(
    shouldInterruptFromLevel({ level: 46, ambientLevel: 0, hasRecognition: false, loudMs: 900 }),
    true
  )
  // Loud for long, but not loud enough to be a voice: still no interruption.
  assert.equal(
    shouldInterruptFromLevel({ level: 22, ambientLevel: 0, hasRecognition: false, loudMs: 5000 }),
    false
  )
  // Below the noise threshold: nothing happens at all.
  assert.equal(
    shouldInterruptFromLevel({ level: 12, ambientLevel: 8, hasRecognition: false, loudMs: 5000 }),
    false
  )
})

// ── ducker ───────────────────────────────────────────────────────────────

await test('starts at the normal volume and ignores quiet samples', () => {
  const { ducker, applied } = makeDucker()
  assert.equal(ducker.volume(), 1)
  assert.equal(ducker.isDucked(), false)
  ducker.noise(10, 4)
  assert.equal(ducker.isDucked(), false)
  assert.deepEqual(applied, [])
})

await test('a loud noise ducks instead of stopping the answer', () => {
  const { ducker, clock, applied } = makeDucker()
  ducker.noise(30, 10)
  assert.deepEqual(applied, [], 'a single spike must not duck')
  clock.advance(DUCK_HOLD_MS)
  ducker.noise(30, 10)
  assert.equal(ducker.isDucked(), true)
  assert.deepEqual(applied, [DUCK_VOLUME], 'the volume is applied once')
  assert.equal(ducker.volume(), DUCK_VOLUME)
})

await test('sustained noise keeps ducking without spamming the volume', () => {
  const { ducker, clock, applied } = makeDucker()
  ducker.noise(30, 10)
  clock.advance(DUCK_HOLD_MS)
  for (let index = 0; index < 20; index++) {
    ducker.noise(30, 10)
    clock.advance(80)
  }
  assert.equal(ducker.isDucked(), true)
  assert.deepEqual(applied, [DUCK_VOLUME])
})

await test('the normal volume comes back once the room is quiet', () => {
  const { ducker, clock, applied } = makeDucker()
  ducker.noise(30, 10)
  clock.advance(DUCK_HOLD_MS)
  ducker.noise(30, 10)
  clock.advance(DUCK_RESTORE_MS - 10)
  assert.equal(ducker.isDucked(), true)
  clock.advance(20)
  assert.equal(ducker.isDucked(), false)
  assert.equal(ducker.volume(), 1)
  assert.deepEqual(applied, [DUCK_VOLUME, 1])
  assert.equal(clock.pending(), 0, 'no timer is left behind')
})

await test('more noise postpones the restore instead of cutting it', () => {
  const { ducker, clock } = makeDucker()
  ducker.noise(30, 10)
  clock.advance(DUCK_HOLD_MS)
  ducker.noise(30, 10)
  clock.advance(DUCK_RESTORE_MS - 100)
  ducker.noise(32, 10)
  clock.advance(DUCK_RESTORE_MS - 100)
  assert.equal(ducker.isDucked(), true)
  clock.advance(200)
  assert.equal(ducker.isDucked(), false)
})

await test('real speech restores the volume immediately', () => {
  const { ducker, clock, applied } = makeDucker()
  ducker.noise(30, 10)
  clock.advance(DUCK_HOLD_MS)
  ducker.noise(30, 10)
  assert.equal(ducker.isDucked(), true)
  ducker.speech()
  assert.equal(ducker.isDucked(), false)
  assert.equal(ducker.volume(), 1)
  assert.deepEqual(applied, [DUCK_VOLUME, 1])
  assert.equal(clock.pending(), 0)
})

await test('restore is idempotent and reset clears the pending timer', () => {
  const { ducker, clock, applied } = makeDucker()
  ducker.noise(30, 10)
  clock.advance(DUCK_HOLD_MS)
  ducker.noise(30, 10)
  ducker.restore()
  ducker.restore()
  assert.deepEqual(applied, [DUCK_VOLUME, 1])
  ducker.noise(30, 10)
  clock.advance(DUCK_HOLD_MS)
  ducker.noise(30, 10)
  assert.equal(clock.pending(), 1)
  ducker.reset()
  assert.equal(clock.pending(), 0)
  assert.equal(ducker.isDucked(), false)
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
  assert.equal(ducker.isDucked(), true)
})

if (failed) {
  console.error(`\n${failed} voice ducking test(s) failed`)
  process.exit(1)
}
