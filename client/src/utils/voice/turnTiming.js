/**
 * Turn timing for the voice call: the client half of the latency record.
 *
 * The server measures what happens on its side — `stt_ms`,
 * `llm_first_token_ms`, `llm_first_sentence_ms`, `generation_ms`, `e2e_ms` — in
 * `api/codx/junior/voice/latency.py`. Two instants only exist in the browser:
 * when the user stopped talking into *this* microphone, and when the first
 * audio frame was actually heard. Without them the server `e2e` starts at the
 * HTTP request, so the number cannot be compared with an external engine.
 *
 * This turns those marks into the body of
 * `POST /api/voice/sessions/{id}/latency` (`VoiceLatencyReport`), stored next
 * to the server record with `source: "client"` and aggregated by
 * `GET /api/voice/metrics`.
 *
 * Pure and clock-injectable: no browser object, testable with `node --test`.
 *
 *   const timer = createTurnTimer()
 *   timer.mark('utterance_end')  // the user stopped talking
 *   timer.mark('reply_start')    // the turn was requested
 *   timer.mark('first_audio')    // something was heard
 *   timer.mark('playback_end')   // the answer finished
 *   timer.report()               // { e2e_ms, tts_ttfa_ms, playback_ms }
 */

/** The marks of one turn, in the order they happen. */
export const TURN_MARKS = Object.freeze([
  'utterance_end',
  'reply_start',
  'first_audio',
  'playback_end'
])

function defaultNow() {
  if (typeof performance !== 'undefined' && typeof performance.now === 'function') {
    return performance.now()
  }
  return Date.now()
}

/** Milliseconds between two marks, rounded; null when a mark is missing. */
function between(marks, from, to) {
  const start = marks[from]
  const end = marks[to]
  if (start === undefined || end === undefined) return null
  const delta = end - start
  return delta < 0 ? null : Math.round(delta)
}

/**
 * Create a turn timer.
 *
 * @param {object} [options]
 * @param {() => number} [options.now] Clock in milliseconds (injected in tests).
 * @returns {object} `{mark, get, reset, setInterrupted, isInterrupted, report}`
 */
export function createTurnTimer({ now = defaultNow } = {}) {
  let marks = {}
  let interrupted = false

  return {
    /**
     * Record one instant. The FIRST value wins, so a second sentence, a
     * re-rendered component or a resumed player cannot move the mark.
     *
     * @param {string} name One of `TURN_MARKS`.
     * @returns {number} The instant stored for that mark.
     */
    mark(name) {
      if (marks[name] === undefined) marks[name] = now()
      return marks[name]
    },

    /** @returns {number|null} The instant stored for a mark. */
    get(name) {
      return marks[name] === undefined ? null : marks[name]
    },

    /** Forget every mark: a new turn starts with its own clock. */
    reset() {
      marks = {}
      interrupted = false
    },

    setInterrupted(value = true) {
      interrupted = Boolean(value)
      return interrupted
    },

    isInterrupted() {
      return interrupted
    },

    /**
     * The `VoiceLatencyReport` body of this turn, or `null` when nothing was
     * measured (a typed turn, a muted assistant: nothing to report).
     *
     * - `e2e_ms` — utterance end to the first audio heard (the user's point of
     *   view; falls back to the request start when the end was never marked).
     * - `tts_ttfa_ms` — the request to the first audio frame.
     * - `playback_ms` — how long the answer took to say.
     */
    report() {
      if (!Object.keys(marks).length) return null
      if (marks.first_audio === undefined && marks.playback_end === undefined) {
        return null
      }
      const start = marks.utterance_end !== undefined ? 'utterance_end' : 'reply_start'
      return {
        e2e_ms: between(marks, start, 'first_audio'),
        tts_ttfa_ms: between(marks, 'reply_start', 'first_audio'),
        playback_ms: between(marks, 'first_audio', 'playback_end'),
        interrupted
      }
    }
  }
}

export default { createTurnTimer, TURN_MARKS }
