/**
 * Microphone mute rules for the voice call.
 *
 * Muting is a **microphone** action and nothing else: it stops the capture, the
 * barge-in monitors and the turns that come from the user's voice. The
 * assistant keeps working exactly as before — it keeps thinking, answers the
 * typed instructions and speaks its answer, because the assistant's own audio
 * output has nothing to do with the user's microphone.
 *
 * Two invariants the store must never break:
 *
 * 1. A mute press never touches the live turn: no player disposal, no cancelled
 *    answer, no reset of the speech queue (`mutePlan().stopPlayback` and
 *    `cancelTurn` are always `false`).
 * 2. Nothing the user already said is thrown away. Text the capture had already
 *    recognized when the mute was pressed is queued (deferred queue below) and
 *    delivered when the live turn ends, instead of being discarded or used to
 *    barge in.
 *
 * Stopping the assistant is a different intent: the stop command ("stop",
 * "be quiet", "silencio"…) or the Stop button cancel the live turn and the call
 * stays open.
 *
 * Pure module: unit tested in `tests/voiceMute.test.mjs` and
 * `tests/voiceMuteCapture.test.mjs`.
 */

/** Statuses in which the assistant owns the turn. */
export const ASSISTANT_BUSY_STATUSES = ['thinking', 'speaking', 'transcribing', 'switching']

/**
 * Whether the assistant is doing something the mute press must not interrupt.
 * @param {string} [status]
 * @returns {boolean}
 */
export function isAssistantBusy(status = '') {
  return ASSISTANT_BUSY_STATUSES.includes(String(status || ''))
}

/**
 * What the call is allowed to do right now.
 *
 * @param {object} [input]
 * @param {boolean} [input.muted] microphone muted by the user
 * @param {string} [input.sessionStatus] backend session status
 * @param {boolean} [input.canSpeak] speech output available in this browser
 * @returns {{answer: boolean, speak: boolean, listen: boolean, monitorBargeIn: boolean}}
 */
export function callAudioPolicy({
  muted = false,
  sessionStatus = 'active',
  canSpeak = true
} = {}) {
  const active = sessionStatus === 'active'
  return {
    // The assistant keeps generating the answer: a mute is not a cancel.
    answer: active,
    // A muted microphone never silences the assistant: the answer is spoken and
    // captioned exactly like in an unmuted call.
    speak: Boolean(active && canSpeak),
    // Only the microphone side of the call depends on `muted`.
    listen: active && !muted,
    monitorBargeIn: active && !muted
  }
}

/**
 * What a mute press must do — and, above all, what it must never do.
 *
 * `stopPlayback` and `cancelTurn` are hard `false`: they exist so the call site
 * reads like the contract and so a test can prove the assistant is untouched.
 *
 * @param {object} [input]
 * @param {boolean} [input.muted] state the press leaves the microphone in
 * @param {string} [input.status] current call status
 * @param {string} [input.sessionStatus] backend session status
 * @returns {object}
 */
export function mutePlan({
  muted = false,
  status = 'idle',
  sessionStatus = 'active'
} = {}) {
  const active = sessionStatus === 'active'
  const micOff = Boolean(muted)
  return {
    // Microphone side: the only thing a mute press changes.
    pauseCapture: Boolean(active && micOff),
    resumeCapture: Boolean(active && !micOff),
    monitorBargeIn: Boolean(active && !micOff),
    // No listening, no ducking: leave the output at its normal volume.
    restoreVolume: micOff,
    // Assistant side: never touched by a mute press.
    stopPlayback: false,
    cancelTurn: false,
    // Whatever the capture already heard is kept, never dropped.
    keepPendingTranscript: true,
    // Queued utterances go out again as soon as the microphone is back.
    flushDeferred: Boolean(active && !micOff),
    assistantBusy: isAssistantBusy(status)
  }
}

/**
 * How an incoming final transcript must be handled.
 *
 * - `deferred`: keep it in the queue; the microphone is muted, so this text is
 *   the tail of something the user said before muting. It is delivered when the
 *   live turn is over, never as a barge-in.
 * - `barge_in`: the user really spoke over the assistant; hand the turn over.
 * - `immediate`: nothing is running, this utterance starts a normal turn.
 *
 * @param {object} [input]
 * @param {boolean} [input.muted]
 * @param {boolean} [input.responding]
 * @param {string} [input.status]
 * @returns {'deferred'|'barge_in'|'immediate'}
 */
export function utteranceMode({ muted = false, responding = false, status = 'idle' } = {}) {
  if (muted) return 'deferred'
  if (responding || isAssistantBusy(status)) return 'barge_in'
  return 'immediate'
}

/**
 * Queue of utterances that were already transcribed when the microphone got
 * muted. Nothing is implemented as "silently drop the text": entries stay here
 * until the turn ends and the call can deliver them.
 *
 * @param {object} [options]
 * @param {number} [options.limit] maximum entries kept (oldest are merged)
 * @returns {{push: (text: string) => number, size: () => number, peekAll: () => string[], takeAll: () => string[], clear: () => number}}
 */
export function createDeferredQueue({ limit = 20 } = {}) {
  const max = Math.max(1, Number(limit) || 20)
  let items = []

  return {
    /** Add one utterance; returns the new size. Empty text is ignored. */
    push(text) {
      const value = String(text || '').trim()
      if (!value) return items.length
      items.push(value)
      // Merge the oldest entries instead of losing them when the queue is full.
      if (items.length > max) {
        const overflow = items.slice(0, items.length - max + 1)
        items = [overflow.join(' '), ...items.slice(overflow.length)]
      }
      return items.length
    },
    size() {
      return items.length
    },
    peekAll() {
      return [...items]
    },
    /** Remove and return everything, oldest first. */
    takeAll() {
      const taken = items
      items = []
      return taken
    },
    clear() {
      const dropped = items.length
      items = []
      return dropped
    }
  }
}

export default {
  ASSISTANT_BUSY_STATUSES,
  callAudioPolicy,
  createDeferredQueue,
  isAssistantBusy,
  mutePlan,
  utteranceMode
}
