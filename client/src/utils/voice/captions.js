/**
 * Caption list rules for the voice call window.
 *
 * The voice window shows the newest exchange at the top of a fixed-height panel
 * that scrolls internally. The list is inverted here, in data, instead of with
 * `column-reverse` in CSS: the scroll anchor keeps pointing at the real top edge,
 * so a new message never teleports the panel while the user reads the history.
 */

/**
 * Caption rows of the call, newest first.
 *
 * Keeps only real conversational turns (user/assistant with text) and reverses
 * the chronological messages the chat stores. `filter` returns a fresh array, so
 * the store is never mutated by the reverse.
 *
 * @param {Array<Object>} messages Chronological chat messages.
 * @returns {Array<Object>} Messages to render, newest first.
 */
export function captionList(messages) {
  return (messages || [])
    .filter(
      message =>
        message &&
        ['user', 'assistant'].includes(message.role) &&
        String(message.content || '').trim()
    )
    .reverse()
}

/**
 * Longest live caption kept in the single line the call shows while the text
 * messages are hidden. The NEWEST words are the ones that matter, so the text is
 * cut on the left and the cut is marked with a leading ellipsis.
 */
export const LIVE_CAPTION_CHARS = 160

// Statuses in which the microphone is (or is about to be) the source of words:
// while listening the user is speaking, while transcribing the words already
// heard are being written down.
const LISTENING_STATUSES = ['listening', 'transcribing']

/**
 * Last words of a text, on a single line.
 *
 * Collapses whitespace (a transcript arrives with newlines and repeated spaces)
 * and keeps only the tail, so the line always reads like a caption.
 *
 * @param {string} [text]
 * @param {number} [maxChars]
 * @returns {string} The tail, empty when there is nothing to show.
 */
export function captionTail(text, maxChars = LIVE_CAPTION_CHARS) {
  const flat = String(text || '').replace(/\s+/g, ' ').trim()
  if (!flat) return ''
  const limit = Math.max(8, Number(maxChars) || LIVE_CAPTION_CHARS)
  return flat.length <= limit ? flat : `…${flat.slice(-limit)}`
}

/**
 * Single caption line of the call, shown when the text messages are hidden.
 *
 * The call window hides the messages by default (voice-only mode). Without this
 * line a user who speaks sees only the orb: no confirmation of what was heard
 * and no text while the assistant answers. The line follows whichever side owns
 * the floor right now:
 *
 * - listening / transcribing → the words detected from the user (`interim`),
 * - speaking → the words generated and being said by the assistant,
 * - thinking → the spoken filler phrase, when one is being said.
 *
 * @param {Object} state
 * @param {string} [state.status] Call status (`store/voice.js`).
 * @param {string} [state.interim] In-progress user transcription.
 * @param {string} [state.speakingText] Words handed to the speaker.
 * @param {string} [state.fillerText] Filler phrase being said while thinking.
 * @param {number} [state.maxChars] Longest caption kept.
 * @returns {{role: 'user'|'assistant', text: string}|null} Caption, or null when
 *   nobody is talking (idle, connecting, ended, error).
 */
export function liveCaption({ status, interim, speakingText, fillerText, maxChars } = {}) {
  let role = null
  let text = ''
  if (LISTENING_STATUSES.includes(status)) {
    role = 'user'
    text = interim
  } else if (status === 'speaking') {
    role = 'assistant'
    text = speakingText
  } else if (status === 'thinking') {
    role = 'assistant'
    text = fillerText
  }
  if (!role) return null
  const tail = captionTail(text, maxChars)
  return tail ? { role, text: tail } : null
}

/**
 * Shape signature of the caption list (ids plus content lengths).
 *
 * Used to detect that rows changed — a new message, or a growing answer — without
 * depending on array identity.
 *
 * @param {Array<Object>} list Caption rows, newest first.
 * @param {string} [interim] In-progress user transcription, shown above them.
 * @returns {string} Signature of the visible list.
 */
export function captionsSignature(list, interim) {
  const parts = (list || []).map(
    message => `${message.doc_id || message.id}:${String(message.content || '').length}`
  )
  if (interim) parts.unshift(`interim:${String(interim).length}`)
  return parts.join('|')
}

/**
 * Scroll offset that keeps the bubble being read in place.
 *
 * New rows are inserted ABOVE the visible ones, so the content grows at the top
 * and everything shifts down by the grown height. Adding that delta to the offset
 * keeps the message under the eye where it was.
 *
 * @param {Object} state Measurements taken before and after the update.
 * @param {number} state.scrollTop Offset before the update.
 * @param {number} state.scrollHeight Content height before the update.
 * @param {number} state.nextScrollHeight Content height after the update.
 * @returns {number|null} Offset to apply, or null when the panel must not move
 *   (the user is at the top, where the newest message is what they must see).
 */
export function captionScrollTarget({ scrollTop, scrollHeight, nextScrollHeight } = {}) {
  const top = Number(scrollTop) || 0
  if (top <= 0) return null
  const grown = (Number(nextScrollHeight) || 0) - (Number(scrollHeight) || 0)
  return top + Math.max(0, grown)
}
