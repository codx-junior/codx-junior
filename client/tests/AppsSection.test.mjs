/**
 * `components/layout/AppsSection.vue` launcher contract (no DOM).
 *
 * The sidebar must not special-case any view: Home and the harness diagnostics
 * panel are launched through the same `openApp()` helper as Git and the File
 * Explorer, so every entry picks the dockview panel on desktop and the route
 * otherwise.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')

test('the Home launcher goes through the unified opener', () => {
  const sidebar = read('src/components/layout/AppsSection.vue')

  assert.match(sidebar, /label="Home"[\s\S]{0,120}?@click="handleNavigateToHome"/)
  assert.match(sidebar, /handleNavigateToHome\(\) \{\s*this\.openApp\('home'\)\s*\}/)
  // It used to be routed around the opener (router.push / a tab mutation),
  // which is what made the item inert.
  assert.doesNotMatch(sidebar, /handleNavigateToHome\(\) \{[\s\S]{0,120}?\$router\.push/)
})

test('the Harness diagnostics launcher opens like Git and File Explorer', () => {
  const sidebar = read('src/components/layout/AppsSection.vue')

  assert.match(sidebar, /label="Harness"[\s\S]{0,160}?@click="handleNavigateToHarness"/)
  assert.match(sidebar, /handleNavigateToHarness\(\) \{\s*this\.openApp\('harness'\)\s*\}/)

  // Parity check: the reference launchers use the very same helper.
  for (const handler of ['handleNavigateToGitView', 'handleNavigateToFileExplorer']) {
    assert.match(
      sidebar,
      new RegExp(`${handler}\\(\\) \\{\\s*this\\.openApp\\('`),
      `${handler} must keep using openApp()`
    )
  }
})
