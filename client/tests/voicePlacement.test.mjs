/**
 * Voice assistant PLACEMENT (desktop) + the entry points that switch it.
 *
 * Ticket: the assistant must be embedded in the left bar by default (expanding
 * a collapsed bar), and from there it can be UNDOCKED into a draggable window
 * that leaves the workspace usable, or moved to a desktop tab. Phones are
 * untouched: they keep the full-screen overlay.
 *
 * Two layers are checked here without a DOM:
 *   • the pure geometry/normalisation helpers (utils/voice/placement.js), and
 *   • the wiring that makes the surfaces reachable (store, launcher, chrome,
 *     the desktop shell and the app registry) — the parts a unit test cannot
 *     exercise but that silently regress.
 */
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'

import {
  DEFAULT_VOICE_PLACEMENT,
  VOICE_DOCK_WIDTH,
  VOICE_FLOATING_SIZE,
  VOICE_FLOATING_STORAGE_KEY,
  VOICE_PLACEMENTS,
  clampFloatingPosition,
  defaultFloatingPosition,
  normalizeVoicePlacement,
  readFloatingPosition,
  voicePlacementLabel,
  writeFloatingPosition
} from '../src/utils/voice/placement.js'
import { openDesktopVoiceAssistant } from '../src/utils/voice/openAssistant.js'

const here = dirname(fileURLToPath(import.meta.url))
const read = path => readFileSync(resolve(here, path), 'utf8')

const uiStore = read('../src/store/ui.js')
const overlay = read('../src/components/voice/VoiceCallOverlay.vue')
const app = read('../src/App.vue')
const navItem = read('../src/components/layout/AssistantNavItem.vue')
const sidebar = read('../src/components/layout/DesktopSidebar.vue')
const appsRegistry = read('../src/config/apps.js')
const componentsMap = read('../src/config/appComponentsMap.js')
const tabView = read('../src/components/voice/VoiceAssistantTab.vue')

// ── pure helpers ────────────────────────────────────────────────────────────

test('the assistant is docked in the left bar unless the user says otherwise', () => {
  assert.equal(DEFAULT_VOICE_PLACEMENT, 'docked')
  assert.deepEqual(VOICE_PLACEMENTS, ['docked', 'floating', 'tab'])
  assert.equal(normalizeVoicePlacement(undefined), 'docked')
  assert.equal(normalizeVoicePlacement(''), 'docked')
  assert.equal(normalizeVoicePlacement('modal'), 'docked')
  assert.equal(normalizeVoicePlacement('floating'), 'floating')
  assert.equal(normalizeVoicePlacement('tab'), 'tab')
})

test('each placement has a wording for the tab placeholder', () => {
  assert.match(voicePlacementLabel('docked'), /left bar/)
  assert.match(voicePlacementLabel('floating'), /floating/)
  assert.match(voicePlacementLabel('tab'), /tab/)
  // An unknown value is reported as the real (default) surface.
  assert.equal(voicePlacementLabel('nonsense'), voicePlacementLabel('docked'))
})

test('the undocked window can never be dragged out of reach', () => {
  const viewport = { width: 1440, height: 900 }

  // Inside the viewport: untouched.
  assert.deepEqual(clampFloatingPosition({ x: 400, y: 200, viewport }), { x: 400, y: 200 })

  // Dragged past every edge: pinned to the margin, not lost.
  const far = clampFloatingPosition({ x: -900, y: -900, viewport })
  assert.deepEqual(far, { x: 16, y: 16 })
  const bottomRight = clampFloatingPosition({ x: 99999, y: 99999, viewport })
  assert.equal(bottomRight.x, viewport.width - VOICE_FLOATING_SIZE.width - 16)
  assert.equal(bottomRight.y, viewport.height - VOICE_FLOATING_SIZE.height - 16)

  // A tiny viewport keeps the window at the margin instead of a negative offset.
  const tiny = clampFloatingPosition({ x: 500, y: 500, viewport: { width: 300, height: 200 } })
  assert.deepEqual(tiny, { x: 16, y: 16 })
})

test('the undocked window opens in the bottom-right corner', () => {
  const position = defaultFloatingPosition({ viewport: { width: 1600, height: 1000 } })
  assert.equal(position.x, 1600 - VOICE_FLOATING_SIZE.width - 16)
  assert.equal(position.y, 1000 - VOICE_FLOATING_SIZE.height - 16)
})

