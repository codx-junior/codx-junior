import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'

const here = dirname(fileURLToPath(import.meta.url))
const read = path => readFileSync(resolve(here, path), 'utf8')

const view = read('../src/components/harness/mode/HarnessSessionView.vue')
const store = read('../src/store/harness.js')
const module = read('../src/api/modules/harness.js')
const api = read('../../api/codx/junior/api/harness.py')

test('a message written while a turn runs is detected as waiting', () => {
  assert.match(view, /const waitingMessages = computed/, 'waiting messages are computed')
  assert.match(view, /message\?\.role === 'user'/, 'only user messages wait')
  // The assistant response of a turn carries `reply_to`; a message without one
  // has not been answered yet, which is exactly the waiting state.
  assert.match(view, /message\.reply_to/, 'the answer association is read from the response')
  assert.match(view, /'running'/, 'the state only exists while a turn is running')
})

test('every waiting message shows the Waiting badge and the Run now button', () => {
  assert.match(view, /Waiting…/, 'the badge text')
  assert.match(view, /Run now/, 'the parallel-run action')
  assert.match(view, /v-for="message in waitingMessages"/, 'rendered once per waiting message')
  assert.match(view, /runWaitingNow\(message\)/, 'the button is wired to the action')
  assert.match(view, /harness\.runNow\(\{ id, message_id: message\.doc_id \}\)/, 'it asks the store')
})

test('Run now starts a PARALLEL turn and keeps the queue for the rest', () => {
  assert.match(module, /runNow\(sessionId, payload = \{\}\)/, 'the api client exposes runNow')
  assert.match(module, /\/run-now`/, 'it posts to the run-now route')
  // The action resolves the API from the session's project (the harness can work
  // on a child project), so it reads the state as well as commiting.
  assert.match(store, /async runNow\(\{ state, commit \}, \{ id, message_id \}/, 'the store action exists')

  assert.match(api, /@router\.post\("\/harness\/sessions\/\{session_id\}\/run-now"\)/, 'route registered')
  assert.match(api, /def _start_parallel_turn/, 'the parallel turn helper exists')
  // The single-flight queue must stay: unnamed messages run one after another.
  assert.match(api, /def _drain_session_turns/, 'the runner drains the queue')
  const schedules = api.match(/^def _schedule_session_turn/mg) || []
  assert.equal(schedules.length, 1, 'only ONE _schedule_session_turn definition (no shadowing)')
})
