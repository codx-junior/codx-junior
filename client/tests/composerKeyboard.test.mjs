/**
 * Keyboard rules of the message composer (`ChatInputBox`).
 *
 * The rules are pure (`src/utils/composerKeyboard.js`), so they can be asserted
 * without mounting a Vue component. The last block guards the wiring: ONE rule
 * for every host of the composer, and no host with a private Enter shortcut.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

import {
  COMPOSER_ENTER,
  COMPOSER_SHORTCUT_HINT,
  composerKeepsKeyDefault,
  isImeComposing,
  resolveComposerEnterAction
} from '../src/utils/composerKeyboard.js'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')

/** Minimal keyboard event stand-in: only the fields the rule reads. */
const key = (init = {}) => ({
  key: 'Enter',
  ctrlKey: false,
  metaKey: false,
  shiftKey: false,
  altKey: false,
  isComposing: false,
  ...init
})

test('Enter sends the message', () => {
  assert.equal(resolveComposerEnterAction(key()), COMPOSER_ENTER.send)
})

test('Ctrl+Enter adds a new line instead of sending', () => {
  assert.equal(resolveComposerEnterAction(key({ ctrlKey: true })), COMPOSER_ENTER.newline)
  // macOS: the command key behaves like ctrl
  assert.equal(resolveComposerEnterAction(key({ metaKey: true })), COMPOSER_ENTER.newline)
})

test('Shift+Enter still adds a new line', () => {
  assert.equal(resolveComposerEnterAction(key({ shiftKey: true })), COMPOSER_ENTER.newline)
})

test('Ctrl+Shift+Enter adds the message without asking the AI', () => {
  assert.equal(
    resolveComposerEnterAction(key({ ctrlKey: true, shiftKey: true })),
    COMPOSER_ENTER.addMessage
  )
})

test('an IME composition never sends', () => {
  assert.equal(resolveComposerEnterAction(key({ isComposing: true })), COMPOSER_ENTER.none)
  // Legacy signal still sent by some browsers
  assert.equal(resolveComposerEnterAction(key({ keyCode: 229 })), COMPOSER_ENTER.none)
  assert.equal(isImeComposing(key({ isComposing: true })), true)
  assert.equal(isImeComposing(key()), false)
})

test('keys the composer does not own are left alone', () => {
  assert.equal(resolveComposerEnterAction(key({ key: 'a' })), COMPOSER_ENTER.none)
  assert.equal(resolveComposerEnterAction(key({ key: 'Tab' })), COMPOSER_ENTER.none)
  // Alt+Enter is not a send
  assert.equal(resolveComposerEnterAction(key({ altKey: true })), COMPOSER_ENTER.none)
  assert.equal(resolveComposerEnterAction(null), COMPOSER_ENTER.none)
  assert.equal(resolveComposerEnterAction(undefined), COMPOSER_ENTER.none)
})

test('a mention/emoji popup owns Enter', () => {
  assert.equal(resolveComposerEnterAction(key(), { suggestionsOpen: true }), COMPOSER_ENTER.none)
  // The new line shortcut keeps working while the popup is open
  assert.equal(
    resolveComposerEnterAction(key({ ctrlKey: true }), { suggestionsOpen: true }),
    COMPOSER_ENTER.newline
  )
})

test('a read-only or busy composer keeps the plain line break', () => {
  assert.equal(resolveComposerEnterAction(key(), { disabled: true }), COMPOSER_ENTER.none)
})

test('the browser default is only cancelled for the actions the composer owns', () => {
  assert.equal(composerKeepsKeyDefault(COMPOSER_ENTER.none), true)
  // A line break is the textarea default: never cancelled
  assert.equal(composerKeepsKeyDefault(COMPOSER_ENTER.newline), true)
  assert.equal(composerKeepsKeyDefault(COMPOSER_ENTER.send), false)
  assert.equal(composerKeepsKeyDefault(COMPOSER_ENTER.addMessage), false)
})

test('the hint documents the shortcuts', () => {
  assert.match(COMPOSER_SHORTCUT_HINT, /Enter sends/)
  assert.match(COMPOSER_SHORTCUT_HINT, /Ctrl\+Enter/)
})

test('the composer itself sends on Enter, for every host', () => {
  const box = read('src/components/chat/ChatInputBox.vue')

  assert.match(
    box,
    /import \{\s*COMPOSER_ENTER,\s*COMPOSER_SHORTCUT_HINT,\s*composerKeepsKeyDefault,\s*resolveComposerEnterAction\s*\} from '@\/utils\/composerKeyboard\.js'/
  )
  // The key rule is applied on the textarea of the composer...
  assert.match(box, /@keydown="onKeyDown"/)
  assert.match(box, /resolveComposerEnterAction\(event, \{/)
  // ...and turned into the `send` event the hosts already listen to.
  assert.match(box, /this\.onSend\(\)/)
  assert.match(box, /disabled: this\.readOnly \|\| this\.waiting/)
})

test('no host keeps a private Enter shortcut', () => {
  const chat = read('src/components/chat/Chat.vue')
  // Ctrl+Enter used to send from the chat composer: it is a line break now.
  assert.doesNotMatch(chat, /event\.key === 'Enter' && event\.ctrlKey/)

  for (const host of [
    'src/components/chat/Chat.vue',
    'src/components/harness/mode/HarnessHome.vue',
    'src/components/harness/mode/HarnessSessionView.vue',
    'src/components/kanban/board/BoardQuickChat.vue',
    'src/views/QuickChatView.vue'
  ]) {
    const source = read(host)
    assert.doesNotMatch(source, /@keydown="onKeyDown"/, `${host} must not map Enter itself`)
    assert.doesNotMatch(
      source,
      /event\.key !== 'Enter'|event\.key === 'Enter' && !event\.shiftKey/,
      `${host} must not send on Enter itself`
    )
  }
})

test('Enter completes a highlighted mention instead of sending it', () => {
  const chat = read('src/components/chat/Chat.vue')
  assert.match(chat, /@keydown="onChatInputKeyDown"/)
  assert.match(
    chat,
    /hasSuggestions[\s\S]{0,900}?event\.key === 'Enter' && !event\.ctrlKey && !event\.metaKey && !event\.shiftKey[\s\S]{0,200}?onIntelliSenseSelect/
  )
})
