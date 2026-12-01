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
  editedMediaUpdate,
  imageToJSON,
  imagesPayload,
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

test('`editedMediaUpdate` replaces the attachment at the edited index', () => {
  const original = { ...EDITED, base64_data: 'b3JpZ2luYWw=' }
  const message = { attachments: [JSON.stringify(original)] }

  const update = editedMediaUpdate({ message, kind: 'attachments', index: 0, attachment: EDITED })
  assert.equal(update.field, 'attachments')
  assert.equal(update.value[0].base64_data, 'ZWRpdGVk')
  assert.deepEqual(message.attachments, [JSON.stringify(original)], 'the stored list is not mutated')
})

test('`editedMediaUpdate` normalises `message.images` to the stored JSON strings', () => {
  const message = { images: [JSON.stringify({ src: 'data:image/png;base64,b2xk', alt: 'a' })] }

  const update = editedMediaUpdate({
    message,
    kind: 'images',
    index: 0,
    attachment: { src: 'data:image/png;base64,bmV3', alt: 'b' }
  })
  assert.equal(update.field, 'images')
  assert.deepEqual(update.value, [JSON.stringify({ src: 'data:image/png;base64,bmV3', alt: 'b' })])
  // An object-shaped legacy entry is normalised instead of failing the write.
  assert.deepEqual(
    editedMediaUpdate({ message: { images: [{ src: 'x' }] }, kind: 'images', index: 0, attachment: 'y' }).value,
    [JSON.stringify({ src: 'y', alt: '' })]
  )
})

test('`editedMediaUpdate` returns null when there is nothing to write', () => {
  assert.equal(editedMediaUpdate({ message: { attachments: [] }, index: 0, attachment: EDITED }), null)
  assert.equal(
    editedMediaUpdate({ message: { attachments: [EDITED] }, index: 3, attachment: EDITED }),
    null,
    'an out-of-range index must not send a write'
  )
  assert.equal(editedMediaUpdate({ message: { images: [JSON.stringify({ src: 'a' })] }, kind: 'images', index: 0, attachment: {} }), null)
  assert.equal(editedMediaUpdate({ message: null, index: 0, attachment: EDITED }), null)
})

test('image entries are read from every stored shape', () => {
  assert.deepEqual(imageToJSON(JSON.stringify({ src: 'a', alt: 'b' })), { src: 'a', alt: 'b' })
  assert.deepEqual(imageToJSON('data:image/png;base64,AAA'), { src: 'data:image/png;base64,AAA', alt: '' })
  assert.deepEqual(imageToJSON({ src: 'c' }), { src: 'c' })
  assert.equal(imageToJSON(null), null)
  assert.deepEqual(
    imagesPayload([JSON.stringify({ src: 'a' }), { src: 'b', alt: 'B' }, 'c', null]),
    [JSON.stringify({ src: 'a', alt: '' }), JSON.stringify({ src: 'b', alt: 'B' }), JSON.stringify({ src: 'c', alt: '' })]
  )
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
  assert.match(source, /async onMessageAttachmentUpdated\(\{ message, index, attachment, persisted = false \}\) \{/)
})

test('ChatEntry persists the edited picture instead of only emitting it', () => {
  const entry = read('src', 'components', 'ChatEntry.vue')
  // The entry saves through the store, so the edit survives a reload on EVERY
  // surface: the Assistant panel (`Assistant.vue`, `AssistantChat.vue`) and the
  // harness views render `ChatEntry` without an `update-attachment` listener, so
  // an emitted-only edit was dropped and the original came back on reload.
  assert.match(entry, /\$service\.chat\.updateMessageMedia\(\{/)
  assert.match(entry, /kind === 'attachments'\s*\? this\.buildEditedAttachment/)
  assert.doesNotMatch(entry, /saveEditedAttachment/, 'the emit-only path is gone')
  // The emit survives for hosts that keep their own copy, flagged as saved so
  // they do not write the same bytes twice.
  assert.match(
    entry,
    /\$emit\('update-attachment', \{ message, index, attachment, persisted: true \}\)/
  )
})
