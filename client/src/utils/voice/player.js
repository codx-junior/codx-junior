/**
 * Speech output for the voice call.
 *
 * Default: the browser's `SpeechSynthesis` (free, no configuration, works
 * offline). When the server has a configured TTS provider the store can pass a
 * `serverAudio` function; if it fails for any reason the player falls back to
 * the browser voice instead of breaking the call.
 *
 * The player owns a QUEUE, and that queue is what makes a call sound fluent:
 *
 * - `enqueue()` hands a sentence over and returns immediately, so the store can
 *   give the next sentence while the current one is still being heard. The old
 *   `speak()`-per-sentence loop cancelled the engine before every sentence and
 *   left a hole of 100-300 ms between two of them; a server voice also paid the
 *   whole synthesis round trip inside that hole.
 * - Every chunk of one sentence is handed to the engine at once: the engine
 *   plays its own queue back to back, so a sentence has no internal silence
 *   (several mobile engines also cut a single long utterance).
 * - The server voice of the sentence ahead is requested while the current one
 *   is still playing (`prefetch`), so a TTS round trip never lands in the
 *   middle of an answer.
 * - `stop()` is synchronous and cancels everything: barge-in, hang up, switch.
 *
 * The module is pure (no Vuex, no DOM beyond the injected globals) so the
 * continuity rules are unit tested in `tests/voicePlayerQueue.test.mjs`.
 */

import { splitForSpeech } from './speechText.js'

const VOICE_LOAD_TIMEOUT_MS = 1200

function browserSynth(win = globalThis) {
  return win?.speechSynthesis || null
}

/**
 * Wait for the voice list to be populated (`voiceschanged` is async on Chrome).
 * @param {SpeechSynthesis} synth
 * @returns {Promise<SpeechSynthesisVoice[]>}
 */
function loadVoices(synth) {
  if (!synth) return Promise.resolve([])
  const current = synth.getVoices?.() || []
  if (current.length) return Promise.resolve(current)
  return new Promise(resolve => {
    let settled = false
    const finish = () => {
      if (settled) return
      settled = true
      try { synth.removeEventListener?.('voiceschanged', finish) } catch (error) { /* ignore */ }
      resolve(synth.getVoices?.() || [])
    }
    try { synth.addEventListener?.('voiceschanged', finish) } catch (error) { /* ignore */ }
    setTimeout(finish, VOICE_LOAD_TIMEOUT_MS)
  })
}

/**
 * Pick the voice that best matches the requested language / name.
 * @param {SpeechSynthesisVoice[]} voices
 * @param {string} language
 * @param {string} voiceName
 * @returns {SpeechSynthesisVoice|null}
 */
export function selectVoice(voices, language = '', voiceName = '') {
  const list = Array.isArray(voices) ? voices : []
  if (!list.length) return null
  if (voiceName) {
    const exact = list.find(voice => voice.name === voiceName)
    if (exact) return exact
  }
  const wanted = String(language || '').toLowerCase()
  if (wanted) {
    const exactLang = list.find(voice => (voice.lang || '').toLowerCase() === wanted)
    if (exactLang) return exactLang
    const base = wanted.split('-')[0]
    const sameBase = list.find(voice =>
      (voice.lang || '').toLowerCase().startsWith(`${base}-`) ||
      (voice.lang || '').toLowerCase() === base
    )
    if (sameBase) return sameBase
  }
  return list.find(voice => voice.default) || list[0]
}

/**
 * Create a speech player.
 *
 * @param {object} options
 * @param {(state: string) => void} [options.onStateChange]
 * @returns {object} `{speak, enqueue, stop, isSpeaking, isSupported, setVolume, getVolume}`
 */
