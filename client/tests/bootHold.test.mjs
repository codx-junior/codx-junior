/**
 * `components/boot/bootHold.js` + how `App.vue` uses it (no DOM).
 *
 * The splash is a designed moment, not a 40 ms flicker on a warm start, so the
 * shell paints the product only after BOTH the store is ready and a floor
 * measured from page load has passed. The bugs worth pinning are the quiet ones:
 * a floor set to zero (the flash comes back), the product painting at 300 ms
 * because the store was fast, and a timer that outlives the component and flips
 * state on a dead instance.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

import { BOOT_MIN_MS, bootHoldDelay } from '../src/components/boot/bootHold.js'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const app = readFileSync(join(ROOT, 'src/App.vue'), 'utf8')

test('the boot screen is on screen for at least two seconds', () => {
  assert.equal(BOOT_MIN_MS, 2000)
  // Wall clock, not a theme/feature flag.
  assert.equal(typeof BOOT_MIN_MS, 'number')
})

test('the floor is measured from page load, not from the store being ready', () => {
  assert.equal(bootHoldDelay(0, 0), 2000, 'a cold frame keeps the whole floor')
  assert.equal(bootHoldDelay(0, 500), 1500)
  assert.equal(bootHoldDelay(0, 1999), 1)
  assert.equal(bootHoldDelay(0, 2000), 0, 'the floor is spent')
  assert.equal(bootHoldDelay(0, 9000), 0, 'a slow boot is never held longer')
})

test('a broken clock can only lengthen the hold, never skip the screen', () => {
  // `startedAt` in the future (skewed clock) reads as "not started yet".
  assert.equal(bootHoldDelay(5000, 0), 2000)
  // Non-numeric inputs fall back to the full floor instead of `NaN`/`0`.
  assert.equal(bootHoldDelay(Number.NaN, 10), 2000)
  assert.equal(bootHoldDelay(0, Number.NaN), 2000)
  assert.equal(bootHoldDelay(0, 0, Number.NaN), 2000)
  for (const delay of [bootHoldDelay(Number.NaN, 10), bootHoldDelay(0, 10_000)]) {
    assert.ok(Number.isFinite(delay) && delay >= 0, `delay must be usable, got ${delay}`)
  }
})

test('App paints the product only after store ready AND the floor', () => {
  assert.match(app, /import \{ bootHoldDelay \} from '\.\/components\/boot\/bootHold\.js'/)
  assert.match(app, /const bootStartedAt = Date\.now\(\)/)
  assert.match(app, /const bootHoldLeft = bootHoldDelay\(bootStartedAt\)/)
  assert.match(app, /if \(bootHoldLeft <= 0\) bootHoldDone\.value = true/)
  assert.match(app, /setTimeout\(\(\) => \{ bootHoldDone\.value = true \}, bootHoldLeft\)/)
  // The gate is an AND: a fast store alone does not dismiss the splash…
  assert.match(app, /const shellReady = computed\(\(\) => uiReady\.value && bootHoldDone\.value\)/)
  // …and the shell is what the template mounts, not `uiReady` directly.
  assert.match(app, /v-if="shellReady"/)
  assert.equal((app.match(/v-if="uiReady"/g) || []).length, 0)
  assert.match(app, /<BootScreen v-else \/>/)
})

test('the timer is released when the shell unmounts', () => {
  assert.match(app, /import \{[^}]*onBeforeUnmount[^}]*\} from 'vue'/)
  assert.match(app, /onBeforeUnmount\(\(\) => \{\s*\n\s*clearTimeout\(bootHoldTimer\)/)
})
