/**
 * Voice notes are recorded by the VOICE ASSISTANT, not by the composer.
 *
 * Regression of: "the mic icon just starts recording instead of running the
 * assistant". The composer used to own its own `MediaRecorder`, so the note was a
 * bare audio blob produced outside the assistant — no assistant, and the script
 * depended on a transcription the composer did on the side.
 *
 * Now the mic dispatches `voice/startVoiceNote` / `voice/stopVoiceNote`: the
 * assistant opens the microphone, writes the script with its own speech-to-text
 * backend (`POST /api/voice/transcribe`) and resolves with the TWO files the
 * composer uploads — `voice-note-<stamp>.txt` (script) and
 * `voice-note-<stamp>.webm` (audio).
 */
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'

import {
  NOTE_MAX_SECONDS,
  buildVoiceNoteFiles,
  createVoiceNoteRecorder,
  formatNoteTime,
  noteAudioExtension
} from '../src/utils/voice/note.js'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')
const composer = read('src/components/chat/ChatInputBox.vue')
const toolbar = read('src/components/chat/ChatInputToolbar.vue')
const store = read('src/store/voice.js')

/** Minimal browser: `MediaRecorder` + `getUserMedia`, no Web Audio. */
function fakeBrowser ({ mimeType = 'audio/webm;codecs=opus', chunk = 'note-audio'.repeat(256) } = {}) {
  const calls = { start: 0, stop: 0, tracks: 0, constraints: null }
  class FakeRecorder {
    constructor (stream, options) {
      this.stream = stream
      this.mimeType = options?.mimeType || mimeType
      this.state = 'inactive'
    }
    static isTypeSupported (type) {
      return type === 'audio/webm;codecs=opus' || type === 'audio/webm'
    }
    start () {
      this.state = 'recording'
      calls.start += 1
    }
    stop () {
      this.state = 'inactive'
      calls.stop += 1
      this.ondataavailable?.({ data: new Blob([chunk], { type: 'audio/webm' }) })
      this.onstop?.()
    }
  }
  const track = { stop: () => { calls.tracks += 1 } }
  const nav = {
    mediaDevices: {
      getUserMedia: async (constraints) => {
        calls.constraints = constraints
        return { getTracks: () => [track], getAudioTracks: () => [track] }
      }
    }
  }
  return { win: { MediaRecorder: FakeRecorder, navigator: nav }, nav, calls }
}

test('the script of a note is a text attachment next to the audio', async () => {
  const files = buildVoiceNoteFiles({
    blob: new Blob(['audio-bytes'], { type: 'audio/webm' }),
    mimeType: 'audio/webm;codecs=opus',
    transcript: '  remind me to call the bank  ',
    now: Date.UTC(2026, 4, 12, 9, 30, 0)
  })

  assert.equal(files.length, 2, 'a usable note needs the script AND the audio')
  assert.equal(files[0].name, 'voice-note-2026-05-12T09-30-00-000Z.txt')
  assert.equal(files[0].type, 'text/plain')
  assert.equal(await files[0].text(), 'remind me to call the bank', 'the stored script is trimmed')
  assert.equal(files[1].name, 'voice-note-2026-05-12T09-30-00-000Z.webm')
  // The codec list is dropped: the attachment stores the container only.
  assert.equal(files[1].type, 'audio/webm')
})

test('without a script the note is still attached as audio', () => {
  const files = buildVoiceNoteFiles({
    blob: new Blob(['audio-bytes'], { type: 'audio/webm' }),
    mimeType: 'audio/webm',
    transcript: ''
  })

  assert.equal(files.length, 1)
  assert.equal(files[0].type, 'audio/webm')
})

test('an empty recording produces no attachment at all', () => {
  assert.deepEqual(buildVoiceNoteFiles({ blob: new Blob([]), transcript: 'text' }), [])
})

test('durations and containers are labelled the way the composer shows them', () => {
  assert.equal(formatNoteTime(0), '0:00')
  assert.equal(formatNoteTime(72), '1:12')
  assert.equal(formatNoteTime(NOTE_MAX_SECONDS), '5:00')
  assert.equal(noteAudioExtension('audio/mp4'), 'm4a')
  assert.equal(noteAudioExtension('audio/ogg;codecs=opus'), 'ogg')
  assert.equal(noteAudioExtension('audio/webm;codecs=opus'), 'webm')
})

