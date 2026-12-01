/**
 * Conversational fillers ("frases de acompañamiento") for the voice assistant.
 *
 * A voice turn has dead air: the salutation when the call opens, the second the
 * model thinks, the moment a long action starts and the comeback after an
 * interruption. This module owns the phrase lists, the random pick that never
 * repeats the previous phrase, the ~400 ms threshold that keeps the assistant
 * quiet when the answer is fast, and the per-turn gate that allows at most one
 * filler.
 *
 * Hard rules (see the feature card):
 *
 * - one filler per turn, never queued in front of the real answer,
 * - silencio when the answer arrives before `FILLER_DELAY_MS` (400 ms),
 * - cancelled immediately on barge-in / interruption,
 * - short phrases (< 8 words), editable and switchable from the call settings.
 *
 * Pure module (no DOM, injectable clock/timers) so the rules are unit tested in
 * `tests/voiceFiller.test.mjs`.
 */

/** The real answer must take longer than this before a filler is spoken. */
export const FILLER_DELAY_MS = 400

/** Where the editable lists live in the browser. */
export const FILLER_STORAGE_KEY = 'codx-junior.voice.fillers'

/** Moments where the assistant is allowed to say something on its own. */
export const FILLER_MOMENTS = ['greeting', 'thinking', 'action', 'resume']

/** Labels used by the call settings dialog. */
export const FILLER_MOMENT_LABELS = {
  greeting: 'When the call opens or reconnects',
  thinking: 'While it starts thinking',
  action: 'When a long action starts',
  resume: 'Coming back after an interruption'
}

/**
 * Default phrases shipped with the product ("la lista por defecto incluida").
 * Every phrase is shorter than 8 words and sounds spoken, not written.
 */
export const DEFAULT_FILLERS = {
  es: {
    greeting: [
      'Hola, ¿en qué puedo ayudarte?',
      'Estoy listo, dime.',
      'Hola, ¿cómo estás? Cuéntame.',
      'Hola, dime.',
      'Aquí estoy, ¿qué necesitas?',
      'Hola, ¿qué miramos?'
    ],
    thinking: [
      'Okay, dame un segundo.',
      'Lo miro.',
      'Voy con eso.',
      'Déjame ver.'
    ],
    action: [
      'Voy a ello.',
      'Estoy en eso.',
      'Un momento, por favor.',
      'Voy con la tarea.'
    ],
    resume: [
      'Sigo aquí.',
      'Vale, sigo.',
      'De vuelta, dime.',
      'Aquí sigo.'
    ]
  },
  en: {
    greeting: [
      'Hi, how can I help?',
      'I am ready, go ahead.',
      'Hello, how are you?',
      'Hi, what do you need?',
      'Hello, I am here.'
    ],
    thinking: [
      'Okay, one second.',
      'Let me look.',
      'On it.',
      'Let me check.'
    ],
    action: [
      'Working on it now.',
      'Going for it.',
      'One moment please.',
      'I am on the task.'
    ],
    resume: [
      'Still here.',
      'Okay, go on.',
      'Back with you.',
      'Where were we?'
    ]
  }
}

/**
 * Language family of a speech language ("es-ES" -> "es").
 * @param {string} language
 * @returns {string}
 */
export function fillerLanguage(language) {
  const family = String(language || 'en').toLowerCase().split(/[-_]/)[0]
  return DEFAULT_FILLERS[family] ? family : 'en'
}

/**
 * A writable copy of the default lists.
 * @returns {{enabled: boolean, lists: object}}
 */
export function defaultFillerSettings() {
  return normalizeFillerSettings(null)
}

function cleanList(value) {
  if (!Array.isArray(value)) return null
  return value
    .map(item => String(item === undefined || item === null ? '' : item).trim().replace(/\s+/g, ' '))
    .filter(Boolean)
    .slice(0, 24)
}

/**
 * Merge whatever is stored/edited with the defaults.
 *
 * A moment whose list is missing keeps the default; a list the user emptied on
 * purpose stays empty (that moment is simply silent).
 *
 * @param {object|null} settings
 * @returns {{enabled: boolean, lists: object}}
 */
