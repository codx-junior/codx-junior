import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// ─────────────────────────────────────────────────────────────────────────────
// COWORKING MENU — MANAGER ENTRY + SESSION DROPDOWN
//
// The "Coworking" entry of the main menu keeps opening the coworking MANAGER.
// The chevron glued after it lists the coworking sessions and opens the chosen
// one as its OWN view/tab (`coworking-session`), outside the manager wrapper.
// ─────────────────────────────────────────────────────────────────────────────

const read = path => readFile(new URL(path, import.meta.url), 'utf8')
const squash = text => text.replace(/\s+/g, ' ')

const menu = await read('../src/components/main-menu/CoworkingMenu.vue')
const mainMenu = await read('../src/components/main-menu/MainMenuItems.vue')
const apps = await read('../src/config/apps.js')

test('the Coworking entry still opens the coworking manager', () => {
  assert.match(menu, /@click="openManager"/)
  assert.match(menu, /openManager\(\) {\s*this\.\$ui\.openApp\('browser-sessions'\)/)
  assert.match(squash(menu), /Coworking\s*<\/MenubarItem>/)
})

test('a chevron after the entry opens the list of sessions', () => {
  // The dropdown is the submenu trigger placed right after the manager item.
  // The submenu trigger sits immediately AFTER the manager item.
  assert.match(squash(menu), /<\/MenubarItem>\s*<MenubarSub>\s*<MenubarSubTrigger/)
  assert.match(squash(menu), /<MenubarSubTrigger[\s\S]{0,400}?fa-chevron-down/)
  assert.match(menu, /Open as a view/)
  assert.match(menu, /v-for="session in sessions"/)
  assert.match(menu, /No coworking sessions yet/)
})

test('picking a session opens it as its own view, not the manager', () => {
  assert.match(menu, /@click="openSession\(session\)"/)
  assert.match(menu, /appKey: 'coworking-session'/)
  assert.match(menu, /payload: \{ sessionId: session\.id, name: session\.name/)
  // The view tab must not need the manager: the session id travels with it.
  assert.doesNotMatch(menu, /openSession\(session\) {\s*this\.\$storex\.browsers\.selectSession/)
})

test('the dropdown loads the session list when the manager never did', () => {
  assert.match(menu, /sessions\(\) {\s*return this\.\$storex\.browsers\?\.allSessions \|\| \[\]/)
  assert.match(menu, /browsers\.loadSessions\(\)/)
})

test('the main menu renders the new entry instead of the plain Coworking item', () => {
  assert.match(mainMenu, /import CoworkingMenu from '\.\/CoworkingMenu\.vue'/)
  assert.match(mainMenu, /<CoworkingMenu \/>/)
  assert.doesNotMatch(
    mainMenu,
    /<MenubarItem v-if="appEnabled\('team'\)" @click="\$ui\.openApp\('browser-sessions'\)">/
  )
})

test('the Coworking entry stays behind the same install gate as before', () => {
  assert.match(menu, /isAppEnabled\(this\.\$storex\.features, 'team'\)/)
  assert.match(menu, /<div v-if="visible" class="flex items-center">/)
  // The app it opens is registered under the coworking feature gate.
  assert.match(apps, /'coworking-session': \{\n\s+id: 'coworking-session'/)
})
