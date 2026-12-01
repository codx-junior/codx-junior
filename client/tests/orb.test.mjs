/**
 * Motion rules of the assistant orb (`src/utils/voice/orb.js`).
 *
 * The contract: the orb pulses when the user's words are detected and while the
 * assistant speaks. A muted microphone only removes the "hearing" half — the
 * assistant keeps working, so it keeps being shown as thinking/speaking.
 *
 *   node tests/orb.test.mjs
 */
import assert from 'node:assert/strict'
import {
  HEARING_LEVEL,
  isHearing,
  orbBarsActive,
  orbMood,
  orbPulses
} from '../src/utils/voice/orb.js'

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

await test('hearing is words or a voice above the quiet room', () => {
  assert.equal(isHearing({ interim: 'what is the status' }), true)
  assert.equal(isHearing({ level: HEARING_LEVEL }), true)
  assert.equal(isHearing({ level: HEARING_LEVEL - 1 }), false)
  assert.equal(isHearing({ interim: '   ', level: 0 }), false)
  assert.equal(isHearing(), false)
})

await test('the orb pulses when it hears the user', () => {
  const hearing = orbMood({ status: 'listening', interim: 'open the board' })
  assert.equal(hearing, 'hearing')
  assert.equal(orbPulses(hearing), true)
  assert.equal(orbBarsActive(hearing), true)
  // A loud voice without words yet is hearing too.
  assert.equal(orbMood({ status: 'listening', level: 40 }), 'hearing')
})

await test('the orb pulses when the assistant speaks', () => {
  const speaking = orbMood({ status: 'speaking' })
  assert.equal(speaking, 'speaking')
  assert.equal(orbPulses(speaking), true)
  assert.equal(orbBarsActive(speaking), true)
})

await test('the orb keeps showing the assistant while the mic is muted', () => {
  // Speaking is the assistant's own work: mute must not hide it.
  assert.equal(orbMood({ status: 'speaking', muted: true }), 'speaking')
  assert.equal(orbPulses(orbMood({ status: 'speaking', muted: true })), true)
  assert.equal(orbMood({ status: 'thinking', muted: true }), 'working')
  assert.equal(orbMood({ responding: true, muted: true }), 'working')
})

await test('a muted idle call is muted, not listening', () => {
  const mood = orbMood({ status: 'listening', muted: true })
  assert.equal(mood, 'muted')
  assert.equal(orbPulses(mood), false)
  assert.equal(orbBarsActive(mood), false)
})

await test('waiting for the user only breathes, it does not pulse', () => {
  const idle = orbMood({ status: 'listening' })
  assert.equal(idle, 'listening')
  assert.equal(orbPulses(idle), false)
  assert.equal(orbMood({ status: 'idle' }), 'ready')
  assert.equal(orbMood({ status: 'error' }), 'error')
})

if (failed) {
  console.error(`\n${failed} orb test(s) failed`)
  process.exit(1)
}
