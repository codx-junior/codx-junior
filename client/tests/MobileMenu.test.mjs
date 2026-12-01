import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// ─────────────────────────────────────────────────────────────────────────────
// MOBILE MENU → MobileMenu.vue
//
// "New chat" is harness mode on mobile too, and it must behave exactly like the
// desktop bars: clear the session the harness workspace was showing
// (`$storex.harness.startNewSession()`) BEFORE opening the app, so the view
// renders the "Into the Unknown" composer instead of the last visited session.
// ─────────────────────────────────────────────────────────────────────────────

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

const mobileMenu = await read('../src/components/mobile/MobileMenu.vue')

test('the mobile "New chat" entry opens the harness composer, not the last session', () => {
  assert.match(
    mobileMenu,
    /if \(app\.action === 'new-chat'\) \{[\s\S]{0,600}?\$storex\.harness\?\.startNewSession\(\)[\s\S]{0,160}?\$storex\.ui\.openApp\(\{ appKey: 'harness-mode' \}\)/,
    'startNewSession() runs before the unified opener'
  )
})
