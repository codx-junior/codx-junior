/**
 * `store/chats.js` — the picture a user edits in the image editor is SAVED.
 *
 * `ChatEntry` used to build the edited attachment and only emit
 * `update-attachment`, leaving the write to whatever component rendered it.
 * Every surface without that listener (the Assistant panel, the harness views, a
 * thread) dropped the edit: the dialog closed, the bytes were never written and
 * the reload showed the original picture.
 *
 * The write now lives in the store, so it does not depend on the host. The
 * decision of WHERE the picture goes (`attachments` or `images`, which index,
 * what shape the API accepts) is the pure `editedMediaUpdate` helper, tested in
 * `messageAttachments.test.mjs`; here we pin the action's contract.
 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const root = path.dirname(fileURLToPath(import.meta.url))
const read = (...parts) => fs.readFileSync(path.join(root, '..', ...parts), 'utf8')

const store = read('src', 'store', 'chats.js')
const service = read('src', 'service', 'chat.js')

test('the store exposes `updateMessageMedia` for an edited picture', () => {
  assert.match(
    store,
    /async updateMessageMedia\(\{ state \}, \{ chat, doc_id, kind = 'attachments', index, attachment \}\)/
  )
})

test('it resolves the STORED message, not the copy the entry rendered', () => {
  // `ChatEntry.displayMessage` is a copy; the write must land on the message the
  // store holds (the one every view reads).
  assert.match(store, /const chatState = state\.chats\[chat\.id\]/)
  assert.match(store, /\.find\(candidate => messageKey\(candidate\) === doc_id\)/)
})

test('nothing to write means no request at all', () => {
  // A stale index must never append nor send an empty payload.
  assert.match(store, /const update = editedMediaUpdate\(\{ message, kind, index, attachment \}\)/)
  assert.match(store, /if \(!update\) return null/)
})

test('the whole message is re-saved with BOTH media lists normalised', () => {
  // `attachments` is `List[ChatAttachment]` and `images` is `List[str]`: one
  // legacy JSON string in the other field made pydantic reject the entire
  // write, taking the edit down with it.
  assert.match(store, /const attachments = attachmentsPayload\(message\.attachments\)/)
  assert.match(store, /const images = imagesPayload\(message\.images\)/)
  assert.match(store, /return await \$storex\.chats\.updateMessage\(\{ chat, message: outgoing \}\)/)
})

test('the edit shows up at once and a rejection is not silent', () => {
  assert.match(store, /message\[update\.field\] = update\.value/)
  // `updateMessage` re-throws, so the entry can notify instead of pretending
  // the picture was saved.
  assert.match(store, /console\.error\('\[chats store\] Failed to update message:', error\)\s*\n\s*throw error/)
})

test('the service delegates to the store action (components never call the API)', () => {
  assert.match(
    service,
    /async updateMessageMedia\(\{ chat, doc_id, kind, index, attachment \}\) \{[\s\S]*?\$storex\.chats\.updateMessageMedia\(\{/
  )
})

test('the store and the service are valid JavaScript', () => {
  for (const file of ['src/store/chats.js', 'src/service/chat.js']) {
    assert.doesNotThrow(
      () => execFileSync(process.execPath, ['--check', path.join(root, '..', file)], { stdio: 'pipe' }),
      `${file} parses`
    )
  }
})