export function normalizeFillerSettings(settings) {
  const source = settings && typeof settings === 'object' ? settings : {}
  const enabled = source.enabled === undefined ? true : Boolean(source.enabled)
  const incomingLists =
    source.lists && typeof source.lists === 'object' ? source.lists : {}
  const lists = {}
  for (const family of Object.keys(DEFAULT_FILLERS)) {
    const incoming = incomingLists[family]
    const familySource = incoming && typeof incoming === 'object' ? incoming : {}
    const familyLists = {}
    for (const moment of FILLER_MOMENTS) {
      const cleaned = cleanList(familySource[moment])
      familyLists[moment] = cleaned === null
        ? DEFAULT_FILLERS[family][moment].slice()
        : cleaned
    }
    lists[family] = familyLists
  }
  return { enabled, lists }
}

/**
 * The whole phrase map of one language family.
 * @param {object} settings
 * @param {string} language
 * @returns {object}
 */
export function fillerListsFor(settings, language) {
  const normalized = normalizeFillerSettings(settings)
  return normalized.lists[fillerLanguage(language)] || normalized.lists.en
}

/**
 * The phrases available for one moment.
 * @param {object} settings
 * @param {string} moment
 * @param {string} language
 * @returns {string[]}
 */
export function fillerListFor(settings, moment, language) {
  const lists = fillerListsFor(settings, language)
  const list = lists[moment]
  return Array.isArray(list) ? list : []
}

/**
 * Pick the phrase of a moment, never repeating the previous one.
 *
 * @param {object} options
 * @param {string} options.moment - One of FILLER_MOMENTS.
 * @param {string} [options.language] - Call language.
 * @param {object} [options.settings] - Editable settings (defaults when absent).
 * @param {string} [options.lastText] - Last phrase spoken, to avoid repeating it.
 * @param {function|number} [options.random] - RNG (Math.random by default).
 * @returns {string} The phrase, or '' when fillers are off / the list is empty.
 */
export function pickFiller({
  moment = 'thinking',
  language = 'en',
  settings = null,
  lastText = '',
  random = Math.random
} = {}) {
  const normalized = normalizeFillerSettings(settings)
  if (!normalized.enabled) return ''
  const list = fillerListFor(normalized, moment, language)
  if (!list.length) return ''
  const previous = String(lastText || '').trim()
  const filtered = list.filter(item => item !== previous)
  const pool = filtered.length ? filtered : list
  const raw = typeof random === 'function' ? random() : random
  const value = Number.isFinite(Number(raw)) ? Number(raw) : 0
  const index = Math.min(pool.length - 1, Math.max(0, Math.floor(value * pool.length)))
  return pool[index]
}

/**
 * The phrase that announces the call is ready.
 *
 * Used when a call opens and also when it reconnects after a drop, so the user
 * always hears that the assistant is listening again. The greeting list wins;
 * a reconnect falls back to the "resume" phrases when the greeting list was
 * emptied on purpose, so a reconnect is never silent.
 *
 * @param {object} [options]
 * @param {string} [options.language] - Call language.
 * @param {object} [options.settings] - Editable settings (defaults when absent).
 * @param {string} [options.lastText] - Greeting heard last time (never repeated).
 * @param {boolean} [options.resumed] - True when the call reconnects.
 * @param {function|number} [options.random] - RNG (Math.random by default).
 * @returns {string} The phrase, or '' when fillers are off / the lists are empty.
 */
export function pickOpeningPhrase({
  language = 'en',
  settings = null,
  lastText = '',
  resumed = false,
  random = Math.random
} = {}) {
  const greeting = pickFiller({ moment: 'greeting', language, settings, lastText, random })
  if (greeting) return greeting
  if (!resumed) return ''
  return pickFiller({ moment: 'resume', language, settings, lastText, random })
}

/**
 * Does the real answer already take long enough to need a filler?
 * @param {object} options
 * @param {number} options.elapsedMs - Time since the turn started.
 * @param {number} [options.delayMs] - Threshold (~400 ms).
 * @returns {boolean}
 */
export function shouldSpeakFiller({ elapsedMs = 0, delayMs = FILLER_DELAY_MS } = {}) {
  const elapsed = Number(elapsedMs)
  const limit = Number(delayMs)
  if (!Number.isFinite(elapsed) || !Number.isFinite(limit)) return false
  return elapsed >= limit
}

/**
 * Per-turn gate for the fillers.
 *
 * The caller asks for the phrase of a moment; the gate speaks it only if
 * `delayMs` passes without the real answer (then `answerReady` cancels it).
 * Only one phrase is allowed per turn and `interrupt` drops everything at once
 * (barge-in): a cancelled phrase never comes back.
 *
 * @param {object} [options]
 * @param {function} [options.onSpeak] - Called with (text, moment).
 * @param {number} [options.delayMs] - Threshold before speaking.
 * @param {function} [options.now] - Clock, for tests.
 * @param {function} [options.setTimer] - setTimeout, for tests.
 * @param {function} [options.clearTimer] - clearTimeout, for tests.
 */
