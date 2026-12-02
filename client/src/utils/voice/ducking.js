/**
 * Noise handling rules for the voice call.
 *
 * Two different things happen while the assistant speaks, and they must never be
 * confused with each other:
 *
 * 1. **The output volume is constant.** It does not go down because the room is
 *    noisy: a call whose volume pumps up and down is harder to follow than one
 *    that is occasionally loud, and a half-volume answer sounds broken. The
 *    ducker is kept only as the single place every player gets its volume from,
 *    and it now always returns `1` (`DUCK_VOLUME`), pinned by
 *    `tests/voiceDucking.test.mjs`.
 * 2. **Noise is gated, not answered.** `createNoiseGate` closes the microphone
 *    path below the learned room floor, so a fan, an air conditioner or a
 *    keyboard never looks like a voice, while a real voice above the floor opens
 *    the gate in about 200 ms.
 *
 * Interruption rules:
 *
 * - **SpeechRecognition** understands words and hands over the seed of the
 *   user's sentence, but it cannot be the only way to interrupt: while TTS is
 *   playing it mostly transcribes the assistant itself (echo), so a user whose
 *   first words collide with the answer would never be heard.
 * - **Microphone level** (behind the gate) decides the *fact* that somebody is
 *   talking, and it is what actually stops the answer. It requires a signal
 *   clearly above the room floor, sustained for a fraction of a second — not the
 *   loudest possible shout.
 *
 * Pure module (clock and output injected) so the rules are unit tested.
 */

/** Volume the assistant always speaks at: constant, never ducked. */
export const DUCK_VOLUME = 1
/** Noise must last this long before it is reported (spike immunity). */
export const DUCK_HOLD_MS = 160
/** Quiet time before the noise episode is considered over. */
export const DUCK_RESTORE_MS = 900
/** Minimum level that counts as noise while the assistant speaks. */
export const MIN_NOISE_LEVEL = 16
/** Noise threshold above the learned ambient level. */
export const NOISE_MARGIN = 6

/** Gate opens this far above the learned room floor. */
export const GATE_MARGIN = 8
/** Signal must stay above the floor this long before the gate opens. */
export const GATE_HOLD_MS = 200
/** Quiet time before the gate closes again (hysteresis against pumping). */
export const GATE_RELEASE_MS = 450
/** Nothing below this level ever opens the gate, whatever the floor says. */
export const MIN_GATE_LEVEL = 12

/** Level loud enough to interrupt the assistant. */
export const LEVEL_INTERRUPT_LEVEL = 30
/** Margin above the room floor an interrupting voice must have. */
export const LEVEL_INTERRUPT_SNR = 10
/** Sustained time required before the level hands the turn over. */
export const LEVEL_INTERRUPT_MS = 500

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
 * Whether a level is allowed to interrupt the assistant.
 *
 * Called with the level **after** the noise gate, so room noise has already been
 * removed from the signal. A recognizer running in parallel no longer vetoes
 * this: `hasRecognition` is accepted for call-site compatibility and ignored,
 * because a recognizer that mostly transcribes the assistant must not make the
 * call uninterruptible.
 *
 * @param {object} input
 * @param {number} input.level gated level
 * @param {number} [input.ambientLevel] learned room floor
 * @param {number} [input.loudMs] how long the signal has been loud
 * @returns {boolean}
 */
export function shouldInterruptFromLevel({ level, ambientLevel = 0, loudMs = 0 } = {}) {
  const value = Number(level || 0)
  if (value < LEVEL_INTERRUPT_LEVEL) return false
  if (value - Number(ambientLevel || 0) < LEVEL_INTERRUPT_SNR) return false
  return Number(loudMs || 0) >= LEVEL_INTERRUPT_MS
}

/**
 * Noise gate for the microphone path.
 *
 * The gate is what keeps background noise out of the conversation: below the
 * learned floor (plus `openMargin`) every sample is reported as `0`, so a fan, a
 * street or a keyboard can neither open a turn nor interrupt the answer. It
 * opens only after the signal stays above the floor for `holdMs` (a door slam is
 * not a voice) and closes after `releaseMs` of quiet, which is what stops it
 * from flickering between syllables.
 *
 * @param {object} [options]
 * @param {number} [options.openMargin]
 * @param {number} [options.holdMs]
 * @param {number} [options.releaseMs]
 * @param {number} [options.minLevel]
 * @param {() => number} [options.now]
 * @returns {object}
 */
