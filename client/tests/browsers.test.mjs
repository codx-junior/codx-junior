import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// ─────────────────────────────────────────────────────────────────────────────
// BROWSER SESSIONS STORE — CO-DESKTOP REDEPLOY
//
// "Redeploy container" in the co-desktop settings rebuilds the container and
// re-resolves the project mounts, which is what a project migrated to another
// machine needs (a restart only recovers the container that already exists).
// The action must accept the order, show the shared label and follow the
// creation while the container is being built.
// ─────────────────────────────────────────────────────────────────────────────

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

const browsersStore = await read('../src/store/browsers.js')
const computersApi = await read('../src/api/modules/computers.js')

const actionStart = browsersStore.indexOf('async redeploySession(')
const redeployAction = browsersStore.slice(
  actionStart,
  browsersStore.indexOf('\n    },', actionStart)
)

test('the store has a redeploy action that calls the computers API', () => {
  assert.ok(actionStart > -1, 'redeploySession is missing from the store')
  assert.match(redeployAction, /const session = await API\.computers\.redeploy\(sessionId\)/)
  assert.match(redeployAction, /commit\('updateSession', session\)/)
})

test('the redeploy action follows the container being built', () => {
  assert.match(redeployAction, /session\.status === 'creating' \|\| session\.status === 'starting'/)
  assert.match(redeployAction, /dispatch\('followSessionCreation', sessionId\)/)
  // Every user-facing string comes from sessionLabels.
  assert.match(redeployAction, /label\('noticeRedeploying', \{ name: session\.name \}\)/)
})

test('a redeploy is not a restart', () => {
  assert.doesNotMatch(redeployAction, /restartSession/)
})

test('the computers API posts to the redeploy route asynchronously by default', () => {
  assert.match(computersApi, /async redeploy\(sessionId, background = true\)/)
  assert.match(
    computersApi,
    /API\.post\(`\/api\/computers\/\$\{sessionId\}\/redeploy\$\{qs\}`, \{\}\)/
  )
  assert.match(computersApi, /const qs = background \? '\?background=true' : ''/)
})
