/**
 * Visibility rules of the composer toolbar (`ChatInputToolbar`).
 *
 * Regression of: "while the assistant response is being received the model
 * selector does not work". The toolbar replaced its WHOLE row — project, model
 * and profile selectors included — with a loading spinner whenever `waiting`
 * was true, so the picker was not clickable (it was not even mounted) until the
 * answer finished.
 *
 * The rule is pure (`src/utils/composerToolbar.js`), so the behaviour of every
 * composer state is asserted here without mounting a component. The last block
 * guards the wiring: the template reads the rule instead of branching on
 * `waiting` by itself.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

import { composerToolbarLayout } from '../src/utils/composerToolbar.js'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')
const toolbar = read('src/components/chat/ChatInputToolbar.vue')
const composer = read('src/components/chat/ChatInputBox.vue')

test('an idle composer shows the selectors and the send button', () => {
  const layout = composerToolbarLayout()
  assert.equal(layout.showSelectors, true)
  assert.equal(layout.showActions, true)
  assert.equal(layout.showSendButton, true)
  assert.equal(layout.showLoading, false)
  assert.equal(layout.showSearching, false)
})

test('the model selector stays usable while the answer is being received', () => {
  const layout = composerToolbarLayout({ waiting: true })
  // The regression: the selectors used to be replaced by the loading spinner.
  assert.equal(layout.showSelectors, true, 'selectors must survive a busy composer')
  // Only the send action is gated, so the answer in flight is not requested twice.
  assert.equal(layout.showSendButton, false, 'no second send while one is streaming')
  assert.equal(layout.showLoading, true, 'the loader takes the place of the send button')
  // The action area keeps its shape, so the composer does not jump while streaming.
  assert.equal(layout.showActions, true)
})

test('a busy composer is not mistaken for a knowledge search', () => {
  const layout = composerToolbarLayout({ waiting: true })
  assert.equal(layout.showSearching, false)
})

test('a read-only chat hides the selectors', () => {
  const layout = composerToolbarLayout({ readOnly: true })
  assert.equal(layout.showSelectors, false)
})

test('a knowledge search replaces only the action area', () => {
  const layout = composerToolbarLayout({ searching: true })
  assert.equal(layout.showActions, false)
  assert.equal(layout.showSearching, true)
  // Reading the answer while a search runs still allows changing the model.
  assert.equal(layout.showSelectors, true)
})

test('send and loading never show at the same time', () => {
  for (const waiting of [false, true]) {
    const layout = composerToolbarLayout({ waiting })
    assert.notEqual(
      layout.showSendButton,
      layout.showLoading,
      `waiting=${waiting} must show exactly one of the send button / loader`
    )
  }
})

// ── Wiring ────────────────────────────────────────────────────────────────────

test('the toolbar resolves its sections with the shared rule', () => {
  assert.match(toolbar, /import \{ composerToolbarLayout \} from '@\/utils\/composerToolbar\.js'/)
  assert.match(toolbar, /layout\(\) \{\s*return composerToolbarLayout\(\{/)
  assert.match(toolbar, /waiting: this\.waiting,\s*searching: this\.searching,\s*readOnly: this\.readOnly/)
})

test('the toolbar never swaps its whole row for the loading spinner', () => {
  // The bug: `v-if="waiting"` on the loader with `v-else` on the row.
  assert.doesNotMatch(toolbar, /v-if="waiting"/)
  assert.match(
    toolbar,
    /<div class="flex gap-2 items-center flex-wrap" v-if="layout\.showSelectors">/
  )
  assert.match(toolbar, /<div class="flex gap-2 items-center justify-end" v-if="layout\.showActions">/)
})

test('the model selector sits inside the always-mounted selector row', () => {
  const selectorsStart = toolbar.indexOf('v-if="layout.showSelectors"')
  const modelSelector = toolbar.indexOf('<ChatLLMModelSelector')
  // The selectors row ends where the action area starts.
  const actionsStart = toolbar.indexOf('v-if="layout.showActions"')
  assert.ok(selectorsStart > 0, 'the selector row is anchored on the rule')
  assert.ok(modelSelector > selectorsStart, 'the model selector is inside the selector row')
  assert.ok(modelSelector < actionsStart, 'and it comes before the action buttons')
})

test('the loader replaces the send button inside the action area', () => {
  const loading = toolbar.indexOf('v-else-if="layout.showLoading"')
  const send = toolbar.indexOf('data-ui="chat-send"')
  const actionsStart = toolbar.indexOf('v-if="layout.showActions"')
  assert.ok(loading > actionsStart, 'the loader belongs to the action area')
  assert.ok(send > loading, 'the send button is the v-else of the loader')
})

test('the composer passes the busy state down without hiding the toolbar', () => {
  assert.match(composer, /:waiting="waiting"/)
  assert.match(composer, /<ChatInputToolbar\b/)
  assert.doesNotMatch(composer, /<ChatInputToolbar[^>]*v-if=/)
})
