/**
 * `components/boot/BootScreen.vue` and the HTML shell it paints into (no DOM).
 *
 * The boot screen is now ONE scene on every device (`DeepSpaceSplash.vue`): the
 * poster set and its `<1024px` branch are gone, so the failures worth pinning
 * are the silent ones — a second art system creeping back in, a viewport branch
 * splitting the splash in two again, the screen losing its announcement, a light
 * theme flashing a white page under it before the bundle arrives, or the shell
 * preloading an image the screen no longer shows.
 *
 * How long the screen stays is pinned in `tests/bootHold.test.mjs`; the scene
 * itself (sky, mark, motion) in `tests/deepSpace.test.mjs`.
 */
import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')

const app = read('src/App.vue')
const boot = read('src/components/boot/BootScreen.vue')
const splash = read('src/components/boot/DeepSpaceSplash.vue')
const indexHtml = read('index.html')

/** One CSS rule block from a stylesheet or an inline `<style>`, by selector. */
function rule(source, selector) {
  const start = source.indexOf(`${selector} {`)
  assert.ok(start > -1, `expected a \`${selector}\` rule`)
  return source.slice(start, source.indexOf('}', start))
}

test('App renders BootScreen until the shell may paint', () => {
  assert.match(app, /import BootScreen from '\.\/components\/boot\/BootScreen\.vue'/)
  assert.match(app, /<BootScreen v-else \/>/)
  // The old placeholders (pulsing green monospace text, "Wake up" copy) are gone.
  assert.doesNotMatch(app, /animate-pulse/)
  assert.doesNotMatch(app, /text-green-600/)
  assert.doesNotMatch(app, /Wake up, codx-junior/)
})

test('one boot screen on every device: no poster set, no viewport branch', () => {
  // The 18 portrait posters and the module that picked them are gone: a phone
  // and a desk now paint the same generated scene.
  assert.equal(existsSync(join(ROOT, 'src/components/boot/splashArt.js')), false)
  assert.equal(existsSync(join(ROOT, 'public/boot-splash.webp')), false)

  assert.match(boot, /import DeepSpaceSplash from '\.\/DeepSpaceSplash\.vue'/)
  assert.match(boot, /<DeepSpaceSplash \/>/)
  assert.doesNotMatch(boot, /<template v-else>/)
  assert.doesNotMatch(boot, /matchMedia|DEEP_SPACE|pickSplashArt|splashArt/)
  assert.doesNotMatch(boot, /boot-splash|<img/)
  assert.doesNotMatch(indexHtml, /boot-splash/)
})

test('nothing is preloaded because the splash breaks no image', () => {
  // The scene is generated markup plus the favicon raster that is already in
  // cache; the poster preload script would now download a picture never shown.
  assert.doesNotMatch(indexHtml, /rel="preload"/)
  assert.doesNotMatch(indexHtml, /__CODEX_BOOT_SPLASH__/)
  assert.doesNotMatch(indexHtml, /<script>/)
  assert.match(splash, /src="\/only_icon\.png"/)
})

test('the shell paints the void before any bundle, so nothing flashes white', () => {
  // One declared colour, three consumers: the document (before CSS and JS), the
  // boot wrapper and the scene itself.
  const declared = indexHtml.match(/--deep-void:\s*(#[0-9a-fA-F]{3,8})/)
  assert.ok(declared, 'index.html declares --deep-void')
  const voidHex = declared[1]

  const shell = rule(indexHtml, 'html, body')
  assert.match(shell, /width: 100%/)
  assert.match(shell, /height: 100%/)
  assert.match(shell, /background-color: var\(--deep-void\)/)
  assert.match(shell, /color-scheme: dark/)

  // Both layers fall back to the SAME hex when the shell style is absent (a
  // test, an embed, the preview page): a light daisyUI theme must not flash a
  // white page between the document and the first Vue frame.
  assert.match(boot, new RegExp(`var\\(--deep-void,\\s*${voidHex}\\)`, 'i'))
  assert.match(splash, new RegExp(`var\\(--deep-void,\\s*${voidHex}\\)`, 'i'))

  // The body must not repaint a themed surface over the void before the app
  // mounts — that is exactly the flash this rule exists to stop.
  assert.doesNotMatch(indexHtml, /<body[^>]*\bbg-base-/)

  // Browser chrome matches the splash on a phone instead of the old grey-blue.
  assert.match(indexHtml, new RegExp(`name="theme-color" content="${voidHex}"`, 'i'))
})

test('the boot wrapper is full-height and holds the scene', () => {
  const wrapper = rule(boot, '.boot')
  assert.match(wrapper, /position: relative/)
  assert.match(wrapper, /min-height: 100dvh/)
  assert.match(wrapper, /overflow: hidden/)
  assert.match(wrapper, /color-scheme: dark/)
  // Theme-independent: deep space is not a themed surface.
  assert.doesNotMatch(wrapper, /--color-base-100/)
  // Scoped rule, so the poster-era layout rules are gone with the posters.
  assert.doesNotMatch(boot, /boot-art|boot-backdrop|object-fit|mask-image/)
})

test('the screen is announced once and the decoration stays out of the tree', () => {
  assert.match(boot, /role="status"/)
  assert.match(boot, /aria-live="polite"/)
  assert.match(boot, /<p class="sr-only">Starting codx-junior\.<\/p>/)
  // The scene's own images are decoration; the announcement carries the meaning.
  for (const image of splash.match(/<img[\s\S]*?\/>/g) || []) {
    assert.match(image, /alt=""/)
    assert.match(image, /aria-hidden="true"/)
  }
  assert.doesNotMatch(boot, /Wake up, codx-junior/)
})

test('motion is decorative and fully disabled for reduced motion', () => {
  assert.match(splash, /@media \(prefers-reduced-motion: reduce\)/)
  const reduced = splash.slice(splash.indexOf('@media (prefers-reduced-motion: reduce)'))
  assert.match(reduced, /animation: none/)
})
