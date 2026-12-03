/**
 * The boot scene: `components/boot/deepSpace.js` (the data) and
 * `components/boot/DeepSpaceSplash.vue` (what paints it). No DOM.
 *
 * The splash replaced a letterboxed portrait poster, so the failures worth
 * pinning are the silent ones: a sky that changes on every boot (it is the
 * app's identity, not a slot machine), a star landing behind the wordmark or
 * outside the canvas (a browser drops a bad SVG coordinate and leaves a hole
 * you only notice on a big screen), the scene turning back into a downloaded
 * image, the mark being re-drawn as a second logo, and the reduced-motion
 * fallback going away.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

import {
  SKY,
  STAGE_CLEAR,
  STARFIELD,
  mulberry32,
  starfieldSvg,
} from '../src/components/boot/deepSpace.js'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')

const splash = read('src/components/boot/DeepSpaceSplash.vue')
const boot = read('src/components/boot/BootScreen.vue')

/** Every circle of a group, as numbers. */
function circles(svg, fill) {
  const group = svg.match(new RegExp(`<g fill="${fill}">([\\s\\S]*?)</g>`))
  assert.ok(group, `the sky has a ${fill} group`)
  return [...group[1].matchAll(/<circle cx="(-?[\d.]+)" cy="(-?[\d.]+)" r="(-?[\d.]+)"/g)].map(
    (match) => ({ x: Number(match[1]), y: Number(match[2]), r: Number(match[3]) }),
  )
}

test('the sky is deterministic: the same seed paints the same boot screen', () => {
  assert.equal(starfieldSvg(), starfieldSvg())
  assert.equal(starfieldSvg({ seed: 1 }), starfieldSvg({ seed: 1 }))
  assert.notEqual(starfieldSvg({ seed: 1 }), starfieldSvg({ seed: 2 }))
})

test('the generator stays inside [0, 1) and is reproducible from its seed', () => {
  for (const seed of [0, 7, STARFIELD.seed, 0xffffffff]) {
    const first = mulberry32(seed)
    const second = mulberry32(seed)
    for (let draw = 0; draw < 50; draw += 1) {
      const value = first()
      assert.ok(value >= 0 && value < 1, `mulberry32(${seed}) returned ${value}`)
      assert.equal(value, second())
    }
  }
})

