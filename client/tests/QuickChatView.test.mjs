/**
 * Wiring tests of the quick chat home composer.
 *
 * The view hosts the shared composer (`ChatInputBox`) and the mention popup.
 * The composer owns the keyboard rules (Enter sends, Ctrl/Cmd+Enter adds a new
 * line), so the view must relay `send` and must NOT keep a private Enter
 * shortcut that would send twice or fight the composer.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')
const source = read('src/views/QuickChatView.vue')

test('the home composer sends through its send event', () => {
  assert.match(source, /import ChatInputBox from '@\/components\/chat\/ChatInputBox\.vue'/)
  assert.match(source, /@send="onHomeSubmit"/)
})

test('the view does not map Enter itself any more', () => {
  assert.doesNotMatch(source, /@keydown="onHomeKeyDown"/)
  assert.doesNotMatch(source, /onHomeKeyDown\(event\)/)
  assert.doesNotMatch(source, /event\.key === 'Enter'/)
})

test('the composer keeps the busy state and the mention plumbing', () => {
  assert.match(source, /:waiting="waiting"/)
  assert.match(source, /:cursor-word="cursorWord"/)
  assert.match(source, /ChatIntelliSense/)
  // Completing a mention is the popup's job, sending is the composer's.
  assert.match(source, /@select="onIntelliSenseSelect"/)
})
