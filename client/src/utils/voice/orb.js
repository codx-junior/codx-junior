/**
 * Motion rules of the assistant orb.
 *
 * The orb pulses at the two moments where the assistant is really handling
 * sound: while it **hears** the user (interim words or a microphone level above
 * the quiet room) and while it **speaks**. Every other state only breathes
 * calmly, so a pulse always means "something is coming in or going out".
 *
 * A muted microphone removes the "hearing" half only: the orb still shows the
 * assistant thinking and speaking, because the assistant keeps working.
 *
 * Pure module: unit tested in `tests/voiceMute.test.mjs`.
 */

/** Microphone level that counts as voice (the quiet room stays below it). */
export const HEARING_LEVEL = 12

/**
 * Is sound from the user being detected right now?
 * @param {object} [input]
 * @param {string} [input.interim] partial transcript
 * @param {number} [input.level] normalized microphone level (0-100)
 * @returns {boolean}
 */
export function isHearing({ interim = '', level = 0 } = {}) {
  if (String(interim || '').trim()) return true
  return Number(level || 0) >= HEARING_LEVEL
}

/**
 * Visual mood of the orb.
 *
 * `speaking` and `working` are the assistant's own work and never depend on the
 * microphone: muting the mic must not hide them.
 *
 * @param {object} [input]
 * @returns {'speaking'|'working'|'error'|'muted'|'hearing'|'listening'|'ready'}
 */
export function orbMood({
  status = 'idle',
  responding = false,
  muted = false,
  interim = '',
  level = 0
} = {}) {
  if (status === 'speaking') return 'speaking'
  if (status === 'thinking' || status === 'transcribing' || responding) return 'working'
  if (status === 'error') return 'error'
  if (muted) return 'muted'
  if (isHearing({ interim, level })) return 'hearing'
  if (status === 'listening') return 'listening'
  return 'ready'
}

/**
 * Does this mood pulse? Pulse = the assistant hears the user or speaks.
 * @param {string} mood
 * @returns {boolean}
 */
export function orbPulses(mood) {
  return mood === 'speaking' || mood === 'hearing'
}

/**
 * Should the level bars keep moving? They follow the microphone when the user
 * talks and the assistant's own voice when it answers.
 * @param {string} mood
 * @returns {boolean}
 */
export function orbBarsActive(mood) {
  return ['speaking', 'working', 'hearing'].includes(mood)
}

export default { HEARING_LEVEL, isHearing, orbBarsActive, orbMood, orbPulses }