export function createNoiseGate({
  openMargin = GATE_MARGIN,
  holdMs = GATE_HOLD_MS,
  releaseMs = GATE_RELEASE_MS,
  minLevel = MIN_GATE_LEVEL,
  now = () => Date.now()
} = {}) {
  const margin = Number(openMargin) || GATE_MARGIN
  const hold = Math.max(0, Number(holdMs) || 0)
  const release = Math.max(0, Number(releaseMs) || 0)
  const floor = Number(minLevel) || 0
  let opened = false
  // `null`, not 0: an injected clock may legitimately read 0.
  let aboveSince = null
  let lastAboveAt = 0

  function threshold(ambientLevel) {
    return Math.max(floor, Number(ambientLevel || 0) + margin)
  }

  return {
    /** Current threshold for a room floor (useful for diagnostics and tests). */
    threshold,
    isOpen() {
      return opened
    },
    /**
     * Filter one level sample.
     * @param {number} level
     * @param {number} [ambientLevel] learned room floor
     * @returns {number} the level when the gate is open, otherwise 0.
     */
    filter(level, ambientLevel = 0) {
      const value = Number(level || 0)
      const at = now()
      if (value >= threshold(ambientLevel)) {
        if (aboveSince === null) aboveSince = at
        lastAboveAt = at
        if (!opened && at - aboveSince >= hold) opened = true
      } else if (opened && at - lastAboveAt >= release) {
        opened = false
        aboveSince = null
      }
      return opened ? value : 0
    },
    reset() {
      opened = false
      aboveSince = null
      lastAboveAt = 0
    }
  }
}

/**
 * Volume holder for the assistant's own output. It tracks whether the room is
 * noisy but **never attenuates**: `volume()` always returns `1`, so a call is
 * heard at a constant level from the first sentence to the last.
 *
 * @param {object} [options]
 * @param {number} [options.duckVolume] accepted for compatibility, clamped to 1.
 * @param {number} [options.restoreMs]
 * @param {() => number} [options.now]
 * @param {(volume: number) => void} [options.apply] called when the state changes.
 * @param {(fn: Function, ms: number) => any} [options.setTimer]
 * @param {(handle: any) => void} [options.clearTimer]
 * @returns {object}
 */
export function createNoiseDucker({
  restoreMs = DUCK_RESTORE_MS,
  now = () => Date.now(),
  apply = () => {},
  setTimer = (fn, ms) => setTimeout(fn, ms),
  clearTimer = handle => clearTimeout(handle)
} = {}) {
  const normalVolume = DUCK_VOLUME
  let noisy = false
  let noiseSince = null
  let lastNoiseAt = 0
  let timer = null

  function clearRestore() {
    if (timer) {
      clearTimer(timer)
      timer = null
    }
  }

  function emit() {
    try { apply(normalVolume) } catch (error) { /* a broken sink must not break the call */ }
  }

  function scheduleRestore() {
    clearRestore()
    timer = setTimer(() => {
      timer = null
      if (now() - lastNoiseAt < restoreMs) {
        scheduleRestore()
        return
      }
      restore()
    }, restoreMs)
  }

  function restore() {
    clearRestore()
    noisy = false
    noiseSince = null
    lastNoiseAt = 0
    return normalVolume
  }

  return {
    /** Current volume multiplier: always 1 (the volume never goes down). */
    volume() {
      return normalVolume
    },
    isDucked() {
      return noisy
    },
    /**
     * Report a level sample. Only the noise state is tracked; the volume stays
     * at 1. Returns `true` while the room is considered noisy.
     * @param {number} level
     * @param {number} ambientLevel
     */
    noise(level, ambientLevel = 0) {
      if (!isNoiseLevel(level, ambientLevel)) return noisy
      const at = now()
      lastNoiseAt = at
      if (noiseSince === null) noiseSince = at
      if (!noisy && at - noiseSince >= DUCK_HOLD_MS) {
        noisy = true
        // Re-assert the constant volume: a player created in the meantime must
        // still be at 1.
        emit()
      }
      if (noisy) scheduleRestore()
      return noisy
    },
    /** The user is really speaking: end the noise episode. */
    speech() {
      return restore()
    },
    restore,
    reset() {
      clearRestore()
      noisy = false
      noiseSince = null
      lastNoiseAt = 0
      emit()
    }
  }
}

export default {
  createNoiseDucker,
  createNoiseGate,
  isNoiseLevel,
  micMonitoringAllowed,
  noiseThreshold,
  shouldInterruptFromLevel
}
