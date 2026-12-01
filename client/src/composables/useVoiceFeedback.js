// ─────────────────────────────────────────────────────────────────────────────
// Pending voice feedback — shared reactive state
//
// `GET /api/voice/notifications/pending` is project scoped and cheap, but every
// task card, sidebar row and table row needs the SAME answer. This module keeps
// one module-level cache: the first surface that mounts loads the queue, the
// rest just read it, and `refreshVoiceFeedback()` invalidates it (the voice
// store calls it after announcing, so a delivered item stops showing the chip).
//
// The rules themselves live in `@/utils/voiceFeedback` (pure, unit tested with
// `node --test tests/voiceFeedback.test.mjs`).
// ─────────────────────────────────────────────────────────────────────────────

import { computed, reactive } from 'vue'
import { API } from '@/api/api'
import { pendingChatIds, pendingTaskRows } from '@/utils/voiceFeedback'

/** How long a loaded queue is considered fresh. */
const REFRESH_MS = 60 * 1000

export const voiceFeedback = reactive({
  loading: false,
  loaded: false,
  error: null,
  chatIds: [],
  tasks: [],
  loadedAt: 0
})

let inFlight = null

/**
 * Load the pending queue (deduplicated: concurrent callers share one request).
 * @param {{force?: boolean}} [options]
 * @returns {Promise<string[]>}
 */
export function refreshVoiceFeedback({ force = true } = {}) {
  if (!force && voiceFeedback.loaded && Date.now() - voiceFeedback.loadedAt < REFRESH_MS) {
    return Promise.resolve(voiceFeedback.chatIds)
  }
  if (inFlight) return inFlight
  voiceFeedback.loading = true
  voiceFeedback.error = null
  inFlight = API.get('/api/voice/notifications/pending')
    .then(payload => {
      voiceFeedback.chatIds = pendingChatIds(payload)
      voiceFeedback.tasks = pendingTaskRows(payload)
      voiceFeedback.loaded = true
      voiceFeedback.loadedAt = Date.now()
      return voiceFeedback.chatIds
    })
    .catch(error => {
      // The chip is cosmetic: a failed read must never break a board.
      voiceFeedback.error = error
      return voiceFeedback.chatIds
    })
    .finally(() => {
      voiceFeedback.loading = false
      inFlight = null
    })
  return inFlight
}

/**
 * Load the queue only when the cache is stale.
 * @returns {Promise<string[]>}
 */
export function ensureVoiceFeedback() {
  return refreshVoiceFeedback({ force: false })
}

/** Force the next `ensureVoiceFeedback()` to hit the server again. */
export function invalidateVoiceFeedback() {
  voiceFeedback.loadedAt = 0
}

/**
 * True when the assistant still owes the user the result of `chatId`.
 * @param {string} chatId
 * @returns {boolean}
 */
export function isFeedbackPending(chatId) {
  const id = String(chatId || '').trim()
  if (!id) return false
  return voiceFeedback.chatIds.includes(id)
}

/** Composition-API view of the shared state. */
export function useVoiceFeedback() {
  return {
    state: voiceFeedback,
    pendingCount: computed(() => voiceFeedback.chatIds.length),
    isPending: isFeedbackPending,
    ensure: ensureVoiceFeedback,
    refresh: refreshVoiceFeedback,
    invalidate: invalidateVoiceFeedback
  }
}

export default useVoiceFeedback

// Made with ❤️ by codx-junior
