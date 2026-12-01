/**
 * Tests for the conversational filler rules (voice assistant).
 *
 *   node tests/voiceFiller.test.mjs
 */
import assert from 'node:assert/strict'
import {
  DEFAULT_FILLERS,
  FILLER_DELAY_MS,
  FILLER_MOMENTS,
  createFillerScheduler,
  defaultFillerSettings,
  fillerLanguage,
  fillerListFor,
  loadFillerSettings,
  normalizeFillerSettings,
  pickFiller,
  pickOpeningPhrase,
  saveFillerSettings,
  shouldSpeakFiller
} from '../src/utils/voice/filler.js'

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

/** Fake storage for the persistence tests. */
function fakeStorage(initial = null) {
  const data = new Map()
  if (initial !== null) data.set('codx-junior.voice.fillers', initial)
  return {
    getItem: key => (data.has(key) ? data.get(key) : null),
    setItem: (key, value) => data.set(key, String(value)),
    raw: key => data.get(key)
  }
}

/** Deterministic clock + timers so the threshold is testable. */
function fakeTimers(start = 1_000) {
  let clock = start
  let jobs = []
  let nextId = 1
  return {
    now: () => clock,
    setTimer: (fn, ms) => {
      const id = nextId++
      jobs.push({ id, at: clock + Math.max(0, ms), fn })
      return id
    },
    clearTimer: id => {
      jobs = jobs.filter(job => job.id !== id)
    },
    advance: ms => {
      clock += ms
      const due = jobs.filter(job => job.at <= clock).sort((a, b) => a.at - b.at)
      jobs = jobs.filter(job => job.at > clock)
      for (const job of due) job.fn()
    },
    pending: () => jobs.length
  }
}

await test('every default phrase is short and exists in both languages', () => {
  for (const family of Object.keys(DEFAULT_FILLERS)) {
    for (const moment of FILLER_MOMENTS) {
      const list = DEFAULT_FILLERS[family][moment]
      assert.ok(list.length >= 2, `${family}/${moment} needs variants`)
      for (const phrase of list) {
        assert.equal(
          phrase.split(/\s+/).filter(Boolean).length < 8,
          true,
          `${family}/${moment} phrase too long: ${phrase}`
        )
      }
    }
  }
})

await test('maps a speech language to its phrase family', () => {
  assert.equal(fillerLanguage('es-ES'), 'es')
  assert.equal(fillerLanguage('en-US'), 'en')
  assert.equal(fillerLanguage('de-DE'), 'en')
  assert.equal(fillerLanguage(''), 'en')
})

await test('normalizes to the defaults when nothing is stored', () => {
  const settings = defaultFillerSettings()
  assert.equal(settings.enabled, true)
  assert.deepEqual(settings.lists.es.thinking, DEFAULT_FILLERS.es.thinking)
  assert.deepEqual(settings.lists.en.resume, DEFAULT_FILLERS.en.resume)
})

await test('keeps the default of a moment the user did not touch', () => {
  const settings = normalizeFillerSettings({
    enabled: false,
    lists: { es: { thinking: ['  Lo miro.  ', '', '   '] } }
  })
  assert.equal(settings.enabled, false)
  assert.deepEqual(settings.lists.es.thinking, ['Lo miro.'])
  assert.deepEqual(settings.lists.es.greeting, DEFAULT_FILLERS.es.greeting)
  assert.deepEqual(settings.lists.en.thinking, DEFAULT_FILLERS.en.thinking)
})

await test('an emptied list silences that moment on purpose', () => {
  const settings = normalizeFillerSettings({ lists: { es: { action: [] } } })
  assert.deepEqual(settings.lists.es.action, [])
  assert.equal(pickFiller({ moment: 'action', language: 'es-ES', settings }), '')
  assert.deepEqual(
    fillerListFor(settings, 'action', 'es-ES'),
    []
  )
})

await test('picks a phrase of the requested moment', () => {
  const phrase = pickFiller({ moment: 'thinking', language: 'es-ES' })
  assert.ok(DEFAULT_FILLERS.es.thinking.includes(phrase), phrase)
})

await test('says nothing when the fillers are disabled', () => {
  const settings = normalizeFillerSettings({ enabled: false })
  assert.equal(pickFiller({ moment: 'greeting', language: 'es-ES', settings }), '')
})

