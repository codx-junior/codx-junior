/**
 * Microphone capture for the voice call.
 *
 * Two engines, one interface:
 *
 * 1. **SpeechRecognition** (Chrome/Edge): live transcription with interim
 *    results; the call feels instant and needs no server round trip.
 * 2. **MediaRecorder + server transcription** (Firefox/Safari or browsers
 *    without SpeechRecognition): records one utterance at a time, detects the
 *    end of speech with the mic level, uploads the clip to
 *    `POST /api/voice/transcribe` and emits the resulting text.
 *
 * The interface is intentionally small: `start`, `pause`, `resume`, `stop`.
 * `pause` is used while the assistant speaks so the microphone does not listen
 * to the speaker (echo) and so the browser does not transcribe codx-junior's
 * own voice.
 */

import { createMicLevelMonitor } from '../audioLevel.js'

const RECOGNITION_RESTART_MS = 250
const FINAL_DEBOUNCE_MS = 500
// End of speech is adaptive (see `createEndpointDetector`): a fixed timer is
// either too short next to a fan or too slow in a quiet room, so the window is
// derived from how far the voice sits above the learned noise floor. This is the
// client half of the server VAD in `api/codx/junior/voice/vad.py`.
const MIN_UTTERANCE_MS = 800
const MAX_UTTERANCE_MS = 30000
// Only gates the UI pulse reported by the level monitor; the endpoint decides
// with its own adaptive threshold.
const SPEECH_LEVEL = 16
const MIN_BLOB_BYTES = 1000
const ENDPOINT_DEFAULTS = Object.freeze({
  minSilenceMs: 450,
  maxSilenceMs: 1400,
  speechMargin: 8,
  noiseFloorAlpha: 0.06,
  initialNoiseFloor: 4,
  // The first ~600 ms only listen: without them a noisy room would be
  // classified as speech at once and its floor would never be learned.
  warmupFrames: 6,
  warmupAlpha: 0.6
})

/**
 * Adaptive end-of-speech detector for the recorder engine.
 *
 * A fixed silence timer cannot win: short enough to feel instant in a quiet
 * room is too short next to a fan, long enough to survive a noisy room makes
 * every turn wait. This learns the room instead.
 *
 * - `noiseFloor` is an EMA of the input level **while nobody speaks**, so it
 *   tracks the actual room instead of a constant (the server VAD learns its
 *   floor the same way, from the low percentile of frame energies).
 * - The speech threshold is `noiseFloor + speechMargin`, with a sane minimum.
 * - The silence window is interpolated by signal-to-noise ratio between
 *   `minSilenceMs` (voice well above the floor) and `maxSilenceMs` (voice
 *   barely above it), so a clean room ends the turn about three times faster
 *   than the old fixed 1.4 s.
 *
 * Pure and dependency-free so it can be tested without a microphone.
 *
 * @param {object} [options] Overrides of `ENDPOINT_DEFAULTS`.
 * @returns {{update: Function, reset: Function, getNoiseFloor: Function, getThreshold: Function}}
 */
