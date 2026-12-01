/**
 * MobileTabBar → the footer voice assistant entry.
 *
 * The bottom bar gained an "Assistant" entry: the hands-free call used to be
 * reachable only from the "Everything" sheet, so on a phone there was no
 * one-tap way to start (or resume) it from any screen. The tab has no route —
 * tapping it opens the assistant (see openAssistant.js).
 */
import test from 'node:test'
import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'

import { MOBILE_TABS } from '../src/config/mobile.js'

const here = dirname(fileURLToPath(import.meta.url))
const read = path => readFileSync(resolve(here, path), 'utf8')

const tabBar = read('../src/components/mobile/MobileTabBar.vue')

const voiceTab = MOBILE_TABS.find(tab => tab.key === 'assistant')

test('the footer offers a voice assistant entry', () => {
  assert.ok(voiceTab, 'MOBILE_TABS contains the assistant tab')
  assert.equal(voiceTab.action, 'voice', 'it is an action tab, not a route')
  assert.equal(voiceTab.route, undefined, 'it must not push a route')
  assert.equal(
    voiceTab.image,
    '/assistant-icon.png',
    'it carries the product logo, not a glyph like the other tabs'
  )
  assert.equal(voiceTab.icon, undefined, 'the microphone glyph is gone')
  assert.ok(
    existsSync(resolve(here, '../public/assistant-icon.png')),
    'the logo exists in client/public so the <img> resolves in dev and in the build'
  )
  assert.equal(voiceTab.label, 'Assistant')
  assert.equal(MOBILE_TABS[0].key, 'home', 'the tab order starts at Home')
  assert.equal(MOBILE_TABS.at(-1).key, 'more', 'More stays the last entry')
})

test('the tab bar runs the voice assistant for the voice action', () => {
  assert.match(
    tabBar,
    /import \{ openVoiceAssistant \} from '@\/utils\/voice\/openAssistant'/,
    'the tab bar reuses the shared opener'
  )
  assert.match(
    tabBar,
    /if \(tab\.action === 'voice'\) \{[\s\S]{0,220}?void openVoiceAssistant\(\$storex\)[\s\S]{0,40}?return/,
    'select() starts the assistant and never pushes a route for it'
  )
})

test('a live call is visible in the footer and the tap resumes it', () => {
  assert.match(
    tabBar,
    /const voiceActive = computed\(\(\) => \$storex\.voice\?\.session\?\.status === 'active'\)/
  )
  assert.match(tabBar, /if \(tab\.action === 'voice'\) return voiceActive\.value \? 'text-success'/)
  assert.match(tabBar, /Assistant on a call, tap to resume/)
})

test('the footer renders the logo for image tabs and glyphs for the rest', () => {
  assert.match(
    tabBar,
    /<img\s+v-if="tab\.image"\s+:src="tab\.image"/,
    'an image tab draws <img src="tab.image">, so the logo is used verbatim'
  )
  assert.match(tabBar, /<i v-else :class="tab\.icon"/, 'route tabs keep the Font Awesome glyph')
  // The button already announces the tab through aria-label, so the logo must
  // not be read twice, and a long-press must not start a native image drag.
  assert.match(tabBar, /<img[\s\S]{0,600}?alt=""/)
  assert.match(tabBar, /<img[\s\S]{0,600}?draggable="false"/)
  // Same contract as AssistantNavItem and the call overlay: full colour when a
  // call is live, dimmed otherwise (the logo cannot be tinted by text colour).
  assert.match(
    tabBar,
    /function tabImageClass\(tab\) \{[\s\S]{0,260}?voiceActive\.value \? 'opacity-100' : 'opacity-70'/
  )
  assert.match(tabBar, /:class="tabImageClass\(tab\)"/)
})

test('the grid grows with the tabs, so five entries still fit', () => {
  assert.match(
    tabBar,
    /gridTemplateColumns: `repeat\(\$\{tabs\.length\}, minmax\(0, 1fr\)\)`/,
    'the bar stays a single row of equal columns'
  )
})
