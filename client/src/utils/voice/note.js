/**
 * Voice notes recorded by the voice assistant.
 *
 * A note is not a plain audio attachment: no model decodes audio, so a note is
 * published as TWO attachments — the script (text) and the audio itself — and the
 * chat prompt names the pair (`## Attachments`) next to the `chat_attachment`
 * tool, so the assistant reads the script on demand instead of paying for it on
 * every turn.
 *
 * The recorder belongs to the VOICE ASSISTANT (see `store/voice.js`), never to
 * the composer: the assistant owns the microphone, the transcription
 * (`POST /api/voice/transcribe`, the same backend a call uses) and the two
 * files, and the composer only uploads what the assistant produced.
 */

import { createMicLevelMonitor } from '../audioLevel.js'

export const NOTE_MAX_SECONDS = 300

// First codec container the browser can actually record.
export const NOTE_MIME_CANDIDATES = Object.freeze([
  'audio/webm;codecs=opus',
  'audio/webm',
  'audio/ogg;codecs=opus',
  'audio/mp4'
])

// Below this a blob is microphone noise, not a note.
const MIN_NOTE_BYTES = 1000
// Only gates the UI pulse reported by the level monitor.
const SPEECH_LEVEL = 16

/**
 * @param {object} [win] Window-like object (`MediaRecorder` source).
 * @return {string} A mime type the browser can record, empty when unknown.
 */
export function pickNoteMimeType(win = globalThis) {
  const supports = win?.MediaRecorder?.isTypeSupported
  if (!supports) return ''
  return NOTE_MIME_CANDIDATES.find(type => supports.call(win.MediaRecorder, type)) || ''
}

/**
 * Container extension of a recorded note (`audio/mp4` → `m4a`).
 *
 * @param {string} [mimeType]
 * @return {string}
 */
export function noteAudioExtension(mimeType = '') {
  const type = String(mimeType || '').toLowerCase()
  // `audio/webm;codecs=opus` is WEBM: the codec list never picks the container.
  if (type.includes('webm')) return 'webm'
  if (type.includes('mp4') || type.includes('m4a') || type.includes('aac')) return 'm4a'
  if (type.includes('ogg') || type.includes('opus')) return 'ogg'
  if (type.includes('wav')) return 'wav'
  if (type.includes('mpeg') || type.includes('mp3')) return 'mp3'
  return 'webm'
}

/**
 * `m:ss` label of a note duration.
 *
 * @param {number} [seconds]
 * @return {string}
 */
export function formatNoteTime(seconds = 0) {
  const total = Math.max(0, Math.floor(Number(seconds) || 0))
  const minutes = Math.floor(total / 60)
  return `${minutes}:${`${total % 60}`.padStart(2, '0')}`
}

/**
 * Build the two attachments of a voice note.
 *
 * The script comes first so a preview lists it before the audio, and both share
 * one stem (`voice-note-<stamp>`) so the prompt pairs them by name — the same
 * rule the Python side applies (`api/codx/junior/chat/voice_notes.py`).
 *
 * @param {object} options
 * @param {Blob} options.blob Recorded audio.
 * @param {string} [options.mimeType] Container type of `blob`.
 * @param {string} [options.transcript] Script written by the assistant.
 * @param {number} [options.now] Timestamp used for the stem (tests).
 * @param {Function} [options.FileImpl] `File` constructor (tests).
 * @return {File[]} The script (when there is one) and the audio.
 */
export function buildVoiceNoteFiles({
  blob,
  mimeType = '',
  transcript = '',
  now = Date.now(),
  FileImpl = globalThis?.File
} = {}) {
  const stamp = new Date(now).toISOString().replace(/[:.]/g, '-')
  const baseName = `voice-note-${stamp}`
  const script = String(transcript || '').trim()
  // `MediaRecorder.mimeType` carries the codec list ("audio/webm;codecs=opus").
  // The attachment stores the container type only: a bare mime type keeps the
  // `data:` URL used by the preview player valid in every browser and avoids the
  // attachment type being rejected when the message is persisted.
  const fileType = String(mimeType || 'audio/webm').split(';')[0].trim() || 'audio/webm'
  const make = (parts, name, type) => {
    if (typeof FileImpl === 'function') return new FileImpl(parts, name, { type, lastModified: now })
    // Very old runtimes: a named blob keeps the upload path working.
    const named = new Blob(parts, { type })
    Object.defineProperty(named, 'name', { value: name, configurable: true })
    return named
  }
  // A script without its recording would be a stray text file: no audio, no note.
  if (!blob || !blob.size) return []
  const files = []
  if (script) files.push(make([script], `${baseName}.txt`, 'text/plain'))
  if (blob && blob.size) files.push(make([blob], `${baseName}.${noteAudioExtension(fileType)}`, fileType))
  return files
}

/**
 * Recorder used by the assistant for a voice note.
 *
 * One note is one continuous recording (unlike the call, which closes a turn on
 * every end of speech): the user decides when it ends, and the script is written
 * once at the end by the assistant's transcription backend.
 *
 * @param {object} [options]
 * @param {string} [options.language] Speech language sent to the backend.
 * @param {(blob: Blob) => Promise<string>} [options.serverTranscribe] Assistant STT.
 * @param {number} [options.maxSeconds] Hard cap of one note.
 * @param {(level: number) => void} [options.onLevel]
 * @param {(seconds: number) => void} [options.onTick]
 * @param {(state: string) => void} [options.onStateChange] `recording|transcribing|idle`.
 * @param {(error: Error) => void} [options.onError]
 * @param {object} [options.win] Window-like object (tests).
 * @param {object} [options.nav] Navigator-like object (tests).
 * @param {Function} [options.FileImpl] `File` constructor (tests).
 * @returns {{start: Function, stop: Function, isRecording: Function, seconds: Function}}
 */
