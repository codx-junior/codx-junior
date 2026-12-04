/**
 * Wiring tests of the message composer (`ChatInputBox`).
 *
 * The key RULES are pure and tested in `composerKeyboard.test.mjs`; here we
 * assert the component applies them on its own textarea and turns Enter into the
 * `send` event every host already listens to, so no host needs its own Enter
 * shortcut any more.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')
const box = read('src/components/chat/ChatInputBox.vue')

test('the composer applies the shared key rule on its textarea', () => {
  assert.match(box, /@keydown="onKeyDown"/)
  assert.match(
    box,
    /import \{\s*COMPOSER_ENTER,\s*COMPOSER_SHORTCUT_HINT,\s*COMPOSER_SHORTCUT_HINT_TOUCH,\s*composerKeepsKeyDefault,\s*resolveComposerEnterAction\s*\} from '@\/utils\/composerKeyboard\.js'/
  )
  assert.match(box, /resolveComposerEnterAction\(event, \{/)
  assert.match(box, /if \(action === COMPOSER_ENTER\.none\) return/)
  // A line break is left to the textarea: the composer never cancels it.
  assert.match(
    box,
    /if \(composerKeepsKeyDefault\(action\)\) \{\s*event\.stopPropagation\(\)\s*return\s*\}/
  )
})

test('Enter emits the send event the hosts already handle', () => {
  // `onSend` is the single send path: the toolbar button and Enter share it.
  assert.match(box, /@send="onSend"/)
  assert.match(box, /'send'/)
  assert.match(box, /this\.onSend\(\)/)
  assert.match(box, /this\.\$emit\('add-message'\)/)
})

test('Ctrl+Shift+Enter still adds the message without the AI', () => {
  assert.match(box, /action === COMPOSER_ENTER\.addMessage/)
})

test('a read-only or busy composer does not send on Enter', () => {
  assert.match(box, /disabled: this\.readOnly \|\| this\.waiting/)
})

test('the composer tells the key rule which device it runs on', () => {
  // ONE rule decides (utils/composerKeyboard): on mobile the bare Enter is a
  // line break and the paper plane stays the send path.
  assert.match(box, /mobile: this\.isMobile/)
  assert.match(box, /isMobile\(\) \{\s*return this\.\$ui\.isMobile\s*\}/)
})

test('the emoji popup owns Enter, it never sends', () => {
  assert.match(box, /emojiPickerOpen\(\) \{/)
  assert.match(box, /suggestionsOpen: this\.emojiPickerOpen/)
  assert.match(box, /v-if="emojiPickerOpen"/)
})

test('the composer documents the shortcuts for the device it runs on', () => {
  assert.match(box, /:title="shortcutHint"/)
  // Desktop: Enter sends. Mobile: Enter is a line break, the button sends.
  assert.match(
    box,
    /shortcutHint\(\) \{\s*return this\.isMobile \? COMPOSER_SHORTCUT_HINT_TOUCH : COMPOSER_SHORTCUT_HINT\s*\}/
  )
})

test('the host gets the first chance to claim a key', () => {
  // The mention popup / edit mode claim the key and the composer steps back.
  const emitIndex = box.indexOf("this.$emit('keydown', event)")
  const ruleIndex = box.indexOf('resolveComposerEnterAction(event, {')
  assert.ok(emitIndex > 0 && ruleIndex > emitIndex)
  assert.match(box, /if \(event\.defaultPrevented\) \{\s*event\.stopPropagation\(\)\s*return\s*\}/)
})