await test('never repeats the phrase spoken before', () => {
  const list = DEFAULT_FILLERS.es.resume
  let last = ''
  for (const value of [0, 0.1, 0.5, 0.9, 0.99, 0]) {
    const next = pickFiller({
      moment: 'resume',
      language: 'es-ES',
      lastText: last,
      random: () => value
    })
    assert.ok(list.includes(next), next)
    assert.notEqual(next, last)
    last = next
  }
})

await test('opens the call with a greeting that is never the previous one', () => {
  const list = DEFAULT_FILLERS.es.greeting
  let last = ''
  for (const value of [0, 0.2, 0.5, 0.9, 0.99, 0]) {
    const phrase = pickOpeningPhrase({
      language: 'es-ES',
      lastText: last,
      random: () => value
    })
    assert.ok(list.includes(phrase), phrase)
    assert.notEqual(phrase, last)
    last = phrase
  }
})

await test('greets the same way when the call reconnects after a drop', () => {
  const list = DEFAULT_FILLERS.es.greeting
  const phrase = pickOpeningPhrase({ language: 'es', resumed: true, random: () => 0.4 })
  assert.ok(list.includes(phrase), phrase)
  assert.equal(
    pickOpeningPhrase({ language: 'es', resumed: true, lastText: phrase, random: () => 0 })
      === phrase,
    false
  )
})

await test('falls back to the resume phrases when the greeting list is empty', () => {
  const settings = normalizeFillerSettings({ lists: { es: { greeting: [] } } })
  const phrase = pickOpeningPhrase({
    language: 'es-ES',
    settings,
    resumed: true,
    random: () => 0
  })
  assert.ok(DEFAULT_FILLERS.es.resume.includes(phrase), phrase)
  // A brand new call with no greetings stays silent instead of inventing one.
  assert.equal(
    pickOpeningPhrase({ language: 'es-ES', settings, resumed: false }),
    ''
  )
})

await test('says no greeting when the fillers are switched off', () => {
  const settings = normalizeFillerSettings({ enabled: false })
  assert.equal(
    pickOpeningPhrase({ language: 'es-ES', settings, resumed: true }),
    ''
  )
})

await test('remembers a greeting spoken outside the gate', () => {
  const scheduler = createFillerScheduler()
  assert.equal(scheduler.remember('Estoy listo, dime.'), 'Estoy listo, dime.')
  assert.equal(scheduler.lastText, 'Estoy listo, dime.')
  // A blank value never overwrites what was heard.
  scheduler.remember('   ')
  assert.equal(scheduler.lastText, 'Estoy listo, dime.')
})

await test('repeats when the list only has one phrase', () => {
  const settings = normalizeFillerSettings({ lists: { es: { thinking: ['Lo miro.'] } } })
  const first = pickFiller({ moment: 'thinking', language: 'es', settings, random: () => 0 })
  const second = pickFiller({
    moment: 'thinking',
    language: 'es',
    settings,
    lastText: first,
    random: () => 0.7
  })
  assert.equal(second, 'Lo miro.')
})

await test('is silent while the answer is fast (~400 ms threshold)', () => {
  assert.equal(FILLER_DELAY_MS, 400)
  assert.equal(shouldSpeakFiller({ elapsedMs: 0 }), false)
  assert.equal(shouldSpeakFiller({ elapsedMs: 120 }), false)
  assert.equal(shouldSpeakFiller({ elapsedMs: 399 }), false)
  assert.equal(shouldSpeakFiller({ elapsedMs: 400 }), true)
  assert.equal(shouldSpeakFiller({ elapsedMs: 1_200 }), true)
  assert.equal(shouldSpeakFiller({ elapsedMs: 'nope' }), false)
})

await test('speaks the filler only once the delay has passed', () => {
  const timers = fakeTimers()
  const heard = []
  const scheduler = createFillerScheduler({
    onSpeak: (text, moment) => heard.push([text, moment]),
    now: timers.now,
    setTimer: timers.setTimer,
    clearTimer: timers.clearTimer
  })
  scheduler.nextTurn()
  assert.equal(scheduler.request({ moment: 'thinking', phrase: 'Lo miro.' }), true)
  timers.advance(200)
  assert.deepEqual(heard, [])
  timers.advance(300)
  assert.deepEqual(heard, [['Lo miro.', 'thinking']])
  assert.equal(scheduler.isSpoken(), true)
})

