/**
 * `components/ChatEntry.vue` — the deprecated selected-text menu is gone.
 *
 * Selecting text in a message used to pop a Copy/Task/Search menu on `mouseup`.
 * The component must not mount it and must not bind the selection handlers.
 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.dirname(fileURLToPath(import.meta.url))
const sfc = fs.readFileSync(path.join(root, '..', 'src', 'components', 'ChatEntry.vue'), 'utf8')

test('the selection menu component is not imported or rendered', () => {
  assert.doesNotMatch(sfc, /ChatEntrySelectionMenu/, 'the selection menu must be gone')
})

test('no mouseup listener opens the deprecated menu', () => {
  assert.doesNotMatch(sfc, /@mouseup="onContentMouseUp"/)
  assert.doesNotMatch(sfc, /showSelectionMenu/)
})

test('the entry still renders the turn timeline and the markdown body', () => {
  assert.match(sfc, /ChatTurnTimeline/)
  assert.match(sfc, /Markdown/)
})
