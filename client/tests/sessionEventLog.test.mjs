/**
 * `store/session.js` socket event log contract (no DOM).
 *
 * A running install printed, for EVERY socket event:
 *
 *   On server message codx-junior-online-users Object
 *
 * `onEvent` echoed the event name plus the whole payload and pushed each event
 * into `state.events` with no limit, so a tab left open kept the traffic of the
 * day in memory. The event log is a debugging aid: it must stay silent in the
 * console and bounded in size.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')

/** Body of the `onEvent` action, the one place every socket event goes through. */
function onEventBody() {
  const store = read('src/store/session.js')
  const match = store.match(/onEvent\(\{ state \}, \{ event, data \}\) \{([\s\S]*?)\n    \},/)
  assert.ok(match, 'onEvent must keep the `({ state }, { event, data })` action signature')
  return match[1]
}

test('the socket event stream is not echoed to the browser console', () => {
  const store = read('src/store/session.js')
  assert.doesNotMatch(
    store,
    /console\.log\(\s*["']On server message["']/,
    'the per-event debug log ("On server message <event> <payload>") must stay removed'
  )
  assert.doesNotMatch(
    onEventBody(),
    /console\.(log|info|debug)\s*\(/,
    'onEvent runs for every socket event: it must not log'
  )
})

test('the in-memory event log is bounded', () => {
  const store = read('src/store/session.js')
  assert.match(store, /const EVENT_LOG_LIMIT = \d+/, 'the cap must be a named constant')
  assert.match(
    onEventBody(),
    /state\.events\.splice\(0, state\.events\.length - EVENT_LOG_LIMIT\)/,
    'onEvent must drop the oldest entries once the log exceeds the cap'
  )
})

test('the online-users event still updates the roster', () => {
  const store = read('src/store/session.js')
  assert.match(
    store,
    /if \(event === 'codx-junior-online-users'\) \{\s*\$storex\.users\.setOnlineUsers\(data\.users\)/,
    'removing the debug log must not break the online users handler'
  )
})
