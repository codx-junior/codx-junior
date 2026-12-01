import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// ─────────────────────────────────────────────────────────────────────────────
// LIVE-VIEW TRANSPORT ON IMAGE REPLACEMENT
//
// Replacing the image of an existing session also replaces how the session is
// viewed: a local web image (a coworking image built from a project folder)
// opens in a browser tab instead of the screenshot stream. The store forwards
// the four transport fields whenever the caller provides them, so the update
// endpoint can switch the session instead of keeping the old image's stream.
// ─────────────────────────────────────────────────────────────────────────────

const read = (path) => readFile(new URL(path, import.meta.url), 'utf8')

const browsersStore = await read('../src/store/browsers.js')

const actionStart = browsersStore.indexOf('async updateSession({ commit }, sessionData)')
const updateAction = browsersStore.slice(
  actionStart,
  browsersStore.indexOf('\n    },', actionStart)
)

test('the store forwards the live view transport when replacing an image', () => {
  assert.ok(actionStart > -1, 'updateSession is missing from the store')
  for (const key of ['live_view', 'live_port', 'live_scheme', 'strip_prefix']) {
    assert.ok(
      updateAction.includes(`'${key}'`),
      `${key} must travel with the session update`
    )
  }
})

test('the transport keys stay optional: only edited fields are sent', () => {
  // The keys are copied from the caller payload, never defaulted, so an update
  // that does not touch the image leaves the current transport alone.
  assert.match(
    updateAction,
    /advancedKeys\.forEach\(\(key\) => \{\s*if \(Object\.prototype\.hasOwnProperty\.call\(sessionData, key\)\)/
  )
})
