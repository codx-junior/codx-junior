/**
 * `components/boot/BootScreen.vue` contract (no DOM).
 *
 * The boot screen is what a user sees before the store is ready, so it must be
 * self-contained (no API/JS timers), on-brand in both themes, readable on a
 * portrait phone, and accessible. These checks read the source because the
 * suite runs without a browser; they pin the parts that silently break: the
 * ASCII mark being reflowed by a formatter, a hard-coded logo hex creeping
 * back in, the mark going back to font-painted glyphs (it renders as a dithered
 * grid on mobile), and the reduced-motion fallback disappearing.
 *
 * The script block of the component is plain, dependency-free JS on purpose:
 * the geometry tests import it from a temporary module to prove the vector
 * cells reproduce the art exactly, instead of trusting the template.
 */
import assert from 'node:assert/strict'
import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { fileURLToPath, pathToFileURL } from 'node:url'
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

const EXPORTS = [
  'ART',
  'ART_LINES',
  'CELL_COLS',
  'CELL_ROWS',
  'MARK_VIEWBOX',
  'MARK_ASPECT',
  'MARK_CELLS',
  'MARK_RECTS',
]

let scriptModule
/**
 * The `<script setup>` body as a real module, so the geometry is asserted on
 * the values the component actually computes. The block must stay plain,
 * dependency-free JS for this to work.
 */
async function bootScript() {
  if (scriptModule) return scriptModule
  const match = boot.match(/<script setup>([\s\S]*?)<\/script>/)
  assert.ok(match, 'BootScreen must keep a single <script setup> block')
  const file = join(mkdtempSync(join(tmpdir(), 'boot-screen-')), 'script.mjs')
  writeFileSync(file, `${match[1]}\nexport { ${EXPORTS.join(', ')} }\n`, 'utf8')
  scriptModule = await import(pathToFileURL(file).href)
  return scriptModule
}

/** The pixel grid the ART string describes, computed independently of the component. */
function expectedGrid(lines) {
  const cols = Math.max(...lines.map((line) => line.length))
  const cells = new Set()
  lines.forEach((line, index) => {
    for (let col = 0; col < line.length; col++) {
      const top = index * 2
      if (line[col] === '█') cells.add(`${col},${top}`).add(`${col},${top + 1}`)
      else if (line[col] === '▀') cells.add(`${col},${top}`)
      else if (line[col] === '▄') cells.add(`${col},${top + 1}`)
    }
  })
  return { cols, cells }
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

test('the mark is painted as vector cells, never as font glyphs', () => {
  assert.match(boot, /<svg\s+class="boot-mark"/)
  assert.match(boot, /shape-rendering="crispEdges"/)
  assert.match(boot, /<rect\s+v-for="rect in MARK_RECTS"/)
  // The art must not reach the DOM as text: that is the mobile regression
  // (glyph ink is narrower than the monospace advance, so the cells separate
  // into a visible grid at an 8px phone clamp).
  assert.doesNotMatch(boot, /\{\{\s*ART\s*\}\}/)
  assert.doesNotMatch(boot, /<pre/)
  assert.doesNotMatch(boot, /-webkit-text-fill-color/)
  assert.doesNotMatch(boot, /background-clip: text/)
})

test('the vector cells reproduce the art exactly, with square pixels', async () => {
  const lines = artLines()
  const { cols, cells: expected } = expectedGrid(lines)
  const script = await bootScript()

  assert.equal(script.CELL_COLS, cols, 'the viewBox width is the widest art row')
  assert.equal(script.CELL_ROWS, lines.length * 2, 'one art row is two pixel rows')
  assert.equal(script.MARK_VIEWBOX, `0 0 ${cols} ${lines.length * 2}`)
  // Square pixels: the viewBox keeps the art's own 1:1 cell grid, which a font
  // cell (1.2x taller than wide) cannot do.
  assert.equal(script.MARK_ASPECT, `${cols} / ${lines.length * 2}`)

  const painted = new Set()
  for (const rect of script.MARK_RECTS) {
    assert.ok(Number.isInteger(rect.x) && Number.isInteger(rect.y), 'rect origin is on the grid')
    assert.ok(rect.width >= 1 && rect.height >= 1, 'a rect is at least one cell')
    assert.ok(rect.x >= 0 && rect.y >= 0, 'a rect starts inside the viewBox')
    assert.ok(rect.x + rect.width <= cols, 'a rect stays inside the viewBox width')
    assert.ok(rect.y + rect.height <= lines.length * 2, 'a rect stays inside the viewBox height')
    for (let y = rect.y; y < rect.y + rect.height; y++) {
      for (let x = rect.x; x < rect.x + rect.width; x++) {
        const key = `${x},${y}`
        assert.ok(!painted.has(key), `cell ${key} is painted twice (seams overlap)`)
        painted.add(key)
      }
    }
  }

  assert.deepEqual([...painted].sort(), [...expected].sort(), 'the rects cover the art exactly')

  // Solid bands are merged, so neighbouring cells share one shape: fewer nodes
  // and no hairline between them.
  assert.ok(
    script.MARK_RECTS.length < expected.size / 2,
    `the cells are merged (${script.MARK_RECTS.length} rects for ${expected.size} pixels)`
  )
})

test('the mark is painted with live brand tokens, not hard-coded logo hexes', () => {
  assert.match(boot, /var\(--color-primary\)/)
  assert.match(boot, /var\(--color-secondary\)/)
  assert.match(boot, /color-mix\(in oklab/)
  // The gradient runs top-left -> bottom-right across the mark box (135° in
  // logo-system.md), which in SVG is the userSpaceOnUse viewBox diagonal.
  assert.match(boot, /<linearGradient[^>]*gradientUnits="userSpaceOnUse"/)
  assert.match(boot, /x1="0"\s+y1="0"/)
  assert.match(boot, /:x2="CELL_COLS"\s+:y2="CELL_ROWS"/)
  assert.match(boot, /135°/)
  // Every stop keeps a plain token fallback for browsers without color-mix.
  assert.match(boot, /\.boot-stop-mid \{\s*stop-color: var\(--color-primary\);/)
  // The v0.1 logo pair must keep coming from the theme so light/dark and
  // third-party themes stay brand-locked.
  assert.doesNotMatch(boot, /#(?:cd0099|cc0099|8f008e|8f008f)/i)
})

test('the screen is announced and the decoration is hidden', () => {
  assert.match(boot, /role="status"/)
  assert.match(boot, /aria-live="polite"/)
  assert.match(boot, /class="boot-stage" aria-hidden="true"/)
  assert.match(boot, /<svg[\s\S]*?aria-hidden="true"[\s\S]*?focusable="false"/)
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

test('the mark scales with the viewport, not with a font size', () => {
  // A portrait phone gets the whole glyph inside the viewport: the size is a
  // viewport clamp on the SVG box, so no glyph metric can shrink it to mush.
  assert.match(boot, /\.boot-mark \{[\s\S]*?height: clamp\(/)
  assert.match(boot, /\.boot-mark \{[\s\S]*?max-width: min\(78vw, 320px\)/)
  assert.doesNotMatch(boot, /font-size: clamp\(\s*8px/)
  assert.match(boot, /min-height: 100dvh/)
})

test('motion is decorative and fully disabled for reduced motion', () => {
  assert.match(boot, /@media \(prefers-reduced-motion: reduce\)/)
  const reduced = boot.slice(boot.indexOf('@media (prefers-reduced-motion: reduce)'))
  assert.match(reduced, /animation: none/)
  assert.match(reduced, /clip-path: none/)
})
