/**
 * Live captions of the voice call while the text messages are hidden.
 *
 * Regression of: "when the messages are not shown, show a single line with the
 * last words detected/generated, like captions". A call starts voice-only, so the
 * orb was the only feedback: while the user spoke there was no confirmation of
 * what had been heard, and while the assistant answered there was no text at all.
 *
 * The line follows whoever owns the floor: the user's interim transcription while
 * listening/transcribing, and the words handed to the speaker while speaking.
 */
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'

import {
  LIVE_CAPTION_CHARS,
  captionList,
  captionTail,
  liveCaption
} from '../src/utils/voice/captions.js'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')
const store = read('src/store/voice.js')
const overlay = read('src/components/voice/VoiceCallOverlay.vue')

test('while the user speaks the caption is what was detected from the mic', () => {
  assert.deepEqual(
    liveCaption({ status: 'listening', interim: 'remind me to call' }),
    { role: 'user', text: 'remind me to call' },
    'listening shows the interim transcription'
  )
  assert.deepEqual(
    liveCaption({ status: 'transcribing', interim: 'remind me to call the bank' }),
    { role: 'user', text: 'remind me to call the bank' },
    'transcribing keeps showing the words already heard'
  )
})

test('while the assistant speaks the caption is what it is saying', () => {
  const caption = liveCaption({
    status: 'speaking',
    interim: 'leftover user words',
    speakingText: 'Sure, I will remind you at five.'
  })
  assert.deepEqual(caption, { role: 'assistant', text: 'Sure, I will remind you at five.' })
  assert.equal(
    liveCaption({ status: 'speaking', speakingText: '' }),
    null,
    'nothing is said yet: the line stays empty instead of showing stale words'
  )
})

test('while thinking the caption is the spoken filler phrase', () => {
  assert.deepEqual(
    liveCaption({ status: 'thinking', fillerText: 'Let me check that.' }),
    { role: 'assistant', text: 'Let me check that.' }
  )
  assert.equal(liveCaption({ status: 'thinking', fillerText: '' }), null)
})

test('nobody talking means no caption at all', () => {
  for (const status of ['idle', 'connecting', 'switching', 'ended', 'error', undefined]) {
    assert.equal(
      liveCaption({ status, interim: 'x', speakingText: 'y', fillerText: 'z' }),
      null,
      `status ${status} must not render a caption`
    )
  }
})

test('a long caption keeps its newest words and stays on one line', () => {
  const spoken = `First sentence. ${'and so on '.repeat(40)}the very last words`
  const caption = liveCaption({ status: 'speaking', speakingText: spoken })
  assert.equal(caption.role, 'assistant')
  assert.ok(caption.text.startsWith('…'), 'the cut is marked on the left')
  assert.ok(caption.text.endsWith('the very last words'), 'the newest words survive')
  assert.ok(caption.text.length <= LIVE_CAPTION_CHARS + 1, 'the line keeps its budget')
  assert.ok(!/\s{2,}|\n/.test(caption.text), 'whitespace is collapsed: one visual line')
})

test('captionTail collapses whitespace and keeps short text untouched', () => {
  assert.equal(captionTail('  hola \n  mundo  '), 'hola mundo')
  assert.equal(captionTail(''), '')
  assert.equal(captionTail(undefined), '')
})

test('the store owns the speaking text the caption reads', () => {
  assert.match(
    store,
    /import \{ liveCaption as resolveLiveCaption \} from '@\/utils\/voice\/captions'/,
    'the store reuses the caption rules instead of duplicating them'
  )
  assert.match(store, /speakingText: '',/, 'the words being said are state')
  assert.match(store, /setSpeakingText\(state, text\) \{/, 'a mutation keeps them in sync')
  assert.match(
    store,
    /liveCaption: state =>\s*resolveLiveCaption\(\{/,
    'the call reads one getter'
  )
  assert.match(
    store,
    /commit\('setSpeakingText', recentSpeechText\)/,
    'the caption grows as each sentence is handed to the player'
  )
  assert.match(
    store,
    /commit\('setSpeakingText', ''\)\n      commit\('setStatus', 'thinking'\)/,
    'a new turn drops the previous answer caption'
  )
})

test('the call window renders the single caption line only when messages are hidden', () => {
  assert.match(overlay, /data-ui="voice-live-caption"/, 'the line exists')
  assert.match(
    overlay,
    /v-if="!\$voice\.captions"\s+class="mx-auto flex w-full max-w-xl items-center px-5 pb-4"/,
    'it is the fallback of the hidden message list'
  )
  assert.match(overlay, /data-ui="voice-live-caption-text"/, 'the words are addressable')
  assert.match(overlay, /aria-live="polite"/, 'screen readers follow it')
  assert.match(overlay, /liveCaption\(\) \{\s*return this\.\$voice\.liveCaption \|\| null/, 'computed from the store')
})

test('captionList keeps ignoring the live line', () => {
  const messages = [
    { role: 'user', content: 'hi', doc_id: '1' },
    { role: 'tool', content: 'noise', doc_id: '2' },
    { role: 'assistant', content: 'hello', doc_id: '3' }
  ]
  assert.deepEqual(captionList(messages).map((m) => m.doc_id), ['3', '1'])
})
