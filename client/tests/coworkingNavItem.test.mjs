import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// ─────────────────────────────────────────────────────────────────────────────
// LEFT BAR "COWORKING" ENTRY → components/layout/CoworkingNavItem.vue
//
// The label keeps opening the coworking MANAGER. The chevron right after it
// lists the sessions and a click opens that session as its OWN view/tab
// (`coworking-session`), with no manager wrapper and no chat selector.
// ─────────────────────────────────────────────────────────────────────────────

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

const navItem = await read('../src/components/layout/CoworkingNavItem.vue')
const appsSection = await read('../src/components/layout/AppsSection.vue')
const squash = value => value.replace(/<!--[\s\S]*?-->/g, '').replace(/\s+/g, ' ')

test('the left bar composes the coworking entry with its dropdown', () => {
  assert.match(appsSection, /import CoworkingNavItem from '\.\/CoworkingNavItem\.vue'/)
  assert.match(squash(appsSection), /<CoworkingNavItem :is-collapsed="isCollapsed" @open-manager="handleNavigateToCoworking" @open-session="handleOpenCoworkingSession" \/>/)
  // The plain item it replaces is gone: one entry, not two.
  assert.doesNotMatch(appsSection, /label="Coworking"/)
})

test('the label of the entry still opens the coworking manager', () => {
  // The label is the NavItem: its click is forwarded as `open-manager`, which
  // AppsSection resolves to the manager (company section / browser-sessions).
  assert.match(squash(navItem), /label="Coworking" :is-collapsed="isCollapsed" @click="\$emit\('open-manager'\)"/)
  assert.match(appsSection, /handleNavigateToCoworking\(\) \{[\s\S]{0,600}?this\.openApp\('browser-sessions'\)/)
})

test('a chevron after the entry opens the list of sessions', () => {
  const trigger = navItem.match(/<button[\s\S]*?data-testid="coworking-sessions-trigger"[\s\S]*?<\/button>/)
  assert.ok(trigger, 'the chevron trigger exists')
  assert.match(trigger[0], /fa-solid fa-chevron-down/, 'it is a down arrow')
  assert.match(trigger[0], /v-if="!isCollapsed"/, 'hidden on the icon-only rail')
  assert.match(trigger[0], /@click\.stop="toggle"/)

  // The list renders one row per session plus the manager escape hatch.
  assert.match(navItem, /data-testid="coworking-sessions-list"/)
  assert.match(navItem, /v-for="session in sessions"[\s\S]{0,400}?@click="openSession\(session\)"/)
  assert.match(navItem, /No coworking sessions yet/)
  assert.match(navItem, /Open coworking manager/)
})

test('picking a session opens it as its own view, never the manager', () => {
  const openSession = navItem.match(/openSession\(session\) \{[\s\S]*?\n {4}\}/)
  assert.ok(openSession, 'openSession() exists')
  assert.match(openSession[0], /\$emit\('open-session', session\)/)
  assert.doesNotMatch(openSession[0], /open-manager/)

  // The shell turns that into the `coworking-session` app with the session id
  // (one panel per session on desktop, the /coworking/:sessionId route
  // otherwise) — not the `browser-sessions` manager.
  const handler = appsSection.match(/handleOpenCoworkingSession\(session\) \{[\s\S]*?\n {4}\}/)
  assert.ok(handler, 'AppsSection handles open-session')
  assert.match(handler[0], /appKey: 'coworking-session'/)
  assert.match(handler[0], /sessionId: session\.id/)
  assert.match(handler[0], /this\.\$emit\('close'\)/, 'the mobile drawer closes behind the new view')
  assert.doesNotMatch(handler[0], /browser-sessions/)
})

test('the rail loads the session list the manager would have loaded', () => {
  assert.match(navItem, /loadSessions\(\)/)
  assert.match(navItem, /allSessions/)
})
