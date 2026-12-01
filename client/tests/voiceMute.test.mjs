/**
 * Rules of the microphone mute (`src/utils/voice/mute.js`).
 *
 * The contract: muting the mic only affects the USER's microphone. The
 * assistant keeps answering and speaking; stopping it is a separate intent
 * (the stop command / the Stop button).
 *
 *   node tests/voiceMute.test.mjs
 */
import assert from 'node:assert/strict'
import {
  callAudioPolicy,
  createDeferredQueue,
  mutePlan,
  utteranceMode
} from '../src/utils/voice/mute.js'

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

await test('a muted microphone does not stop the assistant', () => {
  const policy = callAudioPolicy({ muted: true, sessionStatus: 'active', canSpeak: true })
  // The assistant keeps working and speaking...
  assert.equal(policy.answer, true)
  assert.equal(policy.speak, true)
  // ...only the microphone side is off.
  assert.equal(policy.listen, false)
  assert.equal(policy.monitorBargeIn, false)
})

await test('an unmuted call listens and monitors barge-in', () => {
  const policy = callAudioPolicy({ muted: false, sessionStatus: 'active', canSpeak: true })
  assert.deepEqual(policy, {
    answer: true,
    speak: true,
    listen: true,
    monitorBargeIn: true
  })
})

await test('mute is irrelevant once the call is not active', () => {
  assert.deepEqual(callAudioPolicy({ muted: true, sessionStatus: 'ended' }), {
    answer: false,
    speak: false,
    listen: false,
    monitorBargeIn: false
  })
})

await test('no speech engine means nothing to speak, muted or not', () => {
  assert.equal(callAudioPolicy({ muted: false, canSpeak: false }).speak, false)
  assert.equal(callAudioPolicy({ muted: true, canSpeak: false }).speak, false)
  // Answering still works: the answer is written in the chat.
  assert.equal(callAudioPolicy({ muted: true, canSpeak: false }).answer, true)
})

await test('a mute press during a live answer keeps the turn and its audio', () => {
  const plan = mutePlan({ muted: true, status: 'speaking', sessionStatus: 'active' })
  // Only the microphone side of the call changes.
  assert.equal(plan.pauseCapture, true)
  assert.equal(plan.monitorBargeIn, false)
  assert.equal(plan.restoreVolume, true)
  // ...the assistant is untouched: no playback stop, no cancelled turn.
  assert.equal(plan.stopPlayback, false)
  assert.equal(plan.cancelTurn, false)
  assert.equal(plan.keepPendingTranscript, true)
  assert.equal(plan.assistantBusy, true)
})

await test('unmuting resumes listening and delivers the kept words', () => {
  const plan = mutePlan({ muted: false, status: 'idle', sessionStatus: 'active' })
  assert.equal(plan.resumeCapture, true)
  assert.equal(plan.monitorBargeIn, true)
  assert.equal(plan.flushDeferred, true)
  // Still no impact on the answer.
  assert.equal(plan.stopPlayback, false)
  assert.equal(plan.cancelTurn, false)
})

await test('an utterance heard while muted is deferred, never a barge-in', () => {
  assert.equal(utteranceMode({ muted: true, responding: true, status: 'speaking' }), 'deferred')
  assert.equal(utteranceMode({ muted: true, responding: false, status: 'listening' }), 'deferred')
  // Without mute the normal barge-in rules apply again.
  assert.equal(utteranceMode({ muted: false, responding: true, status: 'speaking' }), 'barge_in')
  assert.equal(utteranceMode({ muted: false, responding: false, status: 'listening' }), 'immediate')
})

await test('the deferred queue keeps the text until it can be delivered', () => {
  const queue = createDeferredQueue()
  assert.equal(queue.size(), 0)
  assert.equal(queue.push('arregla el splash'), 1)
  // Empty text is not an utterance.
  assert.equal(queue.push('   '), 1)
  assert.equal(queue.push('y el audio del asistente'), 2)
  assert.deepEqual(queue.peekAll(), ['arregla el splash', 'y el audio del asistente'])
  // Taking the words does not lose them for the caller.
  assert.deepEqual(queue.takeAll(), ['arregla el splash', 'y el audio del asistente'])
  assert.equal(queue.size(), 0)
})

await test('a full queue merges the oldest words instead of dropping them', () => {
  const queue = createDeferredQueue({ limit: 2 })
  queue.push('uno')
  queue.push('dos')
  queue.push('tres')
  assert.equal(queue.size(), 2)
  assert.deepEqual(queue.takeAll(), ['uno dos', 'tres'])
})

if (failed) {
  console.error(`\n${failed} voice mute test(s) failed`)
  process.exit(1)
}
