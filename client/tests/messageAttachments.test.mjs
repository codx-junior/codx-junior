/**
 * Message attachments — the stored shapes and the edit write-back.
 *
 * Two regressions are covered here:
 *
 * 1. Editing a picture of an ALREADY SENT message did not survive a reload.
 *    `Chat.vue:onMessageAttachmentUpdated` rebuilt the payload with
 *    `(message.attachments || []).map(a => a.toJSON?.() || a)`, which keeps the
 *    legacy JSON-string entries as strings. The API field is
 *    `List[ChatAttachment]`, so one string made pydantic reject the whole
 *    message write: nothing was persisted and the original picture came back.
 * 2. `message.images` was not a field of the API `Message` model, so an entry
 *    rewritten by the image editor was dropped by the model on the way in.
 *
 * The helpers are pure, so the contract is tested directly instead of through
 * the DOM.
 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { parse, compileScript } from '@vue/compiler-sfc'

import {
  attachmentToJSON,
  attachmentsPayload,
  replaceMessageAttachment
} from '../src/utils/messageAttachments.js'

const root = path.dirname(fileURLToPath(import.meta.url))
const read = (...parts) => fs.readFileSync(path.join(root, '..', ...parts), 'utf8')

const EDITED = {
  file_name: 'screenshot.png',
  file_type: 'image/png',
  file_size: 4,
  base64_data: 'ZWRpdGVk',
  uploaded_at: '2026-01-01T00:00:00'
}

test('a legacy JSON-string attachment is parsed, never sent as a string', () => {
  const raw = JSON.stringify(EDITED)
  assert.deepEqual(attachmentToJSON(raw), EDITED)
  assert.equal(typeof attachmentToJSON(raw), 'object')
})

test('unparseable entries are dropped instead of failing the whole write', () => {
  assert.equal(attachmentToJSON('{not json'), null)
  assert.equal(attachmentToJSON(null), null)
  assert.deepEqual(attachmentsPayload([EDITED, '{not json', null]), [EDITED])
})

test('editing one picture keeps every other attachment and its order', () => {
  const audio = { file_name: 'note.webm', file_type: 'audio/webm', base64_data: 'AAA', file_size: 3 }
  const list = attachmentsPayload([JSON.stringify(audio), JSON.stringify(EDITED)])
  assert.deepEqual(list, [audio, EDITED])

  const updated = replaceMessageAttachment(list, 1, EDITED)
  assert.deepEqual(updated, [audio, EDITED])
  assert.deepEqual(list, [audio, EDITED], 'the original list is not mutated')
})

test('the edited bytes replace the original ones at the edited index', () => {
  const original = { ...EDITED, base64_data: 'b3JpZ2luYWw=' }
  const updated = replaceMessageAttachment([original], 0, { ...EDITED, base64_data: 'ZWRpdGVk' })
  assert.equal(updated.length, 1)
  assert.equal(updated[0].base64_data, 'ZWRpdGVk')
})

test('an out-of-range index leaves the list untouched (no silent append)', () => {
  const original = { ...EDITED, base64_data: 'b3JpZ2luYWw=' }
  assert.deepEqual(replaceMessageAttachment([original], 5, EDITED), [original])
})

test('Chat.vue persists the edited attachment through the normalising helper', () => {
  const chat = read('src', 'components', 'chat', 'Chat.vue')
  assert.match(chat, /replaceMessageAttachment\(message\.attachments, index, attachment\)/)
  assert.doesNotMatch(
    chat,
    /const attachments = \(message\.attachments \|\| \[\]\)\.map\(a => a\.toJSON\?\.\(\) \|\| a\)/,
    'the payload must not keep JSON strings'
  )
})

test('the Chat.vue script block compiles (no duplicated/merged methods)', () => {
  // A half-applied edit left the old and the new declaration of the same
  // handler stacked one under the other:
  //
  //     onMessageAttachmentUpdated({ ... }) {
  //     async onMessageAttachmentUpdated({ ... }) {
  //
  // which is not valid JavaScript, so Vite refused the whole SFC
  // ("[vue/compiler-sfc] Missing semicolon") and the chat never loaded. Parsing
  // the script here fails the suite before the bundler does.
  const source = read('src', 'components', 'chat', 'Chat.vue')
  const { descriptor, errors } = parse(source, { filename: 'Chat.vue' })
  assert.deepEqual(errors, [])
  assert.doesNotThrow(() => compileScript(descriptor, { id: 'chat-sfc' }))

  const declarations = source.match(/\bonMessageAttachmentUpdated\s*\(/g) || []
  assert.equal(declarations.length, 1, 'the handler is declared exactly once')
  assert.match(source, /async onMessageAttachmentUpdated\(\{ message, index, attachment \}\) \{/)
})

test('ChatEntry still writes the edited picture back (both media kinds)', () => {
  const entry = read('src', 'components', 'ChatEntry.vue')
  // attachments → the chat view owns the persistence
  assert.match(entry, /\$emit\('update-attachment', \{ message, index, attachment: updated \}\)/)
  // message.images → persisted from the entry, in one write
  assert.match(entry, /update: \{ images, updated_at: new Date\(\)\.toISOString\(\) \}/)
})
