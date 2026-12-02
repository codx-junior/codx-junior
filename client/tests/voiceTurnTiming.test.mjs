/**
 * The browser half of the voice latency record.
 *
 * The server times its own stages, but `e2e` only becomes comparable with an
 * external engine when it starts at the instant the user stopped talking and
 * ends at the first audio frame actually heard. `createTurnTimer` collects
 * those marks and produces the body of
 * `POST /api/voice/sessions/{id}/latency`.
 *
 *   node tests/voiceTurnTiming.test.mjs
 */
import assert from 'node:assert/strict'

const { createTurnTimer, TURN_MARKS } = await import('../src/utils/voice/turnTiming.js')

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

/** A deterministic clock: `advance(ms)` moves it forward. */
function clock(start = 1000) {
  let value = start
  return {
    now: () => value,
    advance(ms) {
      value += ms
      return value
    }
  }
}

await test('a full turn reports e2e from the moment the user stopped talking', async () => {
  const time = clock()
  const timer = createTurnTimer({ now: time.now })
  timer.mark('utterance_end') // 1000
  time.advance(120) // the client posts the message and asks for the turn
  timer.mark('reply_start') // 1120
  time.advance(780) // the answer took shape and started to play
  timer.mark('first_audio') // 1900
  time.advance(3300) // the last sentence finished
  timer.mark('playback_end') // 5200

  const report = timer.report()
  assert.equal(report.e2e_ms, 900) // 1900 - 1000, the user's point of view
  assert.equal(report.tts_ttfa_ms, 780) // 1900 - 1120, from the request
  assert.equal(report.playback_ms, 3300) // 5200 - 1900
  assert.equal(report.interrupted, false)
})

await test('the first mark wins so a second sentence cannot move it', async () => {
  const time = clock()
  const timer = createTurnTimer({ now: time.now })
  timer.mark('utterance_end')
  time.advance(500)
  timer.mark('first_audio')
  const firstAudio = timer.get('first_audio')
  time.advance(500)
  timer.mark('first_audio') // sentence 2 must not re-time the turn
  assert.equal(timer.get('first_audio'), firstAudio)
})

await test('an interrupted turn reports how far it got', async () => {
  const time = clock()
  const timer = createTurnTimer({ now: time.now })
  timer.mark('utterance_end')
  time.advance(400)
  timer.mark('reply_start')
  time.advance(350)
  timer.mark('first_audio')
  timer.setInterrupted()
  assert.equal(timer.isInterrupted(), true)

  const report = timer.report()
  assert.equal(report.e2e_ms, 750)
  assert.equal(report.playback_ms, null) // never finished
  assert.equal(report.interrupted, true)
})

await test('a turn that was never heard reports nothing', async () => {
  const time = clock()
  const timer = createTurnTimer({ now: time.now })
  timer.mark('utterance_end')
  time.advance(200)
  timer.mark('reply_start')
  // The answer failed before any audio: nothing to measure, nothing to send.
  assert.equal(timer.report(), null)
})

await test('reset starts a new turn and drops the interrupted flag', async () => {
  const timer = createTurnTimer({ now: clock().now })
  timer.mark('utterance_end')
  timer.mark('first_audio')
  timer.setInterrupted()
  timer.reset()
  assert.equal(timer.get('utterance_end'), null)
  assert.equal(timer.get('first_audio'), null)
  assert.equal(timer.isInterrupted(), false)
  assert.equal(timer.report(), null)
})

await test('the marks are the four instants the server expects', async () => {
  assert.deepEqual([...TURN_MARKS], [
    'utterance_end',
    'reply_start',
    'first_audio',
    'playback_end'
  ])
})

if (failed) {
  console.error(`\n${failed} test(s) failed`)
  process.exit(1)
}
console.log('\nall turn-timing tests passed')
