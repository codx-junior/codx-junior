/**
 * CISO findings → remediation task (no DOM).
 *
 * A finding selected on the findings panel must become a task an agent WORKS,
 * not a document nobody opens. Two behaviours are easy to lose and both are
 * user visible:
 *
 * 1. The task is created through `POST /api/ciso/tasks` (the endpoint that
 *    stamps the `codx-junior` profile and starts the first turn) instead of the
 *    generic `POST /api/chats/tasks`, which leaves the card idle.
 * 2. The dialog reports whether the turn actually started, so the reviewer
 *    knows the card is already being worked.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')

const findings = read('src/components/ciso/CisoFindings.vue')
const cisoApi = read('src/api/modules/ciso.js')

test('the api module posts the task to /api/ciso/tasks', () => {
  assert.match(cisoApi, /createTask\(payload = \{\}\) \{\s*return API\.post\('\/api\/ciso\/tasks', payload\)/)
})

test('the findings panel creates the task through the ciso module', () => {
  assert.match(findings, /props\.api\.ciso\.createTask\(payload\)/)
  // The generic endpoint would create an idle card: never use it here.
  assert.doesNotMatch(findings, /post\('\/api\/chats\/tasks'/)
})

test('the task payload carries the scan the findings came from', () => {
  const block = findings.slice(
    findings.indexOf('const payload = {'),
    findings.indexOf('const created = await')
  )
  assert.match(block, /scan_id: selectedScanId\.value/)
  assert.match(block, /files: files\.slice\(0, 100\)/)
  assert.match(block, /tags: \['security', 'ciso'\]/)
})

test('the dialog reflects that the first turn already started', () => {
  assert.match(findings, /taskStarted\.value = Boolean\(created\?\.started\)/)
  assert.match(findings, /the first turn is already running/)
  // ...and the promise is reset every time the dialog is opened again.
  assert.match(findings, /taskStarted\.value = false/)
})

test('the dialog tells the reviewer the card carries the codx-junior profile', () => {
  assert.match(findings, /the <code>codx-junior<\/code> profile/)
})
