// ─────────────────────────────────────────────────────────────────────────────
// Channel previews — shared rule
//
// Two surfaces show the same thing: the last message of a channel and when it
// happened. The channel drawer (`MessengerChannelList.vue`) and the mobile
// channel home (`MessengerView.vue`) used to compute it twice, so the two could
// disagree on truncation and on the "today / yesterday / weekday" rule. Both
// now read these helpers.
//
// A message is PREVIEWABLE when it has content and is not hidden (`hide`), the
// same filter the drawer has always used.
// ─────────────────────────────────────────────────────────────────────────────

const DEFAULT_SNIPPET_LENGTH = 50

const WEEK_DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']

const DAY_MS = 24 * 60 * 60 * 1000

function pad(value) {
  return String(value).padStart(2, '0')
}

function toTime(value) {
  if (!value) return 0
  const time = new Date(value).getTime()
  return Number.isNaN(time) ? 0 : time
}

function startOfDay(value) {
  const date = new Date(value)
  date.setHours(0, 0, 0, 0)
  return date.getTime()
}

export function messageTimestamp(message) {
  if (!message) return null
  return message.timestamp || message.created_at || message.updated_at || null
}

export function isPreviewableMessage(message) {
  return Boolean(message) && Boolean(message.content) && !message.hide
}

// Last message of a channel that counts as a preview (the newest one wins).
export function channelLastMessage(chat) {
  const messages = chat?.messages || []
  for (let index = messages.length - 1; index >= 0; index -= 1) {
    if (isPreviewableMessage(messages[index])) return messages[index]
  }
  return null
}

// When the channel last moved: its last previewable message, falling back to
// the bookkeeping fields of the chat (a channel whose messages are not loaded
// must still sort sanely instead of jumping to the top).
export function channelActivityTime(chat) {
  const last = channelLastMessage(chat)
  return [
    messageTimestamp(last),
    chat?.lastMessageAt,
    chat?.updated_at,
    chat?.created_at
  ].reduce((max, value) => Math.max(max, toTime(value)), 0)
}

// Most recent channel first.
export function sortChannelsByActivity(channels) {
  return [...(channels || [])]
    .sort((a, b) => channelActivityTime(b) - channelActivityTime(a))
}

export function channelSnippet(chat, { maxLength = DEFAULT_SNIPPET_LENGTH } = {}) {
  const last = channelLastMessage(chat)
  if (!last) return 'No messages'
  const prefix = last.user ? `${last.user}: ` : ''
  const text = String(last.content || '')
  const body = maxLength > 0 && text.length > maxLength
    ? `${text.slice(0, maxLength)}…`
    : text
  return prefix + body
}

// The channel home list: EVERY channel of the project, ordered the way a user
// looks for one: the channel that moved most recently first, then the rest, and
// at the end the channels that still have no message (a brand-new channel is
// not "recent activity", so it never jumps over a conversation — but it must
// stay reachable from the home).
// `limit: 0` (the default) means the full list: the home scrolls.
export function channelsByRecency(channels, { limit = 0 } = {}) {
  const withMessages = []
  const withoutMessages = []
  ;(channels || []).forEach(chat => {
    if (channelLastMessage(chat)) withMessages.push(chat)
    else withoutMessages.push(chat)
  })
  const ordered = [...sortChannelsByActivity(withMessages), ...withoutMessages]
  return limit > 0 ? ordered.slice(0, limit) : ordered
}

// Drawer timestamp: HH:mm today, "Yesterday", the weekday inside the last week,
// then DD/MM/YY. Same scale the drawer showed with moment, without the
// dependency, so the rule is unit-testable.
export function formatChannelTime(value, now = new Date()) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  const days = Math.round((startOfDay(now) - startOfDay(date)) / DAY_MS)
  if (days <= 0) return `${pad(date.getHours())}:${pad(date.getMinutes())}`
  if (days === 1) return 'Yesterday'
  if (days < 7) return WEEK_DAYS[date.getDay()]
  return `${pad(date.getDate())}/${pad(date.getMonth() + 1)}/${pad(date.getFullYear() % 100)}`
}