export function createVoicePlayer({ onStateChange = () => {} } = {}) {
  const synth = browserSynth()
  let generation = 0
  let speaking = false
  let audio = null
  let audioUrl = null
  let audioResolve = null
  // Output volume multiplier. The noise ducker lowers it while the room is
  // noisy instead of stopping the answer.
  let volume = 1
  let currentUtterance = null
  // Chunks of the sentence being spoken right now: they all sit in the engine's
  // own queue, so a volume change must reach every one that has not started.
  let activeUtterances = []
  // Resolver of the playback in flight, so `stop()` can release the pump without
  // waiting for an `onend` that a cancel may never fire.
  let playResolve = null
  // Sentences handed over and not finished yet, in playback order.
  const queue = []
  let pumping = false

  const setState = state => {
    try { onStateChange(state) } catch (error) { /* listener error */ }
  }

  function cleanupAudio() {
    if (audio) {
      try { audio.pause() } catch (error) { /* ignore */ }
      audio = null
    }
    if (audioUrl) {
      try { URL.revokeObjectURL(audioUrl) } catch (error) { /* ignore */ }
      audioUrl = null
    }
  }

  /** Release the playback that is in flight (a cancel may never fire `onend`). */
  function releasePlay() {
    if (!playResolve) return
    const resolve = playResolve
    playResolve = null
    resolve()
  }

  function stop() {
    generation++
    // Whatever is still queued is cancelled, not failed: a barge-in is a normal
    // conversation event and must not surface as an error to the caller.
    const dropped = queue.splice(0, queue.length)
    for (const item of dropped) item.resolve({ played: false })
    releasePlay()
    if (audioResolve) {
      // A paused <audio> never fires `ended`: resolve the pending play promise so
      // the pump can finish and the call returns to listening.
      const resolve = audioResolve
      audioResolve = null
      resolve()
    }
    cleanupAudio()
    currentUtterance = null
    activeUtterances = []
    if (synth) {
      try { synth.cancel() } catch (error) { /* ignore */ }
    }
    if (speaking) {
      speaking = false
      setState('idle')
    }
  }

  async function playBlob(blob, onAudioElement = null) {
    cleanupAudio()
    if (!blob || !blob.size) throw new Error('empty audio')
    audioUrl = URL.createObjectURL(blob)
    audio = new Audio(audioUrl)
    try { audio.volume = volume } catch (error) { /* ignore */ }
    // Optional sink used by the meeting recorder: it can route the element
    // through Web Audio to capture the profile voice.
    try { onAudioElement?.(audio) } catch (error) { /* listener error */ }
    await new Promise((resolve, reject) => {
      playResolve = resolve
      audioResolve = resolve
      audio.onended = () => {
        audioResolve = null
        playResolve = null
        resolve()
      }
      audio.onerror = () => {
        audioResolve = null
        playResolve = null
        reject(new Error('could not play the synthesized audio'))
      }
      const promise = audio.play()
      if (promise?.catch) {
        promise.catch(error => {
          audioResolve = null
          playResolve = null
          reject(error)
        })
      }
    })
  }

  /**
   * Speak one sentence with the browser engine.
   *
   * Every chunk is handed to the engine in a single burst so it concatenates
   * them itself: awaiting `onend` before calling `speak()` again is exactly what
   * leaves a silent hole between two sentences.
   */
  async function playBrowser(text, { language, voiceName, rate } = {}, isCancelled) {
    if (!synth) throw new Error('Speech synthesis is not available in this browser')
    const chunks = splitForSpeech(text)
    if (!chunks.length) return
    const voices = await loadVoices(synth)
    if (isCancelled()) return
    const voice = selectVoice(voices, language, voiceName)
    await new Promise((resolve, reject) => {
      let remaining = chunks.length
      let failed = null
      const done = () => {
        remaining -= 1
        if (remaining > 0) return
        playResolve = null
        activeUtterances = []
        if (failed) reject(failed)
        else resolve()
      }
      const utterances = chunks.map(chunk => {
        const utterance = new SpeechSynthesisUtterance(chunk)
        utterance.lang = language || voice?.lang || 'en-US'
        utterance.rate = Number(rate) > 0 ? Number(rate) : 1
        utterance.volume = volume
        if (voice) utterance.voice = voice
        utterance.onstart = () => { currentUtterance = utterance }
        utterance.onend = () => {
          if (currentUtterance === utterance) currentUtterance = null
          activeUtterances = activeUtterances.filter(entry => entry !== utterance)
          done()
        }
        utterance.onerror = event => {
          // `canceled`/`interrupted` happen on stop(); not an error.
          const reason = event?.error || ''
          if (reason !== 'canceled' && reason !== 'interrupted' && !isCancelled()) {
            failed = failed || new Error(`speech synthesis failed: ${reason || 'unknown'}`)
          }
          if (currentUtterance === utterance) currentUtterance = null
          activeUtterances = activeUtterances.filter(entry => entry !== utterance)
          done()
        }
        return utterance
      })
      activeUtterances = utterances.slice()
      playResolve = resolve
      try {
        for (const utterance of utterances) synth.speak(utterance)
      } catch (error) {
        playResolve = null
        reject(error)
      }
    })
  }

  /**
   * Start the server synthesis of *item* now, while the previous sentence is
   * still playing. At most the sentence after the current one is requested, so a
   * long answer never opens one TTS request per sentence at once.
   */
  function prefetch(item) {
    if (!item || item.prefetch) return
    const factory = item.options?.serverAudio
    if (typeof factory !== 'function') return
    item.prefetch = Promise.resolve()
      .then(() => factory(item.text))
      .catch(error => {
        console.warn('[voice] server TTS unavailable, using browser voice', error)
        return null
      })
  }

  async function playItem(item, myGeneration) {
    const isCancelled = () => myGeneration !== generation
    if (isCancelled()) return
    const options = item.options || {}
    if (typeof options.serverAudio === 'function') {
      let blob = null
      try {
        blob = item.prefetch ? await item.prefetch : await options.serverAudio(item.text)
      } catch (error) {
        blob = null
      }
      if (isCancelled()) return
      if (blob) {
        await playBlob(blob, options.onAudioElement || null)
        return
      }
      // No server audio: fall through to the browser voice, which keeps the
      // sentence audible instead of silently skipping it.
    }
    if (isCancelled()) return
    await playBrowser(item.text, options, isCancelled)
  }

  async function pump() {
    if (pumping) return
    pumping = true
    const myGeneration = generation
    try {
      while (queue.length && myGeneration === generation) {
        const item = queue.shift()
        // Request the audio of the sentence after this one before playing this
        // one: the round trip overlaps audio the user is already hearing.
        prefetch(queue[0])
        try {
          await playItem(item, myGeneration)
          item.resolve({ played: myGeneration === generation })
        } catch (error) {
          item.reject(error)
        }
      }
    } finally {
      pumping = false
      if (queue.length) {
        // A sentence was enqueued while the pump was busy with a cancelled
        // batch (a filler took over the channel): keep the queue moving.
        pump()
      } else if (myGeneration === generation) {
        speaking = false
        currentUtterance = null
        activeUtterances = []
        setState('idle')
      }
    }  }

  /**
   * Append *text* to the speech queue and start speaking it as soon as the
   * sentences already queued have been heard.
   *
   * @param {string} text
   * @param {object} [options] same options as `speak()`
   * @returns {Promise<{played: boolean}>} resolves when this text finished;
   *   `played: false` means it was cancelled before it was heard (barge-in).
   */
  function enqueue(text, options = {}) {
    const value = String(text || '').trim()
    if (!value) return Promise.resolve({ played: false })
    const promise = new Promise((resolve, reject) => {
      const item = { text: value, options, resolve, reject }
      queue.push(item)
      // Nothing is playing (or this sentence is the only one waiting): it is
      // next, so pay the synthesis now instead of when the queue reaches it.
      // A burst of sentences arrives at once, so only the head is requested
      // here; the pump asks for the following one while this one plays.
      if (!pumping || queue.length <= 1) prefetch(item)
      if (!speaking) {
        speaking = true
        setState('speaking')
      }
      pump()
    })
    return promise
  }

  return {
    isSupported() {
      return Boolean(synth)
    },
    isSpeaking() {
      return speaking
    },
    /** How many sentences are queued but not heard yet. */
    queued() {
      return queue.length
    },
    /**
     * Output volume multiplier used for the neighbourhood (ducking) and for
     * every utterance that starts afterwards.
     *
     * @param {number} level 0.01 - 1
     * @returns {number} the applied level
     */
    setVolume(level) {
      const next = Math.min(1, Math.max(0.01, Number(level) || 0.01))
      volume = next
      if (audio) {
        try { audio.volume = next } catch (error) { /* ignore */ }
      }
      // The whole sentence sits in the engine queue, so every chunk that has not
      // started must receive the new volume too.
      for (const utterance of activeUtterances) {
        try { utterance.volume = next } catch (error) { /* ignore */ }
      }
      if (currentUtterance) {
        try { currentUtterance.volume = next } catch (error) { /* ignore */ }
      }
      return next
    },
    getVolume() {
      return volume
    },
    enqueue,
    stop,
    /**
     * Speak `text` now, replacing whatever is being said.
     *
     * Kept for the standalone phrases (fillers, progress narration) that must
     * take over the audio channel; the answer uses `enqueue()` so its sentences
     * stay continuous.
     *
     * @param {string} text - already-sanitised speech text.
     * @param {object} [options]
     * @param {string} [options.language]
     * @param {string} [options.voiceName]
     * @param {number} [options.rate]
     * @param {() => Promise<Blob|null>} [options.serverAudio] - optional server TTS.
     * @param {(audio: HTMLAudioElement) => void} [options.onAudioElement]
     *   - optional sink for the server-voice element (recording).
     * @returns {Promise<{played: boolean}>}
     */
    async speak(text, options = {}) {
      const value = String(text || '').trim()
      if (!value) return { played: false }
      stop()
      return enqueue(value, options)
    }
  }
}

export default { createVoicePlayer, selectVoice }