test('the undocked position survives a reload and degrades quietly', () => {
  const store = new Map()
  const storage = {
    getItem: key => (store.has(key) ? store.get(key) : null),
    setItem: (key, value) => store.set(key, value)
  }
  assert.equal(readFloatingPosition(storage), null)

  writeFloatingPosition(storage, { x: 120, y: 340 })
  assert.equal(store.get(VOICE_FLOATING_STORAGE_KEY), JSON.stringify({ x: 120, y: 340 }))
  assert.deepEqual(readFloatingPosition(storage), { x: 120, y: 340 })

  // Corrupt or partial payloads never throw, they just mean "no saved place".
  store.set(VOICE_FLOATING_STORAGE_KEY, 'not json')
  assert.equal(readFloatingPosition(storage), null)
  store.set(VOICE_FLOATING_STORAGE_KEY, JSON.stringify({ x: 'left' }))
  assert.equal(readFloatingPosition(storage), null)

  // A storage that refuses to write (private mode) must not break the drag.
  assert.doesNotThrow(() =>
    writeFloatingPosition({ setItem: () => { throw new Error('quota') } }, { x: 1, y: 2 })
  )
  assert.equal(readFloatingPosition(null), null)
})

// ── the store owns the placement ────────────────────────────────────────────

test('the placement is persisted state, defaulting to the left bar', () => {
  assert.match(uiStore, /voicePlacement: DEFAULT_VOICE_PLACEMENT/)
  assert.match(uiStore, /state\.voicePlacement = normalizeVoicePlacement\(placement\)/)
  assert.match(uiStore, /setVoicePlacement\(state, placement\) \{[\s\S]{0,160}?\$storex\.ui\.saveState\(\)/)
  // A state saved by another release is normalised when it is restored.
  assert.match(uiStore, /state\.voicePlacement = normalizeVoicePlacement\(state\.voicePlacement\)/)
})

test('docking expands a collapsed bar, undocking keeps the call alive', () => {
  assert.match(uiStore, /dockVoiceAssistant\(\) \{[\s\S]{0,400}?expandSidebar\(\)/)
  assert.match(uiStore, /undockVoiceAssistant\(\) \{\s*\$storex\.ui\.setVoicePlacement\('floating'\)/)
  assert.match(
    uiStore,
    /openVoiceAssistantTab\(\) \{[\s\S]{0,200}?setVoicePlacement\('tab'\)[\s\S]{0,120}?openApp\('assistant'\)/
  )
  // Collapsing into the 64px rail undocks the docked assistant instead of
  // squeezing it: the call keeps running over a usable workspace.
  const collapse = uiStore.match(/collapseSidebar\(\) \{([\s\S]*?)\n  \},/)
  assert.ok(collapse, 'collapseSidebar must exist')
  assert.match(collapse[1], /isVoiceAssistantDocked/)
  assert.match(collapse[1], /setVoicePlacement\('floating'\)/)
  assert.match(sidebar, /toggleCollapse\(\) \{[\s\S]{0,120}?collapseSidebar\(\)/)
})

test('the desktop launcher docks, expands the bar and resumes instead of restarting', async () => {
  const calls = []
  const storex = {
    ui: {
      isMobile: false,
      voiceAssistantPlacement: 'docked',
      expandSidebar: () => calls.push('expandSidebar'),
      openApp: async key => calls.push(`openApp:${key}`)
    },
    voice: {
      session: { status: 'active' },
      restore: async () => calls.push('restore'),
      openAssistant: async () => calls.push('openAssistant')
    }
  }
  assert.equal(await openDesktopVoiceAssistant(storex), 'restored')
  assert.deepEqual(calls, ['expandSidebar', 'restore'])

  // No live call: the assistant conversation is opened (docked, so the rail
  // expands first).
  const fresh = []
  storex.ui.expandSidebar = () => fresh.push('expandSidebar')
  storex.voice.session = null
  storex.voice.openAssistant = async () => fresh.push('openAssistant')
  assert.equal(await openDesktopVoiceAssistant(storex), 'opened')
  assert.deepEqual(fresh, ['expandSidebar', 'openAssistant'])

  // Floating: nothing to expand, the window is already free-standing.
  const floating = []
  storex.ui.voiceAssistantPlacement = 'floating'
  storex.ui.expandSidebar = () => floating.push('expandSidebar')
  storex.voice.openAssistant = async () => floating.push('openAssistant')
  assert.equal(await openDesktopVoiceAssistant(storex), 'opened')
  assert.deepEqual(floating, ['openAssistant'])

  // Tab: the existing panel is focused, a second surface is never opened.
  const tab = []
  storex.ui.voiceAssistantPlacement = 'tab'
  storex.ui.openApp = async key => tab.push(`openApp:${key}`)
  storex.voice.openAssistant = async () => tab.push('openAssistant')
  assert.equal(await openDesktopVoiceAssistant(storex), 'focused')
  assert.deepEqual(tab, ['openApp:assistant'])

  assert.equal(await openDesktopVoiceAssistant({}), 'unavailable')
  // The left-bar launcher goes through the shared opener.
  assert.match(navItem, /openDesktopVoiceAssistant\(\$storex\)/)
  assert.doesNotMatch(navItem, /\$storex\.voice\.openAssistant\(\)/)
})

// ── the surfaces themselves ─────────────────────────────────────────────────

test('the panel is teleported only when it is a real overlay', () => {
  assert.match(overlay, /<Teleport to="body" :disabled="isEmbedded">/)
  // Mobile keeps its full-screen dialog: backdrop, aria-modal, backdrop click.
  assert.match(overlay, /return 'fixed inset-0 z-\[90\] flex items-end justify-center bg-base-300\/70/)
  assert.match(overlay, /:aria-modal="isModal \? 'true' : undefined"/)
  assert.match(overlay, /onOverlayClick\(\) \{\s*if \(this\.isModal\) this\.\$voice\.close\(\)/)
  // Phones never get a desktop placement.
  assert.match(overlay, /if \(this\.\$storex\?\.ui\?\.isMobile\) return 'modal'/)
})

test('the floating window never covers the workspace it floats over', () => {
  const floating = overlay.match(
    /if \(this\.isFloating\) \{\n(?:\s*\/\/[^\n]*\n)+\s*return '([^']+)'/
  )
  assert.ok(floating, 'the floating container class must be explicit')
  assert.match(floating[1], /pointer-events-none/)
  assert.match(floating[1], /fixed/)
  assert.doesNotMatch(floating[1], /inset-0/, 'it must not cover the screen')
  assert.doesNotMatch(floating[1], /backdrop-blur|bg-base-300/)
  // The window itself takes the pointer back, and it is movable + persisted.
  assert.match(overlay, /voice-panel-floating pointer-events-auto/)
  assert.match(overlay, /@pointerdown="onChromePointerDown"/)
  assert.match(overlay, /writeFloatingPosition\(window\.localStorage, this\.floatPosition\)/)
  assert.match(overlay, /readFloatingPosition\(window\.localStorage\)/)
})

test('the docked surface is a column of the left bar, not an overlay', () => {
  assert.match(overlay, /return 'relative flex h-full min-h-0 shrink-0 flex-col border-r/)
  assert.match(overlay, /if \(this\.isDocked\) return \{ width: `\$\{VOICE_DOCK_WIDTH\}px` \}/)
  assert.equal(VOICE_DOCK_WIDTH > 320, true, 'wide enough for the call controls')
  assert.match(overlay, /voice-panel-docked h-full max-h-full max-w-none rounded-none border-0 shadow-none/)
  // The desktop shell renders it between the left bar and the work area.
  assert.match(
    app,
    /<DesktopSidebar[\s\S]{0,900}?<VoiceCallOverlay \/>[\s\S]{0,300}?<div class="flex min-h-0 min-w-0 grow flex-col">/
  )
  // Phones/full-screen routes keep the previous global mount.
  assert.match(app, /<VoiceCallOverlay v-if="isMobile \|\| isFullScreenRoute" \/>/)
})

test('the chrome offers dock, undock and own-tab from every surface', () => {
  assert.match(overlay, /data-ui="voice-dock"/)
  assert.match(overlay, /data-ui="voice-undock"/)
  assert.match(overlay, /data-ui="voice-open-tab"/)
  assert.match(overlay, /data-ui="voice-close"/)
  // Each control is conditional so the surface never offers where it already is.
  assert.match(overlay, /v-if="!isDocked"[\s\S]{0,120}?data-ui="voice-dock"/)
  assert.match(overlay, /v-if="!isFloating"[\s\S]{0,120}?data-ui="voice-undock"/)
  assert.match(overlay, /v-if="!isTab"[\s\S]{0,120}?data-ui="voice-open-tab"/)
})

test('the tab surface renders the same panel and never a second live one', () => {
  assert.match(tabView, /<VoiceCallOverlay v-if="isTab && isOpen" variant="tab" \/>/)
  assert.match(tabView, /\$storex\.ui\.openVoiceAssistantTab\(\)/)
  assert.match(tabView, /\$storex\.ui\.dockVoiceAssistant\(\)/)
  // Registered as a real app: a desktop dockview tab, resolved from the map.
  assert.match(appsRegistry, /component: 'assistant'/)
  assert.match(componentsMap, /'assistant': lazy\(\(\) => import\('\.\.\/components\/voice\/VoiceAssistantTab\.vue'\)\)/)
})
