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
