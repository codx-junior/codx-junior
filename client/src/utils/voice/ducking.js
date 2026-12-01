/**
 * Noise handling rules for the voice call (ducking instead of interrupting).
 *
 * Two detectors feed the call:
 *
 * 1. **SpeechRecognition** — understands words. Only this detector can decide
 *    that the user is *speaking*, so only it hands the turn over (barge-in).
 * 2. **Microphone level** — knows loudness but not meaning: a door, a fan or a
 *    chair is indistinguishable from a voice. It must never cut the answer.
 *    When it hears noise it ducks (lowers the assistant's own volume) and the
 *    answer keeps going; when the noise stops the volume is restored.
 *
 * The only exception is a browser with no recognizer at all: there the level
 * monitor is the sole way to interrupt, so a very loud, sustained signal still
 * hands the turn over (otherwise the call would be uninterruptible).
 *
 * Pure module (clock and output injected) so the rules are unit tested.
 */

/** Volume applied while noise is around (35 % of the normal one). */
export const DUCK_VOLUME = 0.35
/** Noise must last this long before the volume goes down (spike immunity). */
export const DUCK_HOLD_MS = 160
/** Quiet time before the normal volume comes back. */
export const DUCK_RESTORE_MS = 900
/** Minimum level that counts as noise while the assistant speaks. */
export const MIN_NOISE_LEVEL = 16
/** Noise threshold above the learned ambient level. */
export const NOISE_MARGIN = 6
/** Level loud enough to interrupt when there is no speech recognizer. */
export const LEVEL_ONLY_INTERRUPT_LEVEL = 46
/** Sustained time required for that level-only interruption. */
export const LEVEL_ONLY_INTERRUPT_MS = 900

/**
 * Level that counts as noise for a known ambient level.
 * @param {number} ambientLevel
 * @returns {number}
 */
export function noiseThreshold(ambientLevel) {
  return Math.max(MIN_NOISE_LEVEL, Number(ambientLevel || 0) + NOISE_MARGIN)
}

/**
 * Whether a level is loud enough to be noise (not necessarily speech).
 * @param {number} level
 * @param {number} ambientLevel
 * @returns {boolean}
 */
export function isNoiseLevel(level, ambientLevel) {
  return Number(level || 0) >= noiseThreshold(ambientLevel)
}

/**
 * Whether the microphone may listen at all.
 *
 * A muted microphone must not produce turns: the capture is stopped, the
 * barge-in detectors are never started and any level they still report is
 * ignored, so background noise cannot cut or interrupt the conversation.
 *
 * @param {object} input
 * @param {boolean} [input.muted]
 * @param {string} [input.sessionStatus]
 * @returns {boolean}
 */
export function micMonitoringAllowed({ muted = false, sessionStatus = 'active' } = {}) {
  return !muted && sessionStatus === 'active'
}

/**
 * Whether a level-only signal is allowed to interrupt the assistant.
 *
 * With a speech recognizer running the answer is always "no": the recognizer
 * decides, so noise can never cut the explanation. Without one, only a loud
 * signal sustained for a long time hands the turn over.
 *
 * @param {object} input
 * @param {number} input.level
 * @param {number} input.ambientLevel
 * @param {boolean} [input.hasRecognition]
 * @param {number} [input.loudMs] how long the signal has been loud
 * @returns {boolean}
 */
export function shouldInterruptFromLevel({
  level,
  ambientLevel = 0,
  hasRecognition = true,
  loudMs = 0
} = {}) {
  if (hasRecognition) return false
  if (!isNoiseLevel(level, ambientLevel)) return false
  return Number(level || 0) >= LEVEL_ONLY_INTERRUPT_LEVEL && Number(loudMs || 0) >= LEVEL_ONLY_INTERRUPT_MS
}

/**
 * Noise ducker: lowers the assistant's own volume while noise is around and
 * restores it once the room is quiet again. It never stops playback.
 *
 * @param {object} [options]
 * @param {number} [options.duckVolume]
 * @param {number} [options.restoreMs]
 * @param {() => number} [options.now]
 * @param {(volume: number) => void} [options.apply] called on every change.
 * @param {(fn: Function, ms: number) => any} [options.setTimer]
 * @param {(handle: any) => void} [options.clearTimer]
 * @returns {object}
 */
export function createNoiseDucker({
  duckVolume = DUCK_VOLUME,
  restoreMs = DUCK_RESTORE_MS,
  now = () => Date.now(),
  apply = () => {},
  setTimer = (fn, ms) => setTimeout(fn, ms),
  clearTimer = handle => clearTimeout(handle)
} = {}) {
  const normalVolume = 1
  const duckLevel = Math.min(1, Math.max(0.01, Number(duckVolume) || DUCK_VOLUME))
  let ducked = false
  // `null`, not 0: the injected clock may legitimately read 0.
  let noiseSince = null
  let lastNoiseAt = 0
  let timer = null

  function clearRestore() {
    if (timer) {
      clearTimer(timer)
      timer = null
    }
  }

  function emit(volume) {
    try { apply(volume) } catch (error) { /* a broken sink must not break the call */ }
  }

  function scheduleRestore() {
    clearRestore()
    timer = setTimer(() => {
      timer = null
      // More noise arrived in the meantime: keep ducking and wait again.
      if (now() - lastNoiseAt < restoreMs) {
        scheduleRestore()
        return
      }
      restore()
    }, restoreMs)
  }

  function restore() {
    clearRestore()
    noiseSince = null
    lastNoiseAt = 0
    if (!ducked) return normalVolume
    ducked = false
    emit(normalVolume)
    return normalVolume
  }

  return {
    /** Current volume multiplier. */
    volume() {
      return ducked ? duckLevel : normalVolume
    },
    isDucked() {
      return ducked
    },
    /**
     * Report a level sample. Returns `true` when the volume is ducked.
     * @param {number} level
     * @param {number} ambientLevel
     */
    noise(level, ambientLevel = 0) {
      if (!isNoiseLevel(level, ambientLevel)) return ducked
      const at = now()
      lastNoiseAt = at
      if (noiseSince === null) noiseSince = at
      if (!ducked && at - noiseSince >= DUCK_HOLD_MS) {
        ducked = true
        emit(duckLevel)
      }
      if (ducked) scheduleRestore()
      return ducked
    },
    /**
     * The user is really speaking: stop ducking, the caller takes over from
     * here (it will stop playback as a barge-in).
     */
    speech() {
      return restore()
    },
    restore,
    reset() {
      clearRestore()
      ducked = false
      noiseSince = null
      lastNoiseAt = 0
      emit(normalVolume)
    }
  }
}

export default {
  createNoiseDucker,
  isNoiseLevel,
  micMonitoringAllowed,
  noiseThreshold,
  shouldInterruptFromLevel
}
