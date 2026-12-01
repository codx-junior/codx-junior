/**
 * `components/boot/BootScreen.vue` contract (no DOM).
 *
 * The boot screen is what a user sees before the store is ready, so it must be
 * self-contained (pure CSS, no API/JS timers), on-brand in both themes, and
 * accessible. These checks read the source because the suite runs without a
 * browser; they pin the parts that silently break: the ASCII mark being
 * reflowed by a formatter, a hard-coded logo hex creeping back in, and the
 * reduced-motion fallback disappearing.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')

const boot = read('src/components/boot/BootScreen.vue')
const app = read('src/App.vue')

/** The mark as authored: a terminal literal from `const ART` to the backtick. */
function artLines() {
  const match = boot.match(/const ART = `([\s\S]*?)`/)
  assert.ok(match, 'BootScreen must declare the mark as const ART = `...`')
  return match[1].split('\n')
}

test('App renders BootScreen while the store is not ready', () => {
  assert.match(app, /import BootScreen from '\.\/components\/boot\/BootScreen\.vue'/)
  assert.match(app, /<BootScreen v-else \/>/)
  // The old placeholder (pulsing green monospace text) is gone.
  assert.doesNotMatch(app, /animate-pulse/)
  assert.doesNotMatch(app, /text-green-600/)
  assert.doesNotMatch(app, /Wake up, codx-junior/)
})

test('the ASCII mark is the logo, not a reflowed string', () => {
  const lines = artLines()

  assert.equal(lines.length, 22, 'the mark is 22 terminal rows tall')
  for (const [index, line] of lines.entries()) {
    assert.ok(line.length <= 36, `row ${index + 1} is wider than 36 cells: ${line.length}`)
    assert.match(
      line,
      /^[ █▀▄]*$/,
      `row ${index + 1} uses a character outside the block set: ${JSON.stringify(line)}`
    )
  }

  // Silhouette anchors: the ribbon starts inset (top-left seam), the left band
  // begins five rows down, and the bottom-left 45° cut survives.
  assert.match(lines[0], /^ {8}█{20}▄$/)
  assert.match(lines[5], /^█{8} {20}█{8}$/)
  assert.match(lines[17], /^▀█+▄ {7}█+▀$/)
  assert.ok(lines.join('').includes('▀'), 'the mark keeps its half-block edges')
  assert.ok(lines.join('').includes('▄'), 'the mark keeps its half-block edges')
})

test('the mark is painted with live brand tokens, not hard-coded logo hexes', () => {
  assert.match(boot, /var\(--color-primary\)/)
  assert.match(boot, /var\(--color-secondary\)/)
  assert.match(boot, /color-mix\(in oklab/)
  // 135° is the brand gradient direction (logo-system.md).
  assert.match(boot, /linear-gradient\(\s*135deg/)
  assert.match(boot, /background-clip: text/)
  // The v0.1 logo pair must keep coming from the theme so light/dark and
  // third-party themes stay brand-locked.
  assert.doesNotMatch(boot, /#(?:cd0099|cc0099|8f008e|8f008f)/i)
})

test('the screen is announced and the decoration is hidden', () => {
  assert.match(boot, /role="status"/)
  assert.match(boot, /aria-live="polite"/)
  assert.match(boot, /class="boot-stage" aria-hidden="true"/)
  assert.match(boot, /<p class="sr-only">Starting codx-junior\.<\/p>/)
  assert.match(boot, /Wake up, codx-junior/)
})

test('the splash keeps only the mark and the title', () => {
  // The `$` shell prompt is no longer part of the loading logo.
  assert.doesNotMatch(boot, /class="boot-prompt"/)
  assert.doesNotMatch(boot, />\s*\$\s*</)
  // No subtext under "Wake up, codx-junior".
  assert.doesNotMatch(boot, /class="boot-hint"/)
  assert.doesNotMatch(boot, /starting the workspace/i)
  // Only the accessibility line stays outside the decoration.
  const stage = boot.slice(boot.indexOf('class="boot-stage"'), boot.indexOf('<p class="sr-only"'))
  assert.equal((stage.match(/<p /g) || []).length, 1, 'boot-stage holds a single visible line')
})

test('motion is decorative and fully disabled for reduced motion', () => {
  assert.match(boot, /@media \(prefers-reduced-motion: reduce\)/)
  const reduced = boot.slice(boot.indexOf('@media (prefers-reduced-motion: reduce)'))
  assert.match(reduced, /animation: none/)
  assert.match(reduced, /clip-path: none/)
  // The art still needs a viewport-aware size for phones and desktop.
  assert.match(boot, /font-size: clamp\(/)
})
