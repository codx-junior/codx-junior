import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// ─────────────────────────────────────────────────────────────────────────────
// "NEW CHAT" LAUNCHERS → harness view composer
//
// "New chat" means a NEW task: the harness workspace must open on the "Into the
// Unknown" composer, never on the session the user visited last. Every launcher
// (left bar, sidebar menu, avatar menu, mobile menu) therefore clears the
// selected session through `$storex.harness.startNewSession()` BEFORE opening
// the app, and the view drops the `?session=` query when the request arrives
// while it is already mounted.
// ─────────────────────────────────────────────────────────────────────────────

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

const appsSection = await read('../src/components/layout/AppsSection.vue')
const windowsMenu = await read('../src/components/main-menu/WindowsMenuItems.vue')
const mainMenu = await read('../src/components/main-menu/MainMenuItems.vue')
const harnessStore = await read('../src/store/harness.js')
const harnessView = await read('../src/views/HarnessModeView.vue')

test('the left bar "New chat" clears the session before opening the harness', () => {
  assert.match(
    appsSection,
    /handleNavigateToNewChat\(\) \{[\s\S]{0,900}?this\.\$storex\.harness\?\.startNewSession\(\)[\s\S]{0,120}?this\.\$storex\.ui\.openApp\('harness-mode'\)/,
    'startNewSession() runs before the unified opener'
  )
})

test('the sidebar menu separates "New chat" from the Harness entry', () => {
  assert.match(
    windowsMenu,
    /\{ label: 'New chat', icon: 'fa-solid fa-plus', action: 'new-chat' \}/
  )
  assert.match(windowsMenu, /\{ label: 'Harness'.*action: 'harness-mode' \}/)
  assert.match(
    windowsMenu,
    /'new-chat': \(\) => \{[\s\S]{0,260}?startNewSession\(\)[\s\S]{0,120}?openApp\('harness-mode'\)/,
    'the New chat action clears the selection first'
  )
  // Harness keeps resuming the last visited session.
  assert.match(windowsMenu, /'harness-mode': \(\) => this\.\$ui\.openApp\('harness-mode'\)/)
})

test('the avatar menu "New chat" clears the session too', () => {
  assert.match(
    mainMenu,
    /function openNewChat\(\) \{[\s\S]{0,400}?\$storex\.harness\?\.startNewSession\(\)[\s\S]{0,120}?\$storex\.ui\.openApp\('harness-mode'\)/
  )
})

test('the harness store exposes the new-session intent', () => {
  assert.match(harnessStore, /newSessionRequest: 0/, 'the intent token is part of the state')
  assert.match(
    harnessStore,
    /requestNewSession\(state\) \{[\s\S]{0,200}?state\.activeSessionId = ''[\s\S]{0,120}?state\.newSessionRequest \+= 1/,
    'the mutation clears the selection and bumps the token'
  )
  assert.match(
    harnessStore,
    /startNewSession\(\{ commit \}\) \{\s*commit\('requestNewSession'\)/,
    'the action commits the mutation'
  )
})

test('the mounted harness view honours the request and drops the route query', () => {
  assert.match(
    harnessView,
    /watch\(\s*\(\) => \$storex\.harness\.newSessionRequest,[\s\S]{0,220}?newSession\(\)/,
    'the view resets itself when the token changes'
  )
  assert.match(
    harnessView,
    /function newSession\(\) \{[\s\S]{0,220}?\$storex\.harness\.selectSession\(''\)[\s\S]{0,220}?syncRoute\(\{\}\)/,
    'newSession clears the selection and the ?session= query'
  )
})