test('the sky is the mix the scene declares', () => {
  const svg = starfieldSvg()
  assert.equal(circles(svg, '#dfe6ff').length, STARFIELD.dust, 'cold dust')
  assert.equal(circles(svg, '#ffe6c7').length, STARFIELD.warm, 'warm stars')
  assert.equal(circles(svg, '#ffffff').length, STARFIELD.bright, 'bright cores')
  assert.equal((svg.match(/<path d="/g) || []).length, STARFIELD.bright, 'one flare per bright star')
})

test('no star is drawn outside the canvas or through a bad coordinate', () => {
  const svg = starfieldSvg()
  for (const fill of ['#dfe6ff', '#ffe6c7', '#ffffff']) {
    for (const star of circles(svg, fill)) {
      assert.ok(Number.isFinite(star.x) && Number.isFinite(star.y), 'a star has a real position')
      assert.ok(star.x >= 0 && star.x <= SKY.width, `cx ${star.x} is inside the viewBox`)
      assert.ok(star.y >= 0 && star.y <= SKY.height, `cy ${star.y} is inside the viewBox`)
      assert.ok(star.r > 0 && star.r < 3, `r ${star.r} is a star, not a blob`)
    }
  }
  assert.doesNotMatch(svg, /NaN|undefined|Infinity/)
})

test('the stage stays clear so no star shows through the wordmark', () => {
  const svg = starfieldSvg()
  const clear = STAGE_CLEAR
  assert.ok(clear.width > 300 && clear.height > 200, 'the keep-clear box covers the type')
  for (const fill of ['#dfe6ff', '#ffe6c7', '#ffffff']) {
    for (const star of circles(svg, fill)) {
      const inside =
        star.x >= clear.x &&
        star.x <= clear.x + clear.width &&
        star.y >= clear.y &&
        star.y <= clear.y + clear.height
      assert.equal(inside, false, `star at ${star.x},${star.y} sits behind the stage`)
    }
  }
})

test('the sky is a small, self-contained payload with no external reference', () => {
  const svg = starfieldSvg()
  // Generated markup rides in the bundle: it has to stay cheaper than the
  // poster it replaces (a landscape poster would be 60 KB+ over the wire).
  assert.ok(svg.length < 20_000, `the sky is ${svg.length} bytes of markup`)
  assert.doesNotMatch(svg, /https?:\/\//)
  assert.doesNotMatch(svg, /<image|<script|xlink:href/)
  assert.match(svg, /viewBox="0 0 1600 900"/)
  assert.match(svg, /aria-hidden="true"/)
})

test('a smaller sky still clamps its stars inside the new viewBox', () => {
  const svg = starfieldSvg({ width: 200, height: 100, dust: 40, warm: 4, bright: 2 })
  assert.match(svg, /viewBox="0 0 200 100"/)
  for (const fill of ['#dfe6ff', '#ffe6c7', '#ffffff']) {
    for (const star of circles(svg, fill)) {
      assert.ok(star.x >= 0 && star.x <= 200, `cx ${star.x}`)
      assert.ok(star.y >= -40 && star.y <= 100, `cy ${star.y}`)
    }
  }
})

test('BootScreen paints the scene on every viewport, not a poster', () => {
  assert.match(boot, /import DeepSpaceSplash from '\.\/DeepSpaceSplash\.vue'/)
  assert.match(boot, /<DeepSpaceSplash \/>/)
  // No alternative branch left: not a poster, not a breakpoint, not a second
  // art set to keep in sync with this one.
  assert.doesNotMatch(boot, /<template v-else>/)
  assert.doesNotMatch(boot, /matchMedia|DEEP_SPACE|splashArt/)
})

test('the composition is re-framed for a portrait phone, not squeezed into it', () => {
  // The sky is drawn `slice`, so a tall canvas crops the sides hard: the planet
  // limb and the band move in the portrait rule instead of leaving a bare strip.
  assert.match(splash, /preserveAspectRatio|deep-stars/)
  assert.match(splash, /@media \(max-aspect-ratio: 3\/4\)/)
  const portrait = splash.slice(splash.indexOf('@media (max-aspect-ratio: 3/4)'))
  assert.match(portrait, /\.deep-planet \{[^}]*right: -46vw/)
  assert.match(portrait, /\.deep-planet \{[^}]*bottom: -26vh/)
  assert.match(portrait, /\.deep-galaxy \{[^}]*rotate\(-24deg\)/)
  // The stage stays centred and legible at phone width.
  assert.match(splash, /font-size: clamp\(30px, 2\.9vw, 46px\)/)
  assert.match(splash, /width: clamp\(58px, 5vw, 84px\)/)
})

test('the scene is generated markup, not another downloaded poster', () => {
  assert.match(splash, /import \{ starfieldSvg \} from '\.\/deepSpace\.js'/)
  assert.match(splash, /const STARS = starfieldSvg\(\)/)
  assert.match(splash, /v-html="STARS"/)
  // No image of the sky: the old boot art is portrait (and letterboxed here).
  assert.doesNotMatch(splash, /boot-splash/)
  assert.doesNotMatch(splash, /<img[^>]+\.webp/)
})

test('the mark is the authoritative raster, not a re-drawn logo', () => {
  const mark = splash.match(/<img[\s\S]*?\/>/g) || []
  assert.equal(mark.length, 1, 'the scene draws the mark once')
  assert.match(mark[0], /src="\/only_icon\.png"/)
  assert.match(mark[0], /alt=""/)
  assert.match(mark[0], /aria-hidden="true"/)
  // The brand has no SVG master yet (`design/01-brand/logo-system.md`): a vector
  // guess here would become a second logo the moment the real one is vectorised.
  assert.doesNotMatch(splash, /MARK_RECTS|<svg[\s>]/)
})

test('the wordmark is type with the brand hyphen, and the caption names the state', () => {
  assert.match(splash, /<span>codx<\/span><span class="deep-hyphen">-<\/span><span>junior<\/span>/)
  assert.match(splash, /\.deep-hyphen \{\s*\n\s*color: var\(--color-brand\);/)
  assert.match(splash, /<p class="deep-caption">initializing modules<\/p>/)
  assert.match(splash, /letter-spacing: 0\.34em/)
  assert.match(splash, /text-transform: uppercase/)
})

test('the scene is full-bleed and theme-independent', () => {
  const deep = splash.slice(splash.indexOf('.deep {'))
  assert.match(deep.slice(0, deep.indexOf('}')), /position: absolute/)
  assert.match(deep.slice(0, deep.indexOf('}')), /inset: 0/)
  assert.match(deep, /color-scheme: dark/)
  // Brand colour arrives as a token, never as the raw palette hex: the light
  // and dark themes both have to reach it.
  assert.match(splash, /var\(--color-brand\)/)
  assert.doesNotMatch(splash, /#(?:cd0099|cc0099|8f008e|8f008f)/i)
})

test('the progress line is indeterminate and motion is dropped on request', () => {
  assert.match(splash, /animation: deep-sweep 2\.6s cubic-bezier\(0\.5, 0, 0\.5, 1\) infinite/)
  assert.match(splash, /@keyframes deep-sweep/)
  assert.match(splash, /translateX\(-110%\)/)
  assert.match(splash, /translateX\(250%\)/)

  assert.match(splash, /@media \(prefers-reduced-motion: reduce\)/)
  const reduced = splash.slice(splash.indexOf('@media (prefers-reduced-motion: reduce)'))
  assert.match(reduced, /animation: none/)
  assert.match(reduced, /transform: translateX\(0\)/)
})
