/**
 * Incremental speech for the fluent voice conversation.
 *
 * The assistant answer is streamed token by token. Waiting for the final
 * message before speaking is what made the old call feel slow: the user paid
 * for the whole generation before hearing the first word. This helper turns the
 * growing message into complete sentences, so the player can start talking as
 * soon as the first sentence exists.
 *
 * It is a pure module (no DOM, no Vuex) so the tricky part — never speaking a
 * sentence twice while markdown sanitising rewrites the text — is unit tested.
 */

import { splitForSpeech, toSpeechText } from './speechText.js'

/**
 * Split *text* into speakable sentences, keeping the unfinished tail.
 *
 * A sentence is only emitted when its final punctuation has arrived (or when
 * `final` is true). This is what keeps a streaming answer from saying
 * "I think we sho" as if it were a complete thought.
 *
 * @param {string} text
 * @param {{final?: boolean, maxChunkChars?: number}} [options]
 * @returns {{chunks: string[], rest: string}}
 */
export function takeSpeakableSentences(
  text,
  { final = false, maxChunkChars = 220 } = {}
) {
  const value = String(text || '')
  if (!value) return { chunks: [], rest: '' }

  if (final) {
    const chunks = splitForSpeech(value, maxChunkChars)
    return { chunks, rest: '' }
  }

  // A sentence ends with . ! ? … (optionally followed by a closing quote or
  // bracket) and then whitespace or the end of the current text. The lookahead
  // is what prevents a decimal or a mid-word dot from splitting the answer.
  const sentence = /[^.!?…]+[.!?…]+(?:["'”’)\]]+)?(?=\s|$)/g
  const chunks = []
  let lastIndex = 0
  let match
  while ((match = sentence.exec(value)) !== null) {
    const sentenceText = match[0].trim()
    if (sentenceText) {
      chunks.push(...splitForSpeech(sentenceText, maxChunkChars))
    }
    lastIndex = match.index + match[0].length
  }
  return { chunks, rest: value.slice(lastIndex) }
}

function commonPrefixLength(left, right) {
  const limit = Math.min(left.length, right.length)
  let index = 0
  while (index < limit && left[index] === right[index]) index++
  return index
}

/**
 * Create a stateful stream that emits each part of an answer exactly once.
 *
 * @param {object} [options]
 * @param {number} [options.maxSentences] - Safety cap: a model that ignores the
 *   "short turn" instruction cannot monopolise the call. The rest stays in the
 *   chat and the user can ask for it.
 * @param {number} [options.maxChars]
 * @param {number} [options.maxChunkChars]
 * @returns {{
 *   update: (text: string, options?: {final?: boolean}) => string[],
 *   finish: (text: string) => string[],
 *   spoken: () => string,
 *   isCapped: () => boolean,
 *   reset: () => void
 * }}
 */
export function createSpeechStream({
  maxSentences = 6,
  maxChars = 720,
  maxChunkChars = 220
} = {}) {
  let raw = ''
  // Sanitised text already consumed: emitted, or deliberately skipped because
  // the cap was reached. `toSpeechText` is monotonic for plain conversation
  // text, so the next update only needs the suffix.
  let consumed = ''
  let sentenceCount = 0
  let charCount = 0
  let capped = false

  function reset() {
    raw = ''
    consumed = ''
    sentenceCount = 0
    charCount = 0
    capped = false
  }

  function update(text, { final = false } = {}) {
    raw = String(text || '')
    const plain = toSpeechText(raw)
    if (!plain) return []

    let pending
    if (plain.startsWith(consumed)) {
      pending = plain.slice(consumed.length)
    } else {
      // The rendered text changed before what we already spoke (a streamed
      // markdown fence closed, for example). Never rewind the player: keep the
      // common prefix and speak only what follows it.
      const common = commonPrefixLength(plain, consumed)
      consumed = plain.slice(0, common)
      pending = plain.slice(common)
    }

    if (capped) {
      consumed = plain
      return []
    }

    const { chunks, rest } = takeSpeakableSentences(pending, {
      final,
      maxChunkChars
    })
    const emitted = []
    for (const chunk of chunks) {
      const value = String(chunk || '').trim()
      if (!value) continue
      if (
        sentenceCount >= maxSentences ||
        charCount + value.length > maxChars
      ) {
        capped = true
        break
      }
      emitted.push(value)
      sentenceCount += 1
      charCount += value.length
    }

    if (capped) {
      consumed = plain
      return emitted
    }
    // Consume only the part that produced complete sentences; the unfinished
    // tail must stay pending so the next token can finish it. Otherwise the
    // beginning of a sentence would be lost between two updates.
    const completed = pending.slice(0, Math.max(0, pending.length - rest.length))
    consumed += completed
    return emitted
  }

  return {
    update,
    finish(text) {
      return update(text, { final: true })
    },
    spoken() {
      return consumed
    },
    isCapped() {
      return capped
    },
    reset
  }
}

export default { createSpeechStream, takeSpeakableSentences }
