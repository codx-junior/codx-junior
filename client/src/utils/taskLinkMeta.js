/**
 * Live metadata of a task LINK.
 *
 * A channel can pin a codx-junior task (`kind: 'task'`, or `'chat'` for a plain
 * conversation). The chip that represents it must do three things:
 *
 *   1. navigate to the task when clicked (the component decides HOW);
 *   2. say how the task is doing — its board status;
 *   3. say when it moved last — "last message 5m ago", relative to NOW.
 *
 * The backend resolves (2) and (3) when the channel section is read
 * (`ChannelManager.resource_payload`), so this module is pure: it turns one
 * resource payload into what the chip renders and recomputes the "from now"
 * label against the current clock, which is what makes it tick.
 *
 * Covered by tests/taskLinkMeta.test.mjs.
 */

// Board statuses of a task, with the badge tone the task lists already use.
export const TASK_STATUS_META = {
  todo: { label: 'To do', tone: 'badge-ghost', icon: 'fa-regular fa-circle' },
  doing: { label: 'In progress', tone: 'badge-info', icon: 'fa-solid fa-circle-half-stroke' },
  onhold: { label: 'On hold', tone: 'badge-warning', icon: 'fa-solid fa-circle-pause' },
  done: { label: 'Done', tone: 'badge-success', icon: 'fa-solid fa-circle-check' },
  rejected: { label: 'Rejected', tone: 'badge-error', icon: 'fa-solid fa-circle-xmark' }
}

/** Kinds whose resource chip is a link to a task. */
export const TASK_LINK_KINDS = ['task', 'chat']

/**
 * Metadata of one board status (unknown statuses fall back to "To do").
 *
 * @param {string} status - todo | doing | onhold | done | rejected
 * @returns {{label: string, tone: string, icon: string}}
 */
export function taskStatusMeta(status) {
  const key = String(status || '').trim().toLowerCase()
  return TASK_STATUS_META[key] || TASK_STATUS_META.todo
}

/**
 * Timestamp → epoch ms. Accepts ISO strings and the SQL-like
 * `YYYY-MM-DD HH:MM:SS` the API also writes; anything else is `NaN`.
 *
 * @param {string|number|Date} value
 * @returns {number}
 */
export function toEpoch(value) {
  if (!value) return NaN
  if (value instanceof Date) return value.getTime()
  if (typeof value === 'number') return value
  const text = String(value).trim()
  if (!text) return NaN
  // "2026-12-04 07:05:00" is not parsed consistently everywhere.
  const normalized = /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}/.test(text) ? text.replace(' ', 'T') : text
  return new Date(normalized).getTime()
}

/**
 * Human "from now" label of a past instant.
 *
 * @param {string|number|Date} value - The instant.
 * @param {number} [now] - Reference clock in epoch ms (injectable for tests).
 * @returns {string} 'just now', '5m ago', '3h ago', '2d ago', 'Dec 4' or ''.
 */
export function relativeFromNow(value, now = Date.now()) {
  const then = toEpoch(value)
  if (Number.isNaN(then)) return ''
  const minutes = Math.round((now - then) / 60000)
  if (minutes < 1) return 'just now'
  if (minutes < 60) return `${minutes}m ago`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `${hours}h ago`
  const days = Math.round(hours / 24)
  if (days < 30) return `${days}d ago`
  return new Date(then).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

/**
 * Everything the chip renders for one pinned resource.
 *
 * @param {Object} resource - Resource payload of `GET /api/channels/{id}`.
 * @param {number} [now] - Reference clock in epoch ms.
 * @returns {{id: string, kind: string, target: string, isTask: boolean,
 *   label: string, icon: string, status: string, statusLabel: string,
 *   statusTone: string, lastMessageAt: string, lastMessageFrom: string,
 *   lastMessageLabel: string, missing: boolean}}
 */
export function taskLinkMeta(resource, now = Date.now()) {
  const item = resource || {}
  const kind = String(item.kind || '').trim().toLowerCase()
  const isTask = TASK_LINK_KINDS.includes(kind)
  const status = taskStatusMeta(item.task_status)
  const name = String(item.task_name || '').trim()
  const lastMessageAt = String(item.task_last_message_at || '')
  const relative = isTask ? relativeFromNow(lastMessageAt, now) : ''
  return {
    id: String(item.id || item.target || ''),
    kind,
    target: String(item.target || ''),
    isTask,
    label: name || String(item.label || item.target || ''),
    icon: String(item.icon || (isTask ? 'fa-solid fa-list-check' : 'fa-solid fa-link')),
    status: String(item.task_status || '').trim().toLowerCase() || (isTask ? 'todo' : ''),
    statusLabel: isTask ? String(item.task_status_label || status.label) : '',
    statusTone: status.tone,
    lastMessageAt,
    lastMessageFrom: String(item.task_last_message_from || ''),
    lastMessageLabel: relative ? `last message ${relative}` : '',
    missing: !!item.task_missing
  }
}