await test('a fast answer cancels the filler before it is spoken', () => {
  const timers = fakeTimers()
  const heard = []
  const scheduler = createFillerScheduler({
    onSpeak: text => heard.push(text),
    now: timers.now,
    setTimer: timers.setTimer,
    clearTimer: timers.clearTimer
  })
  scheduler.nextTurn()
  scheduler.request({ moment: 'thinking', phrase: 'Lo miro.' })
  timers.advance(120)
  assert.equal(scheduler.answerReady(), true)
  timers.advance(5_000)
  assert.deepEqual(heard, [])
  assert.equal(scheduler.isSpoken(), false)
})

await test('at most one filler per turn', () => {
  const timers = fakeTimers()
  const heard = []
  const scheduler = createFillerScheduler({
    onSpeak: text => heard.push(text),
    now: timers.now,
    setTimer: timers.setTimer,
    clearTimer: timers.clearTimer
  })
  scheduler.nextTurn()
  assert.equal(scheduler.request({ moment: 'thinking', phrase: 'Lo miro.' }), true)
  assert.equal(scheduler.request({ moment: 'action', phrase: 'Voy a ello.' }), false)
  timers.advance(500)
  assert.deepEqual(heard, ['Lo miro.'])
  // After it was spoken the turn is done, even for another moment.
  assert.equal(scheduler.request({ moment: 'action', phrase: 'Voy a ello.' }), false)
  assert.equal(scheduler.nextTurn() > 0, true)
  assert.equal(scheduler.request({ moment: 'action', phrase: 'Voy a ello.' }), true)
  timers.advance(500)
  assert.deepEqual(heard, ['Lo miro.', 'Voy a ello.'])
})

await test('an interruption cancels the filler and never replays it', () => {
  const timers = fakeTimers()
  const heard = []
  const scheduler = createFillerScheduler({
    onSpeak: text => heard.push(text),
    now: timers.now,
    setTimer: timers.setTimer,
    clearTimer: timers.clearTimer
  })
  const turn = scheduler.nextTurn()
  scheduler.request({ moment: 'thinking', phrase: 'Lo miro.', turnId: turn })
  scheduler.interrupt()
  timers.advance(5_000)
  assert.deepEqual(heard, [])
  assert.equal(scheduler.isPending(), false)
  // The interrupted turn can never speak again.
  assert.equal(
    scheduler.request({ moment: 'thinking', phrase: 'Lo miro.', turnId: turn }),
    false
  )
  scheduler.nextTurn()
  assert.equal(
    scheduler.request({ moment: 'resume', phrase: 'Sigo aquí.', turnId: turn }),
    false
  )
})

await test('ignores a stale turn id from a superseded request', () => {
  const timers = fakeTimers()
  const heard = []
  const scheduler = createFillerScheduler({
    onSpeak: text => heard.push(text),
    now: timers.now,
    setTimer: timers.setTimer,
    clearTimer: timers.clearTimer
  })
  const oldTurn = scheduler.nextTurn()
  scheduler.nextTurn()
  assert.equal(
    scheduler.request({ moment: 'thinking', phrase: 'Lo miro.', turnId: oldTurn }),
    false
  )
  timers.advance(1_000)
  assert.deepEqual(heard, [])
})

await test('persists the edited lists and reads them back', () => {
  const storage = fakeStorage()
  const saved = saveFillerSettings(
    { enabled: false, lists: { es: { thinking: ['Un segundo.'] } } },
    storage
  )
  assert.equal(saved.enabled, false)
  assert.ok(storage.raw('codx-junior.voice.fillers'))
  const loaded = loadFillerSettings(storage)
  assert.equal(loaded.enabled, false)
  assert.deepEqual(loaded.lists.es.thinking, ['Un segundo.'])
  assert.deepEqual(loaded.lists.es.greeting, DEFAULT_FILLERS.es.greeting)
})

await test('falls back to the defaults when the storage is broken', () => {
  const broken = fakeStorage('{not json')
  const loaded = loadFillerSettings(broken)
  assert.deepEqual(loaded.lists.es.thinking, DEFAULT_FILLERS.es.thinking)
  const throwing = {
    getItem() { throw new Error('blocked') },
    setItem() { throw new Error('blocked') }
  }
  assert.equal(loadFillerSettings(throwing).enabled, true)
  assert.equal(saveFillerSettings(null, throwing).enabled, true)
  assert.equal(loadFillerSettings(undefined).enabled, true)
})

if (failed) {
  console.error(`\n${failed} voice filler test(s) failed`)
  process.exit(1)
}