export function createVoiceNoteRecorder({
  language = 'en-US',
  serverTranscribe = null,
  maxSeconds = NOTE_MAX_SECONDS,
  onLevel = () => {},
  onTick = () => {},
  onStateChange = () => {},
  onError = () => {},
  win = globalThis,
  nav = globalThis?.navigator,
  FileImpl = globalThis?.File
} = {}) {
  let stream = null
  let recorder = null
  let levelMonitor = null
  let mimeType = ''
  let chunks = []
  let seconds = 0
  let tickTimer = null
  let recording = false

  const setState = state => {
    try { onStateChange(state) } catch (error) { /* listener error */ }
  }

  const fail = error => {
    try { onError(error instanceof Error ? error : new Error(String(error))) }
    catch (listenerError) { /* listener error */ }
  }

  function stopTick() {
    if (tickTimer) clearInterval(tickTimer)
    tickTimer = null
  }

  function stopStream() {
    if (levelMonitor) {
      try { levelMonitor.stop() } catch (error) { /* already stopped */ }
      levelMonitor = null
    }
    if (stream) {
      try { stream.getTracks().forEach(track => track.stop()) } catch (error) { /* ignore */ }
      stream = null
    }
    onLevel(0)
  }

  function startLevelMonitor() {
    const AudioContext = win?.AudioContext || win?.webkitAudioContext
    // No Web Audio (very old browsers, node tests): the note still records, it
    // simply has no level pulse.
    if (!AudioContext || !stream) return
    levelMonitor = createMicLevelMonitor({
      onLevel,
      threshold: SPEECH_LEVEL
    })
    try { levelMonitor.start(stream) } catch (error) { levelMonitor = null }
  }

  function closeRecorder() {
    return new Promise(resolve => {
      const current = recorder
      const blob = () => new Blob(chunks, { type: mimeType || 'audio/webm' })
      recorder = null
      if (!current || current.state === 'inactive') {
        const flushed = blob()
        chunks = []
        resolve(flushed)
        return
      }
      current.onstop = () => {
        const recorded = blob()
        chunks = []
        resolve(recorded)
      }
      try { current.stop() } catch (error) {
        const recorded = blob()
        chunks = []
        resolve(recorded)
      }
    })
  }

  return {
    seconds() {
      return seconds
    },
    isRecording() {
      return recording
    },

    /**
     * Open the microphone and start the note.
     *
     * @return {Promise<boolean>} True once the recorder is running.
     */
    async start() {
      if (recording) return true
      if (!nav?.mediaDevices?.getUserMedia) {
        throw new Error('Microphone access is not available in this browser')
      }
      if (!win?.MediaRecorder) {
        throw new Error('Audio recording is not available in this browser')
      }
      stream = await nav.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
        video: false
      })
      const picked = pickNoteMimeType(win)
      try {
        recorder = new win.MediaRecorder(stream, picked ? { mimeType: picked } : undefined)
      } catch (error) {
        // A codec the browser advertises but refuses: fall back to the default.
        recorder = new win.MediaRecorder(stream)
      }
      mimeType = recorder.mimeType || picked || 'audio/webm'
      chunks = []
      seconds = 0
      recorder.ondataavailable = event => {
        if (event.data?.size) chunks.push(event.data)
      }
      startLevelMonitor()
      try {
        // A timeslice delivers chunks while recording, so a long note is never
        // held in one single blob at the end.
        recorder.start(1000)
      } catch (error) {
        stopStream()
        recorder = null
        throw error
      }
      recording = true
      setState('recording')
      onTick(0)
      stopTick()
      tickTimer = setInterval(() => {
        seconds += 1
        onTick(seconds)
        if (seconds >= maxSeconds) {
          // The cap is enforced by the owner (store/voice.js), which stops the
          // note through the normal path so the files are still produced.
          stopTick()
        }
      }, 1000)
      return true
    },

    /**
     * Close the note, transcribe it with the assistant and build the files.
     *
     * @param {object} [options]
     * @param {boolean} [options.cancel] Discard the audio instead of publishing it.
     * @return {Promise<{cancelled: boolean, audio: Blob|null, mimeType: string,
     *   transcript: string, seconds: number, files: File[]}>}
     */
    async stop({ cancel = false } = {}) {
      if (!recording && !recorder) {
        return { cancelled: true, audio: null, mimeType: '', transcript: '', seconds, files: [] }
      }
      recording = false
      stopTick()
      const recordedSeconds = seconds
      seconds = 0
      onTick(0)
      let audio = null
      try {
        audio = await closeRecorder()
      } finally {
        stopStream()
      }
      if (cancel || !audio || audio.size < MIN_NOTE_BYTES) {
        setState('idle')
        return {
          cancelled: true,
          audio: null,
          mimeType: mimeType || '',
          transcript: '',
          seconds: recordedSeconds,
          files: []
        }
      }
      let transcript = ''
      if (serverTranscribe) {
        setState('transcribing')
        try {
          transcript = String((await serverTranscribe(audio, language)) || '').trim()
        } catch (error) {
          // The audio is still delivered: only the script is missing.
          fail(error)
        }
      }
      setState('idle')
      return {
        cancelled: false,
        audio,
        mimeType,
        transcript,
        seconds: recordedSeconds,
        files: buildVoiceNoteFiles({ blob: audio, mimeType, transcript, FileImpl })
      }
    }
  }
}

export default {
  NOTE_MAX_SECONDS,
  NOTE_MIME_CANDIDATES,
  buildVoiceNoteFiles,
  createVoiceNoteRecorder,
  formatNoteTime,
  noteAudioExtension,
  pickNoteMimeType
}
