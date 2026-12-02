/**
 * A spoken answer must sound like one person talking, not like a list of clips.
 *
 * These cases pin the three rules that make the difference between a fluent call
 * and a choppy one:
 *
 *  1. queuing a sentence never cancels the engine (the old `speak()`-per-sentence
 *     loop called `cancel()` before every sentence and left a 100-300 ms hole),
 *  2. the chunks of one sentence are handed to the engine in a single burst, so
 *     the engine's own queue plays them back to back,
 *  3. the server voice of the sentence ahead is requested while the current one
 *     is still playing, so a TTS round trip never lands inside the answer.
 *
 * `stop()` must still win: a barge-in resolves everything as "not played" and
 * cancels the engine exactly once.
 *
 *   node --test tests/voicePlayerQueue.test.mjs
 */
import assert from 'node:assert/strict'

const tick = () => new Promise(resolve => setTimeout(resolve, 0))

if (typeof URL.createObjectURL !== 'function') {
  URL.createObjectURL = () => 'blob:test'
}
if (typeof URL.revokeObjectURL !== 'function') {
  URL.revokeObjectURL = () => {}
}

class FakeUtterance {
  constructor(text) {
    this.text = text
    this.volume = 1
    this.done = false
    this.onstart = null
    this.onend = null
    this.onerror = null
  }
}

class FakeSynth {
  constructor() {
    this.spoken = []
    this.cancels = 0
    this.voices = [{ name: 'test-voice', lang: 'en-US', default: true }]
  }

  getVoices() {
    return this.voices
  }

  speak(utterance) {
    this.spoken.push(utterance)
  }

  cancel() {
    this.cancels += 1
  }
}

/** Install the browser globals the player reads, and return the fake engine. */
function useEngine() {
  const synth = new FakeSynth()
  globalThis.speechSynthesis = synth
  globalThis.SpeechSynthesisUtterance = FakeUtterance
  return synth
}

/** Fire `onstart` + `onend` on the oldest utterance the engine has not finished. */
function finishOldestUtterance(synth) {
  const next = synth.spoken.find(utterance => !utterance.done)
  assert.ok(next, 'expected an utterance in the engine queue')
  next.done = true
  next.onstart?.()
  next.onend?.()
  return next
}

/** Fire `onstart` + `onend` on every utterance the engine has not finished. */
function finishAllUtterances(synth) {
  for (const utterance of synth.spoken) {
    if (utterance.done) continue
    utterance.done = true
    utterance.onstart?.()
    utterance.onend?.()
  }
}

const { createVoicePlayer } = await import('../src/utils/voice/player.js')
// ---------------------------------------------------------------------------
// 1. Continuity between two sentences of the same answer.
// ---------------------------------------------------------------------------
{
  const synth = useEngine()
  const player = createVoicePlayer()
  const first = player.enqueue('The first sentence of the answer.')
  await tick()
  assert.equal(synth.spoken.length, 1, 'the first sentence is handed to the engine')

  const second = player.enqueue('And the second sentence.')
  await tick()
  assert.equal(
    synth.spoken.length,
    1,
    'the second sentence waits for the first, it does not interrupt it'
  )
  assert.equal(synth.cancels, 0, 'queuing a sentence never cancels the engine')

  finishOldestUtterance(synth)
  await tick()
  assert.equal(synth.spoken.length, 2, 'the second sentence starts as the first ends')
  assert.equal(
    synth.cancels,
    0,
    'no cancel between the sentences: the engine plays them back to back'
  )

  finishOldestUtterance(synth)
  const results = await Promise.all([first, second])
  assert.deepEqual(
    results.map(result => result.played),
    [true, true],
    'both sentences were heard'
  )
  assert.equal(player.isSpeaking(), false, 'the player goes idle when the queue drains')
  console.log('ok - two sentences play back to back without cancelling the engine')
}

// ---------------------------------------------------------------------------
// 2. The chunks of ONE sentence go to the engine in a single burst.
// ---------------------------------------------------------------------------
{
  const synth = useEngine()
  const player = createVoicePlayer()
  const long = `${'a'.repeat(140)}. ${'b'.repeat(140)}.`
  const pending = player.enqueue(long)
  await tick()
  assert.equal(
    synth.spoken.length,
    2,
    'both chunks are queued in the engine before the first one ends (gapless)'
  )
  finishOldestUtterance(synth)
  finishOldestUtterance(synth)
  assert.equal((await pending).played, true)
  console.log('ok - the chunks of one sentence are played without a hole between them')
}

// ---------------------------------------------------------------------------
// 3. Barge-in: stop() cancels once and reports the sentences as not played.
// ---------------------------------------------------------------------------
{
  const synth = useEngine()
  const player = createVoicePlayer()
  const first = player.enqueue('A sentence the user will talk over.')
  await tick()
  const second = player.enqueue('A sentence that must never be heard.')
  await tick()

  player.stop()
  const results = await Promise.all([first, second])
  assert.deepEqual(
    results.map(result => result.played),
    [false, false],
    'an interrupted sentence is reported as not played, not as an error'
  )
  assert.equal(synth.cancels, 1, 'stop cancels the engine exactly once')
  assert.equal(player.isSpeaking(), false)
  assert.equal(player.queued(), 0, 'the queue is dropped on stop')
  console.log('ok - a barge-in cancels once and reports what was never heard')
}

// ---------------------------------------------------------------------------
// 4. Server voice: the sentence ahead is synthesized while this one plays.
// ---------------------------------------------------------------------------
{
  useEngine()
  const played = []
  globalThis.Audio = class {
    constructor(url) {
      this.url = url
      this.volume = 1
    }

    play() {
      played.push(this.url)
      return Promise.resolve()
    }

    pause() {}
  }

  const player = createVoicePlayer()
  const requested = []
  const serverAudio = async text => {
    requested.push(text)
    return new Blob([new Uint8Array(12)])
  }

  const first = player.enqueue('First sentence.', { serverAudio })
  await tick()
  await tick()
  assert.deepEqual(requested, ['First sentence.'], 'the first sentence is synthesized at once')

  player.enqueue('Second sentence.', { serverAudio })
  await tick()
  await tick()
  assert.deepEqual(
    requested,
    ['First sentence.', 'Second sentence.'],
    'the next sentence is synthesized while the current one is still playing'
  )
  assert.equal(played.length, 1, 'the audio element is playing the first sentence')

  player.stop()
  assert.equal((await first).played, false)
  console.log('ok - server audio is prefetched one sentence ahead')
}

// ---------------------------------------------------------------------------
// 5. A standalone phrase (filler / progress) still takes over the channel.
// ---------------------------------------------------------------------------
{
  const synth = useEngine()
  const player = createVoicePlayer()
  const answer = player.enqueue('The answer that is being spoken right now.')
  await tick()

  const phrase = player.speak('One moment.')
  await tick()
  assert.ok(synth.cancels >= 1, 'a standalone phrase takes over the audio channel')
  assert.equal(
    (await answer).played,
    false,
    'the interrupted answer is not reported as spoken'
  )

  finishAllUtterances(synth)
  assert.equal((await phrase).played, true)
  console.log('ok - speak() still replaces the answer for a standalone phrase')
}

console.log('# all player queue tests passed')