export function createEndpointDetector(options = {}) {
  const {
    minSilenceMs,
    maxSilenceMs,
    speechMargin,
    noiseFloorAlpha,
    initialNoiseFloor,
    warmupFrames,
    warmupAlpha
  } = { ...ENDPOINT_DEFAULTS, ...options }
  let noiseFloor = initialNoiseFloor
  let observations = 0
  let threshold = Math.max(6, Math.round(noiseFloor + speechMargin))
  let speaking = false
  let startedAt = 0
  let lastVoiceAt = 0
  let peak = 0

  function recomputeThreshold() {
    threshold = Math.max(6, Math.round(noiseFloor + speechMargin))
  }

  // `snr` 2 (barely above the floor) -> the long window, `snr` 8+ -> the short
  // one, linearly in between.
  function silenceWindow() {
    const snr = peak / Math.max(1, noiseFloor)
    const ratio = Math.min(1, Math.max(0, (snr - 2) / 6))
    return Math.round(maxSilenceMs - (maxSilenceMs - minSilenceMs) * ratio)
  }

  function reset(now = 0) {
    speaking = false
    startedAt = now
    lastVoiceAt = now
    peak = 0
  }

  function update(level, now = 0) {
    if (observations < warmupFrames) {
      // Warm-up: learn the room fast and classify nothing yet. A turn cannot end
      // here anyway (`MIN_UTTERANCE_MS` is longer than the warm-up).
      observations += 1
      noiseFloor = noiseFloor * (1 - warmupAlpha) + level * warmupAlpha
      recomputeThreshold()
      return {
        speaking: false,
        endpoint: false,
        warmingUp: true,
        threshold,
        silenceMs: maxSilenceMs,
        noiseFloor
      }
    }
    if (!speaking) {
      if (level < threshold) {
        // Only silence teaches the floor: a loud answer must not raise it.
        noiseFloor = noiseFloor * (1 - noiseFloorAlpha) + level * noiseFloorAlpha
        recomputeThreshold()
        return {
          speaking: false,
          endpoint: false,
          threshold,
          silenceMs: maxSilenceMs,
          noiseFloor
        }
      }
      speaking = true
      startedAt = now
      lastVoiceAt = now
      peak = level
      return {
        speaking: true,
        endpoint: false,
        threshold,
        silenceMs: silenceWindow(),
        noiseFloor
      }
    }
    if (level >= threshold) {
      lastVoiceAt = now
      if (level > peak) peak = level
    }
    const silenceMs = silenceWindow()
    if (now - lastVoiceAt > silenceMs) {
      speaking = false
      peak = 0
      return { speaking: false, endpoint: true, threshold, silenceMs, noiseFloor }
    }
    return { speaking: true, endpoint: false, threshold, silenceMs, noiseFloor }
  }

  return {
    update,
    reset,
    getNoiseFloor: () => noiseFloor,
    getThreshold: () => threshold
  }
}

/**
 * Detect the browser engines available for a call.
 * @param {Window} [win]
 * @param {Navigator} [nav]
 * @returns {{speechRecognition: boolean, speechSynthesis: boolean, microphone: boolean, mediaRecorder: boolean}}
 */
export function detectVoiceSupport(win = globalThis, nav = globalThis?.navigator) {
  const SpeechRecognition = win?.SpeechRecognition || win?.webkitSpeechRecognition
  return {
    speechRecognition: Boolean(SpeechRecognition),
    speechSynthesis: Boolean(win?.speechSynthesis),
    microphone: Boolean(nav?.mediaDevices?.getUserMedia),
    mediaRecorder: Boolean(win?.MediaRecorder)
  }
}

/**
 * Best recording mime type the browser supports.
 * @returns {string}
 */
export function pickRecordingMimeType(win = globalThis) {
  const candidates = [
    'audio/webm;codecs=opus',
    'audio/webm',
    'audio/ogg;codecs=opus',
    'audio/mp4'
  ]
  return (
    candidates.find(type => win?.MediaRecorder?.isTypeSupported?.(type)) || ''
  )
}

/**
 * Create the microphone capture used by the call overlay.
 *
 * @param {object} options
 * @param {string} [options.language]
 * @param {(blob: Blob) => Promise<string>} [options.serverTranscribe]
 * @param {(text: string) => void} [options.onFinal]
 * @param {(text: string) => void} [options.onInterim]
 * @param {(level: number) => void} [options.onLevel]
 * @param {(error: Error) => void} [options.onError]
 * @param {(state: string) => void} [options.onStateChange]
 * @returns {{start: Function, pause: Function, resume: Function, stop: Function, getMode: Function, isRunning: Function}}
 */