export function createFillerScheduler({
  onSpeak = () => {},
  delayMs = FILLER_DELAY_MS,
  now = () => Date.now(),
  setTimer = (fn, ms) => setTimeout(fn, ms),
  clearTimer = handle => clearTimeout(handle)
} = {}) {
  let turn = 0
  let timer = null
  let pending = null
  let spoken = false
  let lastText = ''

  function clearPending() {
    if (timer !== null) {
      try { clearTimer(timer) } catch (error) { /* timer already gone */ }
    }
    timer = null
    pending = null
  }

  return {
    /** Current turn id (a stale id is silently ignored). */
    get turnId() {
      return turn
    },
    /** Last phrase actually heard, used to avoid repeating it. */
    get lastText() {
      return lastText
    },
    isSpoken() {
      return spoken
    },
    isPending() {
      return Boolean(pending)
    },
    /**
     * Remember a phrase spoken outside the gate (the opening greeting), so the
     * next one is never the same.
     * @param {string} text
     * @returns {string} The phrase remembered.
     */
    remember(text) {
      const value = String(text || '').trim()
      if (value) lastText = value
      return lastText
    },
    /** Start a new turn: at most one filler from now on. */
    nextTurn() {
      clearPending()
      turn += 1
      spoken = false
      return turn
    },
    /**
     * Schedule the phrase of one moment.
     * @returns {boolean} true when it was scheduled.
     */
    request({ moment = 'thinking', phrase = '', turnId = turn } = {}) {
      if (turnId !== turn) return false
      if (spoken || pending) return false
      const text = String(phrase || '').trim()
      if (!text) return false
      const startedAt = now()
      pending = { moment, text, turn: turnId }
      timer = setTimer(() => {
        timer = null
        const item = pending
        pending = null
        if (!item || item.turn !== turn || spoken) return
        if (!shouldSpeakFiller({ elapsedMs: now() - startedAt, delayMs })) return
        spoken = true
        lastText = item.text
        try {
          onSpeak(item.text, item.moment)
        } catch (error) {
          // A broken speech engine must never break the call.
        }
      }, Math.max(0, Number(delayMs) || 0))
      return true
    },
    /** The real answer arrived: drop a phrase that is still waiting. */
    answerReady(turnId = turn) {
      if (turnId !== turn) return false
      const had = Boolean(pending)
      clearPending()
      return had
    },
    /** Barge-in / interruption: cancel immediately, never replay it. */
    interrupt() {
      clearPending()
      turn += 1
      spoken = true
      return turn
    },
    /** Forget everything (call ended). */
    reset() {
      clearPending()
      turn += 1
      spoken = false
      lastText = ''
      return turn
    }
  }
}

/**
 * Read the editable lists from the browser storage (defaults when absent).
 * @param {object} [storage] - Storage-like object (localStorage).
 * @returns {{enabled: boolean, lists: object}}
 */
export function loadFillerSettings(storage = globalThis?.localStorage) {
  try {
    const raw = storage?.getItem?.(FILLER_STORAGE_KEY)
    if (!raw) return defaultFillerSettings()
    return normalizeFillerSettings(JSON.parse(raw))
  } catch (error) {
    return defaultFillerSettings()
  }
}

/**
 * Persist the editable lists.
 * @param {object} settings
 * @param {object} [storage] - Storage-like object (localStorage).
 * @returns {{enabled: boolean, lists: object}} The normalized settings.
 */
export function saveFillerSettings(settings, storage = globalThis?.localStorage) {
  const normalized = normalizeFillerSettings(settings)
  try {
    storage?.setItem?.(FILLER_STORAGE_KEY, JSON.stringify(normalized))
  } catch (error) {
    // A full/blocked storage must not break the call.
  }
  return normalized
}

export default {
  DEFAULT_FILLERS,
  FILLER_DELAY_MS,
  FILLER_MOMENTS,
  FILLER_MOMENT_LABELS,
  FILLER_STORAGE_KEY,
  createFillerScheduler,
  defaultFillerSettings,
  fillerLanguage,
  fillerListFor,
  fillerListsFor,
  loadFillerSettings,
  normalizeFillerSettings,
  pickFiller,
  pickOpeningPhrase,
  saveFillerSettings,
  shouldSpeakFiller
}
