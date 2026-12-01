/**
 * Mobile shell ↔ harness view contract.
 *
 * On a phone the harness IS the chat: the "Chats" tab and the quick-chat
 * composer are gone (the harness session list and its composer replace them),
 * and the harness owns ONE compact top bar instead of stacking the shell bar,
 * the view bar and a wrapping multi-line session header — that stack cost
 * about a third of the screen height.
 */
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'

const here = dirname(fileURLToPath(import.meta.url))
const read = path => readFileSync(resolve(here, path), 'utf8')

const config = read('../src/config/mobile.js')
const router = read('../src/router/index.ts')
const tabBar = read('../src/components/mobile/MobileTabBar.vue')
const menu = read('../src/components/mobile/MobileMenu.vue')
const session = read('../src/components/harness/mode/HarnessSessionView.vue')
const mode = read('../src/views/HarnessModeView.vue')

test('the bottom bar offers Harness instead of Chats', () => {
  const tabs = config.slice(
    config.indexOf('export const MOBILE_TABS'),
    config.indexOf('export const MOBILE_TONES')
  )

  assert.match(tabs, /key: 'harness',[\s\S]{0,200}?route: \{ name: 'harness-mode' \}/)
  assert.doesNotMatch(tabs, /key: 'chats'/, 'the Chats tab is replaced, not duplicated')
  assert.equal((tabs.match(/^\s{4}key: '/gm) || []).length, 5, 'five entries: Home, Harness, Assistant, Work overview, More')
})

test('the launcher replaces the Chats list and the quick chat with Harness', () => {
  assert.doesNotMatch(config, /action: 'chats'/, 'no dedicated Chats tile')
  assert.doesNotMatch(config, /key: 'new-chat'/, 'no quick-chat tile')
  assert.match(
    config,
    /key: 'harness-mode',\s*action: 'new-chat',[\s\S]{0,220}?title: 'Harness'/,
    'the Harness tile reuses the new-chat contract'
  )
  // Same behaviour as the desktop launchers: forget the last session, then open
  // the composer of the harness.
  assert.match(menu, /if \(app\.action === 'new-chat'\)[\s\S]{0,220}?\$storex\.ui\.openApp\(\{ appKey: 'harness-mode' \}\)/)
})

test('harness-mode is the chat tab root: own top bar, tab bar visible', () => {
  assert.match(
    router,
    /name: 'harness-mode',[\s\S]{0,320}?mobile\('Harness', 'harness', \{ hideTopBar: true \}\)/,
    'it is the harness tab and it owns its top bar'
  )
  assert.doesNotMatch(
    router,
    /name: 'harness-mode',[\s\S]{0,320}?hideTabs: true/,
    'a tab root must keep the tab bar visible'
  )
})

test('every conversation route highlights the harness tab', () => {
  assert.match(tabBar, /if \(name === 'harness-mode' \|\| name === 'chat' \|\| name === 'chat-workspace' \|\| name === 'new-chat'\) return 'harness'/)
  assert.match(tabBar, /if \(name === 'chats'\) return 'more'/, 'the legacy list is not a tab any more')
})

test('the harness view renders ONE bar on a phone, never two', () => {
  // The view's own bar only exists on the composer screen.
  assert.match(mode, /v-if="isMobile && !activeSessionId"[\s\S]{0,600}?mobileSessions = true/)
  assert.match(mode, /:class="isMobile && !activeSessionId && 'pt-9'"/)
  // An open session owns the bar: its drawer button reuses the view drawer.
  assert.match(mode, /@open-sessions="mobileSessions = true"/)
})

test('the session header is one compact row on a phone', () => {
  // No wrapping: the old row wrapped into two or three lines on a phone.
  assert.match(
    session,
    /<header class="shrink-0 flex flex-nowrap items-center gap-1\.5 px-2 py-1 [^"]*sm:flex-wrap/,
    'the header is a single non-wrapping row on mobile'
  )
  // The metadata line is clipped to one line and its extras only show from sm.
  assert.match(session, /mt-0\.5 flex-nowrap overflow-hidden whitespace-nowrap sm:flex-wrap/)
  assert.match(session, /class="hidden shrink-0 sm:inline">· \{\{ toolCount \}\} tools/)
  // Full action row is desktop only; the phone keeps Stop plus an overflow.
  assert.match(session, /<div class="hidden items-center gap-1 shrink-0 sm:flex">/)
  assert.match(session, /<div class="flex items-center gap-1 shrink-0 sm:hidden">/)
  assert.match(session, /ref="overflowMenu" class="dropdown dropdown-end"/)
  assert.match(
    session,
    /function runFromOverflow\(action\) \{\s*if \(overflowMenu\.value\) overflowMenu\.value\.open = false/,
    'the overflow menu closes after an action'
  )
  // The sessions drawer replaces the duplicated back arrow of the stacked bar.
  assert.match(session, /@click="emit\('open-sessions'\)"/)
  assert.doesNotMatch(session, /title="Back to sessions"/)
})
