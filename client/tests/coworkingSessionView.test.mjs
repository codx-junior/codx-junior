import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// ─────────────────────────────────────────────────────────────────────────────
// COWORKING SESSION VIEW — ONE SESSION OUTSIDE THE MANAGER
//
// `CoworkingSessionView.vue` is what the menu dropdown opens: the INTERNAL view
// of one session (live co-desktop) as its own panel/route. It carries the
// session id with it and asks BrowserSessionPanel for the standalone rendering,
// so no manager wrapper (sidebar, grid, list) and no chat selector come along.
// ─────────────────────────────────────────────────────────────────────────────

const read = path => readFile(new URL(path, import.meta.url), 'utf8')
const squash = text => text.replace(/\s+/g, ' ')

const view = await read('../src/components/browsers/CoworkingSessionView.vue')
const panel = await read('../src/components/browsers/BrowserSessionPanel.vue')

test('the view renders the session panel for the id it was opened with', () => {
  assert.match(view, /import BrowserSessionPanel from '\.\/BrowserSessionPanel\.vue'/)
  assert.match(
    squash(view),
    /<BrowserSessionPanel\s+v-if="sessionId"\s+:session-id="sessionId"\s+standalone\s+\/>/
  )
  assert.match(view, /No coworking session selected\./)
})

test('the session id is resolved from the panel payload or the route', () => {
  assert.match(view, /this\.params\?\.sessionId \|\|/)
  assert.match(view, /this\.params\?\.params\?\.sessionId \|\|/)
  assert.match(view, /\$route\?\.params\?\.sessionId/)
})

test('a deep-linked view loads the session list the manager would have loaded', () => {
  assert.match(view, /if \(browsers && !\(browsers\.allSessions \|\| \[\]\)\.length\) {/)
  assert.match(view, /browsers\.loadSessions\(\)/)
})

test('the panel resolves an explicit session instead of the global selection', () => {
  // The view tab owns its session: it never steals the manager's selection.
  assert.match(panel, /sessionId: \{ type: String, default: null \}/)
  assert.match(
    panel,
    /if \(this\.sessionId\) \{\s+const sessions = this\.\$storex\.browsers\.allSessions \|\| \[\]\s+const found = sessions\.find\(session => session\.id === this\.sessionId\)/
  )
})

test('standalone mode removes the chat pane, its selector and the splitter', () => {
  assert.match(panel, /standalone: \{ type: Boolean, default: false \}/)
  assert.match(panel, /:show-right="showChat && !standalone"/)
  assert.match(panel, /:show-handle="!standalone"/)
  assert.match(panel, /:split="!isMobile && !standalone"/)
})
