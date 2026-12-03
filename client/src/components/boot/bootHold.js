/**
 * How long the boot screen stays on screen.
 *
 * The scene is the app's opening moment, not a progress bar with a race. On a
 * warm start the store can be ready in 40 ms, and dropping a full-frame scene
 * that fast reads as a flicker instead of an arrival, so the shell waits for the
 * later of two things: the store being ready (`uiReady`) and a floor measured
 * from page load (`BOOT_MIN_MS`).
 *
 * The floor lives here instead of inside `App.vue` so it is a named constant a
 * test can pin, not a magic number in a template (`tests/bootHold.test.mjs`).
 */

/** Minimum time the boot screen is on screen, in milliseconds. */
export const BOOT_MIN_MS = 2000

/**
 * How much longer the boot screen must stay.
 *
 * @param {number} startedAt Page-load timestamp in ms (captured once in setup).
 * @param {number} [now] Current timestamp in ms, defaults to `Date.now()`.
 * @param {number} [minMs] Floor to enforce, defaults to {@link BOOT_MIN_MS}.
 * @returns {number} Milliseconds still to wait: `0` once the floor has passed.
 */
export function bootHoldDelay(startedAt, now = Date.now(), minMs = BOOT_MIN_MS) {
  const floor = Number.isFinite(minMs) ? minMs : BOOT_MIN_MS
  const elapsed = now - startedAt
  // A clock that is missing, non-numeric or skewed backwards cannot be trusted
  // to *shorten* the floor: wait the whole time instead of painting nothing.
  if (!Number.isFinite(elapsed)) return Math.max(0, floor)
  return Math.max(0, floor - Math.max(0, elapsed))
}
