/**
 * Wiring tests for "every view opens through the same opener" (no DOM).
 *
 * Two defects are guarded here:
 *
 *   1. Apps → Home did nothing. `setActiveTab('home')` treated Home as "no
 *      app": on desktop it only cleared the active panel (so the empty welcome
 *      was shown instead of HomeView) and outside mobile it changed nothing at
 *      all, so the link was dead in single mode.
 *
 *   2. The harness view did not open like the other views. `harness-mode` was
 *      declared `routeOnly` in config/apps.js and `fullScreen` in the router, so
 *      opening it replaced the whole desktop workspace instead of adding a panel
 *      the way the Git and File Explorer apps do.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')

test('Apps → Home opens HomeView through the unified opener', () => {
  const ui = read('src/store/ui.js')
  const apps = read('src/config/apps.js')
  const components = read('src/config/appComponentsMap.js')
  const sidebar = read('src/components/layout/AppsSection.vue')

  // Home IS an app: the mutation routes it through openApp() in every mode
  // (dockview panel on desktop, route otherwise) instead of nulling the tab.
  assert.match(
    ui,
    /if \(tab === 'home'\) \{\s*state\.activeTab = 'home'\s*\$storex\.ui\.openApp\('home'\)/
  )
  // The mobile-only guard is what left the link dead everywhere else.
  assert.doesNotMatch(ui, /if \(state\.isMobile\) \{\s*\$storex\.ui\.openApp\('home'\)/)

  assert.match(apps, /home: \{\s*id: 'home', title: 'Home', component: 'home'/)
  assert.match(apps, /home: \{[\s\S]{0,160}?route: \(\) => \(\{ name: 'home' \}\)/)
  assert.match(components, /'home': lazy\(\(\) => import\('\.\.\/views\/HomeView\.vue'\)\)/)
  assert.match(sidebar, /handleNavigateToHome\(\) \{\s*this\.openApp\('home'\)/)
})

test('the harness view is an ordinary app, not a route-only full screen', () => {
  const apps = read('src/config/apps.js')
  const router = read('src/router/index.ts')
  const components = read('src/config/appComponentsMap.js')
  const navigate = read('src/router/navigate.js')
  const sidebar = read('src/components/layout/AppsSection.vue')

  // Same open path as Git / File Explorer: a panel on desktop, a route
  // otherwise. `routeOnly` would force the route (and kill the workspace) and
  // `fullScreen` would drop the shell around the route.
  assert.doesNotMatch(apps, /'harness-mode': \{[\s\S]{0,400}?routeOnly/)
  assert.doesNotMatch(router, /path: '\/harness-mode',[\s\S]{0,200}?fullScreen: true/)
  assert.match(apps, /'harness-mode': \{[\s\S]*?route: \(\) => \(\{ name: 'harness-mode' \}\)/)
  assert.match(components, /'harness-mode': lazy\(\(\) => import\('\.\.\/views\/HarnessModeView\.vue'\)\)/)
  // The opener still supports the routeOnly escape hatch for future apps.
  assert.match(navigate, /!isDesktopMode\(\) \|\| def\.routeOnly/)

  // Harness diagnostics is a launcher item like Git and File Explorer.
  assert.match(sidebar, /label="Harness"[\s\S]{0,120}?@click="handleNavigateToHarness"/)
  assert.match(sidebar, /handleNavigateToHarness\(\) \{\s*this\.openApp\('harness'\)/)
})

test('the harness view only rewrites the URL when it owns the route', () => {
  const view = read('src/views/HarnessModeView.vue')

  // On desktop the view lives in a dockview panel of the ".../desktop" route:
  // replacing the route there closes the whole workspace.
  assert.match(view, /function syncRoute\(query = \{\}, params = route\.params\)/)
  assert.match(view, /if \(route\.name !== 'harness-mode'\) return Promise\.resolve\(\)/)

  // Every navigation helper goes through that guard.
  assert.match(view, /function selectSession\([\s\S]*?syncRoute\(\{ \.\.\.route\.query, session: sessionId \}\)/)
  assert.match(view, /function newSession\(\)[\s\S]*?syncRoute\(\{\}\)/)
  assert.match(view, /function closeSession\(\)[\s\S]*?syncRoute\(\{\}\)/)
  assert.match(view, /await syncRoute\(\{\}, \{ \.\.\.route\.params, projectName: target\.project_name \}\)/)

  // Only syncRoute may build a harness-mode location.
  const replaces = [...view.matchAll(/router\.replace\(\{\s*name: 'harness-mode'/g)]
  assert.equal(replaces.length, 1, 'only syncRoute may replace the route')
})
