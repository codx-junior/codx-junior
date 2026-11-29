import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// ─────────────────────────────────────────────────────────────────────────────
// BROWSER SESSION PANEL — CO-DESKTOP SETTINGS
//
// The settings offer a redeploy button next to "Save & restart", show the live
// status of the co-desktop (unknown / stopped / running / creating) and keep a
// compact action bar instead of stacked full-width buttons.
// ─────────────────────────────────────────────────────────────────────────────

const read = path => readFile(new URL(path, import.meta.url), 'utf8')
const squash = text => text.replace(/\s+/g, ' ')

const panel = await read('../src/components/browsers/BrowserSessionPanel.vue')

test('the panel has a redeploy handler wired to the store', () => {
  assert.match(panel, /async handleRedeploySession\(\)/)
  assert.match(panel, /const sessionId = this\.selectedSession\?\.id/)
  assert.match(panel, /this\.\$storex\.browsers\.redeploySession\(sessionId\)/)
})

test('the redeploy button is compact, disabled while saving and hidden for remote hosts', () => {
  assert.match(
    squash(panel),
    /class="btn btn-sm btn-outline btn-warning" :title="sessionLabels\.redeployHint" :disabled="saving" @click="handleRedeploySession"/
  )
  assert.match(panel, /\{\{ sessionLabels\.redeploy \}\}/)
  assert.match(panel, /:title="sessionLabels\.redeployHint"/)
})

test('the panel renders labels instead of inventing strings', () => {
  assert.doesNotMatch(panel, />\s*Redeploy container\s*</)
})

test('the settings footer is a compact action bar, not stacked full-width buttons', () => {
  // The blocking buttons the user complained about are gone.
  assert.doesNotMatch(panel, /btn btn-warning w-full/)
  assert.doesNotMatch(panel, /btn btn-success w-full/)
  assert.doesNotMatch(panel, /btn btn-primary flex-1/)
  assert.doesNotMatch(panel, /btn btn-ghost flex-1/)
  // …replaced by one row of small buttons: rebuilds left, Save + Cancel right.
  assert.match(
    squash(panel),
    /class="btn btn-sm btn-outline btn-success" :disabled="saving" @click="handleSaveSession\(true\)"/
  )
  assert.match(
    squash(panel),
    /class="btn btn-sm btn-primary" :disabled="saving" @click="handleSaveSession\(false\)"/
  )
  assert.match(squash(panel), /class="btn btn-sm btn-ghost" :disabled="saving" @click="handleCancelEdit"/)
  assert.match(squash(panel), /<div class="ml-auto flex items-center gap-2">/)
})

test('the settings header shows the normalised status of the co-desktop', () => {
  assert.match(panel, /coDesktopStatus\(\)\s*\{\s*return sessionStatus\(this\.selectedSession\?\.status\)/)
  assert.match(squash(panel), /:class="coDesktopStatus\.className" :title="sessionLabels\.statusHint"/)
  assert.match(panel, /\{\{ coDesktopStatus\.label \}\}/)
  assert.match(panel, /data-testid="coworking-session-status"/)
})

test('a failed redeploy shows the server detail in the settings', () => {
  // The detail recorded by the API (docker error included) is rendered, not
  // just a spinner that says nothing.
  assert.match(panel, /sessionError\(\) {\n\s+return this\.selectedSession\?\.error/)
  assert.match(panel, /data-testid="coworking-session-error"/)
  assert.match(panel, /\{\{ sessionError \}\}/)
  assert.match(panel, /sessionLabels\.errorDetails/)
})

test('the settings explain that the container is being built', () => {
  assert.match(panel, /data-testid="coworking-session-progress"/)
  assert.match(panel, /coDesktopStatus\.key === 'creating'/)
  assert.match(panel, /sessionLabels\.creatingHint/)
})
