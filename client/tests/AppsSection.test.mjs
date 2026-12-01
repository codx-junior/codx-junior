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

test('the Harness launcher is gone from the apps menu', () => {
  const sidebar = read('src/components/layout/AppsSection.vue')

  // The harness has its own mode view: it is not an app entry anymore.
  assert.doesNotMatch(sidebar, /label="Harness"/)
  assert.doesNotMatch(sidebar, /handleNavigateToHarness/)

  // Parity check: the remaining launchers still use the very same helper.
  for (const handler of ['handleNavigateToGitView', 'handleNavigateToFileExplorer']) {
    assert.match(
      sidebar,
      new RegExp(`${handler}\\(\\) \\{\\s*this\\.openApp\\('`),
      `${handler} must keep using openApp()`
    )
  }
})

test('the Coworking launcher opens the app, not the company section', () => {
  const sidebar = read('src/components/layout/AppsSection.vue')

  // The handler must be the bare unified opener: a dockview TAB on desktop and
  // the app VIEW in single/mobile mode. It used to short-circuit to
  // `company-home` with `section: 'coworking'`, so the entry always landed on
  // the company workplace in every mode.
  assert.match(
    sidebar,
    /handleNavigateToCoworking\(\) \{\s*this\.openApp\('browser-sessions'\)\s*\}/
  )
  const handler = sidebar.match(/handleNavigateToCoworking\(\) \{([\s\S]*?)\n    \},/)
  assert.ok(handler, 'handleNavigateToCoworking must stay a simple handler')
  assert.doesNotMatch(handler[1], /company-home/, 'no company redirect in the launcher')
  assert.doesNotMatch(handler[1], /section: 'coworking'/, 'no company section in the launcher')
})

test('the Coworking app has both a desktop panel and a single-mode route', () => {
  const apps = read('src/config/apps.js')
  const router = read('src/router/index.ts')

  // `browser-sessions` is what the launcher opens. Desktop mode resolves the
  // registry entry into a dockview panel; single mode pushes its `route`.
  assert.match(apps, /'browser-sessions': \{[\s\S]{0,220}?route: \(\) => \(\{ name: 'browsers' \}\)/)
  assert.match(router, /name: 'browsers', component: BrowsersSessionManager/)
  // …and the route is mounted under the company/workspace prefix as well.
  assert.match(router, /const ADVANCED_ROUTES = PROJECT_ROUTES\.map/)
})
