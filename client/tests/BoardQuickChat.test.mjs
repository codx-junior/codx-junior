/**
 * Wiring tests of the kanban quick chat composer.
 *
 * The dialog hosts the shared composer (`ChatInputBox`), which owns the keyboard
 * rules: Enter sends, Ctrl/Cmd+Enter adds a new line. The dialog must therefore
 * relay `send` and must NOT keep a private Enter shortcut that would fight it.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')
const source = read('src/components/kanban/board/BoardQuickChat.vue')

test('the dialog sends through the composer send event', () => {
  assert.match(source, /import ChatInputBox from '@\/components\/chat\/ChatInputBox\.vue'/)
  assert.match(source, /@send="submit\(true\)"/)
})

test('the dialog does not map Enter itself any more', () => {
  assert.doesNotMatch(source, /@keydown="onKeyDown"/)
  assert.doesNotMatch(source, /onKeyDown\(event\)/)
  assert.doesNotMatch(source, /event\.key === 'Enter'/)
})

test('the composer still receives the busy state and the attachment plumbing', () => {
  assert.match(source, /:waiting="creating"/)
  assert.match(source, /@upload-files="onUploadFiles"/)
  assert.match(source, /@update:cursor-word="cursorWord = \$event"/)
})
