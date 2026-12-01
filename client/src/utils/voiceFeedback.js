// ─────────────────────────────────────────────────────────────────────────────
// Pending voice feedback — shared rule
//
// The voice assistant can create a task during a call and, when the background
// run ends, it OWES the user the result (see `codx/junior/voice/notifications.py`
// on the API). The queue is project scoped and it is closed when the user
// actually READS the announcement message: `Message.read_by` is the delivery
// receipt. A task can therefore be "feedback pending" while no call is running.
//
// `GET /api/voice/notifications/pending` returns that queue grouped by task.
// This module owns the pure rules every tasks surface shares (which chat ids are
// pending + the chip copy), so a card, a sidebar row and the table row cannot
// disagree about it. It has no Vue/import dependencies on purpose: it is unit
// tested with `node --test tests/voiceFeedback.test.mjs`.
// ─────────────────────────────────────────────────────────────────────────────

/**
 * Chip copy per language family. English and Spanish are native, anything else
 * falls back to English (same rule as the spoken announcements).
 */
export const FEEDBACK_COPY = {
  en: {
    label: 'Feedback pending',
    tooltip:
      'The voice assistant still owes you the result of this task. Start a call and it will tell you.'
  },
  es: {
    label: 'Feedback pendiente',
    tooltip:
      'El asistente de voz aún te debe el resultado de esta tarea. Inicia una llamada y te lo contará.'
  }
}

/**
 * ISO-639-1 base of a locale (`es-ES` -> `es`).
 * @param {string} [language]
 * @returns {string}
 */
export function feedbackLanguage(language) {
  const value = String(language || '')
    .trim()
    .toLowerCase()
    .replace(/_/g, '-')
  return value.split('-')[0] || 'en'
}

/**
 * Chip copy for one language, never undefined.
 * @param {string} [language]
 * @returns {{label: string, tooltip: string}}
 */
export function feedbackCopy(language) {
  return FEEDBACK_COPY[feedbackLanguage(language)] || FEEDBACK_COPY.en
}

/**
 * Chat ids that still owe the user feedback.
 *
 * Accepts the endpoint payload (`{ chat_ids, tasks }`), the raw queue
 * (`{ notifications }`) or an array of either, so an older response shape never
 * breaks the chip.
 * @param {any} payload
 * @returns {string[]}
 */
export function pendingChatIds(payload) {
  const ids = []
  const push = value => {
    const id = String(value || '').trim()
    if (id && !ids.includes(id)) ids.push(id)
  }
  const collect = source => {
    if (!source) return
    if (Array.isArray(source)) {
      source.forEach(collect)
      return
    }
    if (typeof source === 'string') {
      push(source)
      return
    }
    if (Array.isArray(source.chat_ids)) source.chat_ids.forEach(push)
    if (Array.isArray(source.notifications)) {
      source.notifications.forEach(item => push(item?.chat_id))
    }
    if (Array.isArray(source.tasks)) {
      source.tasks.forEach(item => push(item?.chat_id))
    }
  }
  collect(payload)
  return ids
}

/**
 * True when `chatId` is in the pending list.
 * @param {string[]} chatIds
 * @param {string} chatId
 * @returns {boolean}
 */
export function isFeedbackPending(chatIds, chatId) {
  const id = String(chatId || '').trim()
  if (!id) return false
  return (chatIds || []).some(candidate => String(candidate || '').trim() === id)
}

/**
 * Compact rows for a list view: one entry per task, newest first.
 * @param {any} payload
 * @returns {Array<{chat_id: string, chat_name: string, status: string, summary: string, created_at: string}>}
 */
export function pendingTaskRows(payload) {
  const rows = []
  const seen = new Set()
  const push = item => {
    const chatId = String(item?.chat_id || '').trim()
    if (!chatId || seen.has(chatId)) return
    seen.add(chatId)
    rows.push({
      chat_id: chatId,
      chat_name: String(item?.chat_name || ''),
      status: String(item?.status || ''),
      summary: String(item?.summary || ''),
      created_at: String(item?.created_at || '')
    })
  }
  if (Array.isArray(payload?.tasks)) payload.tasks.forEach(push)
  else if (Array.isArray(payload?.notifications)) payload.notifications.forEach(push)
  else if (Array.isArray(payload)) payload.forEach(push)
  return rows.sort((a, b) => (a.created_at < b.created_at ? 1 : a.created_at > b.created_at ? -1 : 0))
}

// Made with ❤️ by codx-junior
