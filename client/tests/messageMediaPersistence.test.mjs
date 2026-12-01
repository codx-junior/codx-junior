/**
 * Editing a picture of an ALREADY SENT message really saves it.
 *
 * The regression this file pins down:
 *
 * `ChatEntry` built the edited attachment and only did
 * `this.$emit('update-attachment', …)`, leaving the save to whatever component
 * rendered it. `Chat.vue` listened and persisted; the Assistant panel
 * (`Assistant.vue`, `AssistantChat.vue`) and the harness views render
 * `ChatEntry` directly and never listened, so the emit went nowhere: the dialog
 * closed, the bytes were never written and the next reload showed the ORIGINAL
 * picture. Passing the same picture through the editor again "fixed" it only on
 * the surfaces that happened to wire the listener.
 *
 * The save now lives in the store (`chats.updateMessageMedia`), so it does not
 * depend on the host: one write re-saves the message, the compact response
 * patches it in place and the backend announces the change (so other clients
 * refresh too). The action is covered by `chats.test.mjs` and the index/shape
 * decision by `messageAttachments.test.mjs`; this file pins the component wiring.
 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { parse, compileScript } from '@vue/compiler-sfc'

const root = path.dirname(fileURLToPath(import.meta.url))
const read = (...parts) => fs.readFileSync(path.join(root, '..', ...parts), 'utf8')

const entry = read('src', 'components', 'ChatEntry.vue')
const chat = read('src', 'components', 'chat', 'Chat.vue')

test('ChatEntry saves an edited picture on every surface, without a listener', () => {
  // Persistence happens in the entry…
  assert.match(entry, /\$service\.chat\.updateMessageMedia\(\{/)
  const saveAt = entry.indexOf('$service.chat.updateMessageMedia({')
  // …for BOTH media kinds (attachments = uploads, images = message pictures)…
  assert.match(entry, /kind === 'attachments'\s*\? this\.buildEditedAttachment/)
  // …and BEFORE the emit, so a host without a listener still gets the save.
  const emitAt = entry.indexOf("$emit('update-attachment'")
  assert.ok(saveAt > 0 && emitAt > saveAt, 'the write must not depend on the emit')
  // The emit-only path is gone.
  assert.doesNotMatch(entry, /saveEditedAttachment/)
  assert.doesNotMatch(entry, /saveEditedImage/)
})

test('the surfaces that render ChatEntry without the listener are the ones fixed', () => {
  // These are the reported ones: they render the entry directly and never wired
  // `update-attachment`. They must NOT need to — the entry saves by itself.
  for (const surface of [
    ['src', 'components', 'codx-junior', 'Assistant.vue'],
    ['src', 'components', 'codx-junior', 'AssistantChat.vue']
  ]) {
    const source = read(...surface)
    assert.match(source, /<ChatEntry/, `${surface.join('/')} still renders the entry`)
    assert.doesNotMatch(source, /@update-attachment/)
  }
})

test('a failed save is reported instead of silently keeping the old picture', () => {
  assert.match(entry, /catch \(ex\) \{[\s\S]*?Failed to save the edited image/)
})

test('Chat.vue does not write the same bytes twice', () => {
  assert.match(
    chat,
    /async onMessageAttachmentUpdated\(\{ message, index, attachment, persisted = false \}\)/
  )
  assert.match(chat, /if \(persisted\) return/)
})

test('ChatEntry and the Assistant SFCs compile (a broken script breaks the chat)', () => {
  for (const file of [
    ['src', 'components', 'ChatEntry.vue'],
    ['src', 'components', 'codx-junior', 'Assistant.vue'],
    ['src', 'components', 'codx-junior', 'AssistantChat.vue']
  ]) {
    const source = read(...file)
    const { descriptor, errors } = parse(source, { filename: file[file.length - 1] })
    assert.deepEqual(errors, [], `${file.join('/')} parses`)
    assert.doesNotThrow(() => compileScript(descriptor, { id: file.join('-') }))
  }
})

test('the entry and the helper modules are valid JavaScript', () => {
  for (const file of ['src/utils/messageAttachments.js', 'src/store/chats.js']) {
    assert.doesNotThrow(
      () => execFileSync(process.execPath, ['--check', path.join(root, '..', file)], { stdio: 'pipe' }),
      `${file} parses`
    )
  }
})
