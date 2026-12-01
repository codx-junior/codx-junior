/**
 * CISO tasks tab — wiring checks for the client side.
 *
 * The security screen must be able to list and reopen the work items created
 * from findings. The client has no Vue test runner (see `package.json`: tests
 * are plain `node --test`), so this file covers the two things that actually
 * break the feature when they regress:
 *
 *  1. the API module builds the `GET /api/ciso/tasks` request correctly, and
 *  2. the view wires the new tab, the panel and the "task created" event, so a
 *     task created from a finding is listed and can be opened.
 *
 * The static assertions read the SFC sources on purpose: they fail the moment
 * the tab, the panel or the event is dropped from the template.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { test } from 'node:test'

import { cisoModule } from '../src/api/modules/ciso.js'

const ROOT = dirname(dirname(fileURLToPath(import.meta.url)))

function read(relativePath) {
  return readFileSync(join(ROOT, relativePath), 'utf8')
}

/** Minimal API stub that records the request it receives. */
function fakeApi() {
  const calls = []
  return {
    calls,
    get(url) {
      calls.push(url)
      return Promise.resolve({ items: [], total: 0, counts: { task: 0, review: 0 } })
    }
  }
}

test('tasks() calls GET /api/ciso/tasks with the default paging', async () => {
  const api = fakeApi()
  const ciso = cisoModule(api)
  await ciso.tasks()
  assert.deepEqual(api.calls, ['/api/ciso/tasks?kind=all&limit=100'])
})

test('tasks() sends the kind, the query and the archived flag', async () => {
  const api = fakeApi()
  const ciso = cisoModule(api)
  await ciso.tasks({ kind: 'task', query: 'login.py', includeArchived: true, limit: 20 })
  const [url] = api.calls
  assert.match(url, /^\/api\/ciso\/tasks\?/)
  const params = new URL(url, 'http://localhost').searchParams
  assert.equal(params.get('kind'), 'task')
  assert.equal(params.get('query'), 'login.py')
  assert.equal(params.get('include_archived'), '1')
  assert.equal(params.get('limit'), '20')
})

test('tasks() omits the query when it is empty', async () => {
  const api = fakeApi()
  await cisoModule(api).tasks({ kind: 'review' })
  assert.equal(api.calls[0].includes('query='), false)
  assert.equal(api.calls[0].includes('include_archived'), false)
})

test('CisoTasks lists the items and opens the selected one in the side panel', () => {
  const source = read('src/components/ciso/CisoTasks.vue')
  // Reads the new endpoint...
  assert.match(source, /props\.api\.ciso\.tasks\(/)
  // ...renders both kinds (a remediation task and a review)...
  assert.match(source, /item\.kind === 'task'/)
  // ...and hands the chat to the parent instead of navigating away.
  assert.match(source, /defineEmits\(\['open-chat'\]\)/)
  assert.match(source, /emit\('open-chat',/)
})

test('CisoView wires the Tasks tab, the panel and the refresh on creation', () => {
  const view = read('src/views/CisoView.vue')
  assert.match(view, /id: 'tasks'/, 'the Tasks tab must be declared')
  assert.match(view, /import CisoTasks from '@\/components\/ciso\/CisoTasks\.vue'/)
  assert.match(view, /<CisoTasks[\s\S]{0,200}activeTab === 'tasks'/)
  assert.match(view, /@open-chat="openCisoChat"/, 'opening an item must reuse the side panel')
  assert.match(view, /:refresh-key="tasksRefreshKey"/)
  assert.match(view, /@task-created="onTaskCreated"/)
  assert.match(view, /tasksRefreshKey\.value \+= 1/)
})

test('CisoFindings announces the created task to the view', () => {
  const findings = read('src/components/ciso/CisoFindings.vue')
  assert.match(findings, /defineEmits\(\['open-scan', 'open-chat', 'task-created'\]\)/)
  assert.match(findings, /emit\('task-created', taskResult\.value\)/)
})
