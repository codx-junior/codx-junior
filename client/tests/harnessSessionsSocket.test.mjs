/**
 * Harness session list — pushed by the socket, never polled.
 *
 * The view used to `setInterval(loadSessions, 4000)`: one `GET
 * /api/harness/sessions` per open tab every 4 seconds, forever, even when
 * nothing changed. The list now loads ONCE on mount and follows
 * `codx-junior-harness-sessions`, which the harness service emits when a
 * session is created, updated (turn started/finished, follow-up queued) or
 * archived.
 *
 * These are source assertions (no DOM, no store bootstrapping), the same style
 * as `HarnessModeView.test.mjs`: the store module pulls `typed-vuex` and the
 * whole app store, so the wiring is what is verified here.
 *
 * Run with: `cd client && node --test tests/harnessSessionsSocket.test.mjs`
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')

const VIEW = 'src/views/HarnessModeView.vue'
const STORE = 'src/store/harness.js'

test('the view no longer polls the session list', () => {
  const view = read(VIEW)

  // The 4s poll timer is gone: no timer variable, and no timer that refreshes.
  assert.doesNotMatch(view, /pollTimer/)
  assert.doesNotMatch(view, /setInterval\(\s*\(\)\s*=>\s*\{\s*refresh/)
  assert.doesNotMatch(view, /4000/)
})

test('the view loads the list once and subscribes to the session event', () => {
  const view = read(VIEW)

  assert.match(view, /onMounted\(async \(\) => \{[\s\S]*?await \$storex\.harness\.loadSessions\(\)/)
  assert.match(view, /const HARNESS_SESSIONS_EVENT = 'codx-junior-harness-sessions'/)
  assert.match(view, /manager\.on\(HARNESS_SESSIONS_EVENT, onSessionsEvent\)/)
  assert.match(view, /function onSessionsEvent\(data\) \{\s*\$storex\.harness\.onSessionsEvent\?\.\(data\)/)
  // Cleanup: the listeners die with the view.
  assert.match(view, /onUnmounted\(\(\) => \{[\s\S]*?unsubscribeSessionEvents\(\)/)
  assert.match(view, /manager\.off\(HARNESS_SESSIONS_EVENT\)/)
})

test('the store patches the cached list from the event payload', () => {
  const store = read(STORE)

  // The event name is declared next to the store that consumes it.
  assert.match(store, /export const HARNESS_SESSIONS_EVENT = 'codx-junior-harness-sessions'/)
  assert.match(store, /onSessionsEvent\(\{ state, commit, dispatch \}, payload = \{\}\)/)

  // created/updated carry the summary: the row is upserted WITHOUT a request.
  assert.match(
    store,
    /action === 'created' \|\| action === 'updated' \|\| action === 'upserted'[\s\S]*?commit\('upsertSession'/
  )
  assert.match(store, /project_id: projectId \|\| session\.project_id \|\| ''/)

  // removed carries the ids (archive): the rows are dropped locally.
  assert.match(store, /action === 'removed' \|\| action === 'deleted'/)
  assert.match(store, /commit\('removeSessions', ids\)/)
  assert.match(store, /removeSessions\(state, sessionIds\)/)
})

test('a coarse change is coalesced into ONE debounced request', () => {
  const store = read(STORE)

  assert.match(store, /const SESSION_RELOAD_DEBOUNCE = \d+/)
  assert.match(store, /scheduleSessionsReload\(\{ dispatch \}\) \{\s*if \(sessionsReloadTimer\) return false/)
  assert.match(store, /dispatch\('loadSessions', \{ silent: true \}\)/)
})

test('a phase change pushed by the socket reloads the active detail', () => {
  const view = read(VIEW)

  // The poll used to compare the listed phase with the loaded detail on every
  // tick; the socket event now drives that comparison.
  assert.match(view, /watch\(\s*\(\) => String\(listedSession\.value\?\.phase \|\| ''\),/)
  assert.match(view, /loadSession\(\{ id: activeSessionId\.value, silent: true \}\)/)
})

test('a broadcast from another project never enters this list', () => {
  const store = read(STORE)

  // The event reaches EVERY client (no `sid`), so a tab working on another
  // project must ignore it instead of adding a foreign row to its tree.
  assert.match(store, /function inSessionScope\(state, projectId\)/)
  assert.match(store, /const scope = \[activeProjectId\(\), \.\.\.\(state\.workingProjects \|\| \[\]\)\.map\(String\)\]/)
  assert.match(store, /if \(!inSessionScope\(state, projectId\)\) return false/)
})
