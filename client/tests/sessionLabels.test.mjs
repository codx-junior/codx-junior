import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// ─────────────────────────────────────────────────────────────────────────────
// SESSION LABELS — CO-DESKTOP REDEPLOY AND LIVE STATUS
//
// The redeploy flow reuses the shared vocabulary: the button, its hint and the
// in-flight/completed notices live here, so the panel and the store never
// hardcode a user-facing string. The live status of a co-desktop is normalised
// to the four states the settings can explain.
// ─────────────────────────────────────────────────────────────────────────────

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

const labels = await read('../src/utils/sessionLabels.js')
const browsersStore = await read('../src/store/browsers.js')
const panel = await read('../src/components/browsers/BrowserSessionPanel.vue')

const { SESSION_LABELS, sessionStatus } = await import('../src/utils/sessionLabels.js')

test('the redeploy labels exist', () => {
  assert.match(labels, /redeploy: 'Redeploy container'/)
  assert.match(labels, /redeployHint: 'Rebuild the container from the project of this co-desktop/)
  assert.match(labels, /noticeRedeploying: 'Redeploying co-desktop \{name\}…'/)
  assert.match(labels, /noticeRedeployed: 'Co-desktop redeployed'/)
})

test('the redeploy labels are actually used by the co-desktop UI', () => {
  assert.match(panel, /sessionLabels\.redeploy\b/)
  assert.match(panel, /sessionLabels\.redeployHint\b/)
  assert.match(browsersStore, /label\('noticeRedeploying'/)
})

test('the redeploy label does not collide with the restart one', () => {
  assert.notEqual(
    labels.match(/redeploy: '([^']*)'/)?.[1],
    labels.match(/restart: '([^']*)'/)?.[1]
  )
})

test('the status labels cover the states the settings can explain', () => {
  assert.equal(SESSION_LABELS.statusUnknown, 'Unknown')
  assert.equal(SESSION_LABELS.statusCreating, 'Creating')
  assert.equal(SESSION_LABELS.statusError, 'Error')
  assert.equal(SESSION_LABELS.running, 'Running')
  assert.equal(SESSION_LABELS.stopped, 'Stopped')
  assert.ok(SESSION_LABELS.statusHint)
  assert.ok(SESSION_LABELS.statusErrorHint)
  assert.ok(SESSION_LABELS.creatingHint)
})

test('the failure labels tell the user what to do with the detail', () => {
  assert.ok(SESSION_LABELS.errorDetails)
  assert.ok(SESSION_LABELS.errorDetailsHint)
  assert.ok(SESSION_LABELS.noticeRedeployFailed)
  assert.ok(SESSION_LABELS.noticeStartFailed)
  assert.ok(SESSION_LABELS.noticeStillStarting)
  // The panel and the store read them instead of hardcoding a string.
  assert.match(panel, /sessionLabels\.errorDetails\b/)
  assert.match(panel, /sessionLabels\.creatingHint\b/)
  assert.match(browsersStore, /SESSION_LABELS\.noticeStartFailed/)
  assert.match(browsersStore, /SESSION_LABELS\.noticeStillStarting/)
})

test('sessionStatus normalises running, creating and stopped', () => {
  const running = sessionStatus('running')
  assert.equal(running.key, 'running')
  assert.equal(running.label, SESSION_LABELS.running)
  assert.equal(running.className, 'badge-success')

  const creating = sessionStatus('creating')
  assert.equal(creating.key, 'creating')
  assert.equal(creating.label, SESSION_LABELS.statusCreating)
  assert.equal(creating.className, 'badge-info')

  const stopped = sessionStatus('stopped')
  assert.equal(stopped.key, 'stopped')
  assert.equal(stopped.label, SESSION_LABELS.stopped)
  assert.equal(stopped.className, 'badge-warning')
})

test('sessionStatus names a failed lifecycle as error', () => {
  const failed = sessionStatus('error')
  assert.equal(failed.key, 'error')
  assert.equal(failed.label, SESSION_LABELS.statusError)
  assert.equal(failed.className, 'badge-error')
  assert.equal(sessionStatus('ERROR').key, 'error')
})

test('sessionStatus falls back to unknown for any other value', () => {
  for (const raw of ['deleting', 'idle', 'whatever', '', null, undefined]) {
    const status = sessionStatus(raw)
    assert.equal(status.key, 'unknown', `raw=${String(raw)}`)
    assert.equal(status.label, SESSION_LABELS.statusUnknown)
    assert.equal(status.className, 'badge-ghost')
  }
  // A migrated session may report a stray capitalised state: still unknown.
  assert.equal(sessionStatus('RUNNING').key, 'running')
  assert.equal(sessionStatus('Running').key, 'running')
})