test('the assistant records the note and writes its script', async () => {
  const browser = fakeBrowser()
  const states = []
  const transcribed = []
  const recorder = createVoiceNoteRecorder({
    win: browser.win,
    nav: browser.nav,
    language: 'es-ES',
    serverTranscribe: async (blob, language) => {
      transcribed.push({ size: blob.size, type: blob.type, language })
      return 'recuérdame llamar al banco'
    },
    onStateChange: (state) => states.push(state)
  })

  assert.equal(await recorder.start(), true)
  assert.equal(recorder.isRecording(), true)
  assert.equal(browser.calls.start, 1, 'the assistant opened the recorder')

  const result = await recorder.stop()

  assert.equal(result.cancelled, false)
  assert.equal(result.transcript, 'recuérdame llamar al banco')
  assert.equal(result.files.length, 2)
  assert.equal(result.files[0].type, 'text/plain')
  assert.equal(result.files[1].type, 'audio/webm')
  assert.deepEqual(states, ['recording', 'transcribing', 'idle'])
  assert.equal(transcribed.length, 1, 'one upload to the assistant STT backend')
  assert.equal(transcribed[0].language, 'es-ES')
  assert.ok(transcribed[0].size > 0)
  assert.equal(recorder.isRecording(), false)
  assert.equal(browser.calls.tracks, 1, 'the microphone is released')
})

test('a cancelled note keeps nothing and releases the microphone', async () => {
  const browser = fakeBrowser()
  const recorder = createVoiceNoteRecorder({
    win: browser.win,
    nav: browser.nav,
    serverTranscribe: async () => 'should not be called'
  })

  await recorder.start()
  const result = await recorder.stop({ cancel: true })

  assert.equal(result.cancelled, true)
  assert.deepEqual(result.files, [])
  assert.equal(result.transcript, '')
  assert.equal(browser.calls.tracks, 1)
})

test('a transcription failure still delivers the audio and reports the error', async () => {
  const browser = fakeBrowser()
  const errors = []
  const recorder = createVoiceNoteRecorder({
    win: browser.win,
    nav: browser.nav,
    serverTranscribe: async () => { throw new Error('stt offline') },
    onError: (error) => errors.push(error.message)
  })

  await recorder.start()
  const result = await recorder.stop()

  assert.deepEqual(errors, ['stt offline'])
  assert.equal(result.transcript, '')
  assert.equal(result.files.length, 1, 'the audio is never lost')
  assert.equal(result.files[0].type, 'audio/webm')
})

test('without a transcription backend the note is audio only', async () => {
  const browser = fakeBrowser()
  const recorder = createVoiceNoteRecorder({ win: browser.win, nav: browser.nav })

  await recorder.start()
  const result = await recorder.stop()

  assert.equal(result.transcript, '')
  assert.equal(result.files.length, 1)
})

test('a browser without a microphone fails loudly instead of recording', async () => {
  const recorder = createVoiceNoteRecorder({ win: {}, nav: {} })

  await assert.rejects(() => recorder.start(), /Microphone access is not available/)
})

test('the composer mic asks the assistant instead of recording on its own', () => {
  // No MediaRecorder in the composer: the assistant owns the microphone.
  assert.doesNotMatch(composer, /new MediaRecorder/)
  assert.doesNotMatch(composer, /getUserMedia/)
  assert.doesNotMatch(composer, /recordingChunks/)
  // The mic starts the assistant's note and uploads what it produced.
  assert.match(composer, /dispatch\('voice\/startVoiceNote'/)
  assert.match(composer, /dispatch\('voice\/stopVoiceNote'/)
  assert.match(composer, /this\.\$emit\('upload-files', result\.files\)/)
  // Escape still cancels the note it started.
  assert.match(composer, /stopVoiceNoteRecording\(true\)/)
})

test('the toolbar mic says what it does', () => {
  assert.match(toolbar, /data-tip="Take a voice note with the assistant"/)
  assert.match(toolbar, /\$emit\('start-voice-note'\)/)
  assert.match(toolbar, /\$emit\('stop-voice-note'\)/)
})

test('the assistant store owns the note recorder and its state', () => {
  assert.match(store, /import \{\n(\s+.*\n)*\s+createVoiceNoteRecorder,/)
  assert.match(store, /async startVoiceNote\(\{ state, commit, dispatch \}/)
  assert.match(store, /async stopVoiceNote\(\{ commit, dispatch \}/)
  assert.match(store, /noteRecorder = createVoiceNoteRecorder\(\{/)
  // The script is written by the assistant's own STT backend.
  assert.match(store, /\$storex\.api\.voice\.transcribe\(blob, state\.language\)/)
  // State the composer mirrors while recording.
  assert.match(store, /note: \{\n\s+active: false,/)
  assert.match(store, /noteLabel: state =>/)
})
