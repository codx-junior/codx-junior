/**
 * Geometry of the boot scene (`DeepSpaceSplash.vue`).
 *
 * The splash is not an image at all: it is a sky, generated once from a seed, so
 * a 4K window and a phone both get a sharp sky for ~9 KB of markup instead of a
 * poster that has to be downloaded, cropped and kept in sync.
 *
 * Rules this module owns, all pinned by `tests/deepSpace.test.mjs`:
 * - **Deterministic.** The same seed paints the same sky on every boot: the
 *   splash is the app's identity, not a slot machine, and a stable sky is what
 *   makes the output testable.
 * - **Bounded.** Every star stays inside the `viewBox`; nothing is drawn at a
 *   NaN or fractional-out-of-range coordinate (a thrown SVG coordinate fails
 *   silently in the browser and leaves a hole in the sky).
 * - **The stage stays clear.** No star lands inside `STAGE_CLEAR`, the rectangle
 *   the mark, the wordmark and the caption occupy: a bright point behind the
 *   wordmark reads as a rendering bug, not as a star.
 * - **Self-contained.** No external reference, no font, no filter: the markup is
 *   static, so it is safe to inject with `v-html` and it cannot 404.
 */

/** Sky grid. 16:9, the aspect the scene is composed for. */
export const SKY = { width: 1600, height: 900 }

/**
 * Rectangle the typographic stage occupies, in sky coordinates.
 *
 * `DeepSpaceSplash.vue` centres its stage, so this is the middle band of the
 * canvas — and the sky is drawn `xMidYMid slice`, so the middle band stays the
 * middle band on a portrait phone too. Stars are excluded here; the vignette
 * and the nebula still pass through it, because they are soft and carry no high
 * contrast.
 */
export const STAGE_CLEAR = { x: 570, y: 290, width: 460, height: 320 }

/** Mix of the sky: 150 dust points, 14 warm points, 7 flaring stars. */
export const STARFIELD = {
  seed: 0x5eed1e,
  dust: 150,
  warm: 14,
  bright: 7,
}

/**
 * mulberry32 — a 32-bit PRNG in nine lines.
 *
 * `Math.random()` cannot be used here: the sky has to be identical on every
 * boot and in every test run, and it has to be reproducible from the seed
 * published above.
 *
 * @param {number} seed Any 32-bit integer.
 * @returns {() => number} Generator returning values in [0, 1).
 */
export function mulberry32(seed = STARFIELD.seed) {
  let state = seed >>> 0
  return function next() {
    state = (state + 0x6d2b79f5) >>> 0
    let value = state
    value = Math.imul(value ^ (value >>> 15), value | 1)
    value ^= value + Math.imul(value ^ (value >>> 7), value | 61)
    return ((value ^ (value >>> 14)) >>> 0) / 4294967296
  }
}

/** True when the point falls inside the keep-clear stage rectangle. */
function inStage(x, y, clear) {
  return (
    x >= clear.x && x <= clear.x + clear.width && y >= clear.y && y <= clear.y + clear.height
  )
}

/**
 * One point of the sky, never inside `STAGE_CLEAR`.
 *
 * A rejected point is redrawn a few times (the stage is a small part of the
 * canvas, so the loop is short); after `attempts` the point is pushed outside
 * the stage vertically instead of being dropped, so the star counts — and the
 * appearance of the sky — stay stable.
 */
function starPoint(random, clear, width, height, attempts = 8) {
  let x = Math.round(random() * width)
  let y = Math.round(random() * height)
  for (let tryIndex = 0; tryIndex < attempts && inStage(x, y, clear); tryIndex += 1) {
    x = Math.round(random() * width)
    y = Math.round(random() * height)
  }
  if (inStage(x, y, clear)) y = Math.round(clear.y - 8 - random() * 24)
  return { x, y }
}

/**
 * The starfield as one standalone `<svg>` string.
 *
 * Four groups, painted back to front: cold dust, a few warm stars (a sky that is
 * only blue-white reads as a texture, not as depth), the diffraction flares of
 * the bright stars, then the bright cores on top.
 *
 * @param {object} [options] Override any field of {@link STARFIELD}.
 * @returns {string} `<svg>` markup, ready for `v-html`.
 */
export function starfieldSvg(options = {}) {
  const { width, height } = { ...SKY, ...options }
  const { seed, dust, warm, bright } = { ...STARFIELD, ...options }
  const clear = options.clear || STAGE_CLEAR
  const random = mulberry32(seed)

  const dustStars = []
  for (let index = 0; index < dust; index += 1) {
    const { x, y } = starPoint(random, clear, width, height)
    const radius = (0.4 + random() * 1.1).toFixed(1)
    const opacity = (0.18 + random() * 0.6).toFixed(2)
    dustStars.push(`<circle cx="${x}" cy="${y}" r="${radius}" opacity="${opacity}"/>`)
  }

  const warmStars = []
  for (let index = 0; index < warm; index += 1) {
    const { x, y } = starPoint(random, clear, width, height)
    const radius = (0.6 + random() * 0.8).toFixed(1)
    const opacity = (0.22 + random() * 0.45).toFixed(2)
    warmStars.push(`<circle cx="${x}" cy="${y}" r="${radius}" opacity="${opacity}"/>`)
  }

  const flares = []
  const cores = []
  for (let index = 0; index < bright; index += 1) {
    const { x, y } = starPoint(random, clear, width, height)
    const reach = Math.round(5 + random() * 8)
    const opacity = (0.28 + random() * 0.35).toFixed(2)
    flares.push(`<path d="M${x - reach} ${y}h${reach * 2}M${x} ${y - reach}v${reach * 2}" opacity="${opacity}"/>`)
    cores.push(`<circle cx="${x}" cy="${y}" r="${(1.1 + random()).toFixed(1)}"/>`)
  }

  return (
    `<svg viewBox="0 0 ${width} ${height}" preserveAspectRatio="xMidYMid slice" ` +
    'aria-hidden="true" focusable="false">' +
    `<g fill="#dfe6ff">${dustStars.join('')}</g>` +
    `<g fill="#ffe6c7">${warmStars.join('')}</g>` +
    '<g fill="none" stroke="#eef2ff" stroke-width="0.8" stroke-linecap="round">' +
    `${flares.join('')}</g>` +
    `<g fill="#ffffff">${cores.join('')}</g>` +
    '</svg>'
  )
}
