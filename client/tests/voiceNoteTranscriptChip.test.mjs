/**
 * A voice note script is TEXT and the composer shows it as a text chip.
 *
 * Regression of: "show the transcript as a text chip instead of the generic file
 * icon". The script (`voice-note-<stamp>.txt`) rendered as a "TXT" square, so the
 * two attachments of one note looked like unrelated files and the words the model
 * is going to read were invisible until the file was downloaded.
 */
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'

import ChatAttachment from '../src/api/model/ChatAttachment.js'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')
const preview = read('src/components/chat/ChatAttachmentPreview.vue')

const STAMP = '2026-01-02T03-04-05-678Z'

function transcript (text = 'Remind me to call the bank at five') {
  return ChatAttachment.fromJSON({
    file_name: `voice-note-${STAMP}.txt`,
    file_type: 'text/plain',
    file_size: text.length,
    base64_data: Buffer.from(text, 'utf8').toString('base64')
  })
}

function audio () {
  return ChatAttachment.fromJSON({
    file_name: `voice-note-${STAMP}.webm`,
    file_type: 'audio/webm',
    file_size: 4096,
    base64_data: Buffer.from('note-audio'.repeat(256), 'utf8').toString('base64')
  })
}

test('the script of a note is recognised as text, the audio is not', () => {
  assert.equal(transcript().isText(), true)
  assert.equal(transcript().isVoiceTranscript(), true)
  assert.equal(audio().isText(), false)
  assert.equal(audio().isVoiceTranscript(), false)
})

test('an unrelated text file is not a note transcript', () => {
  const notes = ChatAttachment.fromJSON({
    file_name: 'notes.txt',
    file_type: 'text/plain',
    file_size: 10,
    base64_data: Buffer.from('hello', 'utf8').toString('base64')
  })
  assert.equal(notes.isText(), true)
  assert.equal(notes.isVoiceTranscript(), false, 'only the note stem is a transcript')
})

test('the script is decoded as UTF-8 text', () => {
  const text = 'Recuérdame llamar al banco a las cinco — ¿vale?'
  assert.equal(transcript(text).getTextContent(), text)
})

test('an undecodable payload never throws', () => {
  const broken = ChatAttachment.fromJSON({
    file_name: `voice-note-${STAMP}.txt`,
    file_type: 'text/plain',
    file_size: 4,
    base64_data: '%%%not-base64%%%'
  })
  assert.doesNotThrow(() => broken.getTextContent())
})

test('the composer preview renders the script as a text chip', () => {
  assert.match(preview, /attachment\.isVoiceTranscript\(\)/, 'the chip branch exists')
  assert.match(preview, /data-ui="voice-transcript-chip"/, 'the chip is addressable')
  assert.match(preview, /transcriptSnippet\(attachment\)/, 'the chip shows the words')
  assert.match(
    preview,
    /thumbnailClass\(attachment\)/,
    'the chip gets a text-shaped box instead of the square icon tile'
  )
  assert.match(preview, /w-56 h-12/, 'compact chip keeps room for one line of words')
  assert.match(preview, /thumbnailClass\(attachment\) \{\s*if \(attachment\?\.isVoiceTranscript\?\.\(\)\)/, 'the class is chosen by kind')
})

test('the preview modal shows the whole script instead of a TXT placeholder', () => {
  assert.match(
    preview,
    /v-else-if="currentAttachment\.isVoiceTranscript\(\)"[\s\S]{0,400}Voice note script/,
    'the modal has a script panel'
  )
  assert.match(preview, /transcriptText\(currentAttachment\)/, 'the panel shows the decoded text')
})
