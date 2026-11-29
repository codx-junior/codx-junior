import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// ─────────────────────────────────────────────────────────────────────────────
// BROWSER SESSION PANEL — "REDEPLOY CONTAINER"
//
// The co-desktop settings offer a redeploy button next to "Save & restart".
// It targets a local co-desktop only (a remote one has no container of ours),
// it is disabled while a save/redeploy is in flight and every string comes
// from sessionLabels.
// ─────────────────────────────────────────────────────────────────────────────

const read = path => readFile(new URL(path, import.meta.url), 'utf8')
const squash = text => text.replace(/\s+/g, ' ')

const panel = await read('../src/components/browsers/BrowserSessionPanel.vue')

test('the panel has a redeploy handler wired to the store', () => {
  assert.match(panel, /async handleRedeploySession\(\)/)
  assert.match(panel, /const sessionId = this\.selectedSession\?\.id/)
  assert.match(panel, /this\.\$storex\.browsers\.redeploySession\(sessionId\)/)
})

test('the redeploy button is disabled while saving and hidden for remote hosts', () => {
  assert.match(squash(panel), /:disabled="saving" @click="handleRedeploySession"/)
  assert.match(squash(panel), /v-if="!isRemoteSession" class="btn btn-warning w-full"/)
  assert.match(panel, /\{\{ sessionLabels\.redeploy \}\}/)
  assert.match(panel, /:title="sessionLabels\.redeployHint"/)
})

test('the panel renders labels instead of inventing strings', () => {
  assert.doesNotMatch(panel, />\s*Redeploy container\s*</)
})