export function createVoiceCapture({
  language = 'en-US',
  serverTranscribe = null,
  onFinal = () => {},
  onInterim = () => {},
  onLevel = () => {},
  onError = () => {},
  onStateChange = () => {}
} = {}) {
  const win = globalThis
  const nav = win?.navigator
  const support = detectVoiceSupport(win, nav)
  const mode = support.speechRecognition ? 'recognition' : 'recorder'

  let running = false
  let paused = false

  // Recognition state
  let recognition = null
  let restartTimer = null
  let finalTimer = null
  let pendingFinal = ''
  let lastRecognitionError = ''

  // Recorder state
  let stream = null
  let recorder = null
  let recorderMimeType = ''
  let chunks = []
  let levelMonitor = null
  let utteranceStartedAt = 0
  let lastVoiceAt = 0
  let speechDetected = false
  let discarding = false
  // A pause asked for by the mute button keeps the recorded utterance so it is
  // transcribed instead of thrown away.
  let flushOnPause = false
  // A short answer ("sí", "vale", "no") reaches its end of speech before
  // `MIN_UTTERANCE_MS`. Forgetting that signal made the recorder wait for a
  // SECOND silence window before closing the turn: half a second of dead air
  // for exactly the answers a conversation uses most.
  let endpointPending = false
  let maxUtteranceTimer = null
  let transcribing = false
  // Adaptive end of speech for the recorder engine (Firefox/Safari and any
  // browser without SpeechRecognition).
  const endpointDetector = createEndpointDetector()

  const setState = state => {
    try { onStateChange(state) } catch (error) { /* listener error */ }
  }

  const fail = error => {
    try { onError(error instanceof Error ? error : new Error(String(error))) }
    catch (listenerError) { /* listener error */ }
  }

  // ── SpeechRecognition ────────────────────────────────────────────────

  function flushFinal() {
    if (finalTimer) clearTimeout(finalTimer)
    finalTimer = null
    const text = pendingFinal.trim()
    pendingFinal = ''
    if (text) onFinal(text)
  }

  function scheduleFinalFlush() {
    if (finalTimer) clearTimeout(finalTimer)
    finalTimer = setTimeout(flushFinal, FINAL_DEBOUNCE_MS)
  }

  function startRecognition() {
    const SpeechRecognition =
      win?.SpeechRecognition || win?.webkitSpeechRecognition
    if (!SpeechRecognition) {
      fail(new Error('Speech recognition is not available in this browser'))
      return
    }
    try {
      recognition = new SpeechRecognition()
      recognition.lang = language
      recognition.continuous = true
      recognition.interimResults = true
      recognition.maxAlternatives = 1

      recognition.onresult = event => {
        let interim = ''
        let final = ''
        for (let index = event.resultIndex; index < event.results.length; index++) {
          const result = event.results[index]
          const text = result?.[0]?.transcript || ''
          if (result.isFinal) final += `${text} `
          else interim += text
        }
        if (interim) onInterim(interim.trim())
        if (final.trim()) {
          pendingFinal += `${final.trim()} `
          onInterim('')
          scheduleFinalFlush()
        }
      }

      recognition.onerror = event => {
        const reason = event?.error || 'unknown'
        lastRecognitionError = reason
        if (reason === 'not-allowed' || reason === 'service-not-allowed') {
          running = false
          fail(new Error('Microphone permission was denied'))
          return
        }
        // `no-speech`, `aborted` and transient `network` errors are normal:
        // `onend` restarts recognition.
        if (reason === 'network' && !paused) {
          fail(new Error('Speech recognition network error'))
        }
      }

      recognition.onend = () => {
        recognition = null
        if (!running || paused) return
        if (restartTimer) clearTimeout(restartTimer)
        restartTimer = setTimeout(() => {
          restartTimer = null
          if (running && !paused) startRecognition()
        }, RECOGNITION_RESTART_MS)
      }

      recognition.start()
      setState('listening')
    } catch (error) {
      recognition = null
      fail(error)
    }
  }

  function stopRecognition({ abort = false } = {}) {
    if (restartTimer) {
      clearTimeout(restartTimer)
      restartTimer = null
    }
    if (finalTimer) {
      clearTimeout(finalTimer)
      finalTimer = null
    }
    if (abort) pendingFinal = ''
    const current = recognition
    recognition = null
    if (!current) return
    if (abort) {
      try { current.abort() } catch (error) { /* already stopped */ }
      return
    }
    // A PAUSE is not a teardown: the user muted the microphone, or the
    // assistant started speaking. `abort()` destroys the audio session and, on
    // several engines (Android Chrome, Safari), also cuts the assistant's own
    // voice while it speaks — which is exactly what a mute press must never do.
    // `stop()` ends the recognition alone, so the assistant keeps speaking.
    // The pending text was already flushed by the caller, so anything the
    // recognizer still emits is dropped instead of turning into a barge-in.
    try {
      current.onresult = null
      current.onerror = null
      current.onend = null
      current.stop()
    } catch (error) { /* already stopped */ }
  }

  // ── MediaRecorder fallback ───────────────────────────────────────────

  function clearRecorderTimers() {
    if (maxUtteranceTimer) {
      clearTimeout(maxUtteranceTimer)
      maxUtteranceTimer = null
    }
  }

  function stopStream() {
    if (stream) {
      try { stream.getTracks().forEach(track => track.stop()) } catch (error) { /* ignore */ }
      stream = null
    }
    if (levelMonitor) {
      try { levelMonitor.stop() } catch (error) { /* ignore */ }
      levelMonitor = null
    }
    onLevel(0)
  }

  function restartRecorder(delay = 200) {
    if (!running || paused) return
    setTimeout(() => {
      if (running && !paused) recordOnce()
    }, delay)
  }

  async function handleRecorderStop() {
    const currentChunks = chunks
    chunks = []
    const wasDiscarding = discarding
    discarding = false
    const hadSpeech = speechDetected
    speechDetected = false
    clearRecorderTimers()

    const flushing = flushOnPause
    flushOnPause = false
    if (!running || (paused && !flushing) || wasDiscarding) return
    if (!hadSpeech) {
      if (paused) stopStream()
      restartRecorder(50)
      return
    }
    const blob = new Blob(currentChunks, {
      type: recorderMimeType || 'audio/webm'
    })
    if (blob.size < MIN_BLOB_BYTES) {
      if (paused) stopStream()
      restartRecorder(50)
      return
    }
    if (!serverTranscribe) {
      if (paused) stopStream()
      fail(
        new Error(
          'This browser cannot transcribe speech and no server transcription ' +
            'backend is configured. You can type instead.'
        )
      )
      setState('error')
      return
    }
    transcribing = true
    setState('transcribing')
    try {
      const text = await serverTranscribe(blob)
      if (text && text.trim()) onFinal(text.trim())
    } catch (error) {
      fail(error)
    } finally {
      transcribing = false
    }
    if (paused) stopStream()
    restartRecorder(50)
  }

  function stopRecorder({ discard = false } = {}) {
    clearRecorderTimers()
    discarding = discard
    const current = recorder
    recorder = null
    if (current && current.state !== 'inactive') {
      try { current.stop() } catch (error) { /* already stopped */ }
    }
  }

  function recordOnce() {
    if (!running || paused) return
    if (!stream) {
      openStream().then(recordOnce).catch(error => fail(error))
      return
    }
    if (!win?.MediaRecorder) {
      fail(new Error('Audio recording is not available in this browser'))
      return
    }
    chunks = []
    speechDetected = false
    endpointPending = false
    utteranceStartedAt = Date.now()
    lastVoiceAt = utteranceStartedAt
    endpointDetector.reset(utteranceStartedAt)
    const mimeType = pickRecordingMimeType(win)
    try {
      recorder = new win.MediaRecorder(
        stream,
        mimeType ? { mimeType } : undefined
      )
      recorderMimeType = recorder.mimeType || mimeType || 'audio/webm'
    } catch (error) {
      fail(error)
      return
    }
    recorder.ondataavailable = event => {
      if (event.data?.size) chunks.push(event.data)
    }
    recorder.onstop = () => handleRecorderStop()
    try {
      recorder.start(250)
      setState('listening')
    } catch (error) {
      fail(error)
      return
    }
    maxUtteranceTimer = setTimeout(() => {
      if (recorder) stopRecorder()
    }, MAX_UTTERANCE_MS)
  }

  function handleLevel(level) {
    onLevel(level)
    if (!running || paused || !recorder) return
    const now = Date.now()
    const signal = endpointDetector.update(level, now)
    if (signal.speaking) {
      speechDetected = true
      lastVoiceAt = now
    }
    if (signal.endpoint) endpointPending = true
    // Close the turn as soon as both conditions hold: the end of speech was
    // detected and the utterance is long enough to be worth transcribing. A
    // short answer therefore closes on the first frame after the minimum
    // instead of waiting for the next silence window.
    if (
      endpointPending &&
      speechDetected &&
      now - utteranceStartedAt > MIN_UTTERANCE_MS
    ) {
      endpointPending = false
      stopRecorder()
    }  }

  async function openStream() {
    if (stream) return stream
    if (!nav?.mediaDevices?.getUserMedia) {
      throw new Error('Microphone access is not available in this browser')
    }
    stream = await nav.mediaDevices.getUserMedia({
      audio: {
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true
      },
      video: false
    })
    levelMonitor = createMicLevelMonitor({
      onLevel: handleLevel,
      threshold: SPEECH_LEVEL
    })
    levelMonitor.start(stream)
    return stream
  }

  async function startRecorder() {
    if (transcribing) return
    try {
      await openStream()
      if (!running || paused) {
        stopStream()
        return
      }
      recordOnce()
    } catch (error) {
      const denied =
        error?.name === 'NotAllowedError' || error?.name === 'SecurityError'
      fail(
        new Error(
          denied
            ? 'Microphone permission was denied'
            : `Could not open the microphone: ${error?.message || error}`
        )
      )
    }
  }

  // ── public interface ─────────────────────────────────────────────────

  return {
    getMode() {
      return mode
    },
    isRunning() {
      return running && !paused
    },
    async start() {
      if (running && !paused) return
      running = true
      paused = false
      if (mode === 'recognition') startRecognition()
      else await startRecorder()
    },
    /**
     * Stop listening on the microphone.
     *
     * `flush` is used when the USER mutes the microphone: whatever was already
     * recognized is emitted as a final transcript before the capture stops, so
     * the words are never lost. Without `flush` (the assistant starts speaking)
     * a half sentence stays pending and is completed on the next result.
     *
     * @param {object} [options]
     * @param {boolean} [options.flush]
     */
    pause({ flush = false } = {}) {
      if (!running) return
      if (paused) {
        // Already paused (the assistant is speaking) but the mute press must
        // still not swallow the text the recognizer had produced.
        if (flush && mode === 'recognition') flushFinal()
        return
      }
      paused = true
      if (mode === 'recognition') {
        if (flush) flushFinal()
        else onInterim('')
        stopRecognition({ abort: false })
      } else {
        if (flush) {
          // Keep the clip: it is transcribed and delivered, not discarded.
          flushOnPause = true
          stopRecorder({ discard: false })
          // The stream is closed once the clip is transcribed: stopping the
          // tracks now would truncate the recording.
        } else {
          stopRecorder({ discard: true })
          stopStream()
        }
      }
      onInterim('')
      setState('paused')
    },
    async resume() {
      if (!running || !paused) return
      paused = false
      if (mode === 'recognition') startRecognition()
      else await startRecorder()
    },
    stop() {
      running = false
      paused = false
      if (mode === 'recognition') stopRecognition({ abort: true })
      else {
        stopRecorder({ discard: true })
        stopStream()
      }
      onInterim('')
      setState('idle')
    }
  }
}

export default { createVoiceCapture, detectVoiceSupport, pickRecordingMimeType }
