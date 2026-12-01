/**
 * `views/HarnessModeView.vue` hosting contract (no DOM).
 *
 * The view is an ordinary app: on desktop it is mounted in a dockview panel of
 * the ".../desktop" route. Replacing the route from a panel closes the whole
 * workspace, so URL synchronisation may only happen when this view owns the
 * `/harness-mode` route.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')

test('syncRoute only rewrites the URL when the view owns the route', () => {
  const view = read('src/views/HarnessModeView.vue')

  assert.match(view, /function syncRoute\(query = \{\}, params = route\.params\)/)
  assert.match(view, /if \(route\.name !== 'harness-mode'\) return Promise\.resolve\(\)/)

  // Only syncRoute may build a harness-mode location.
  const replaces = [...view.matchAll(/router\.replace\(\{\s*name: 'harness-mode'/g)]
  assert.equal(replaces.length, 1, 'only syncRoute may replace the route')
})

test('every navigation helper goes through the guard', () => {
  const view = read('src/views/HarnessModeView.vue')

  assert.match(view, /function selectSession\([\s\S]*?syncRoute\(\{ \.\.\.route\.query, session: sessionId \}\)/)
  assert.match(view, /function newSession\(\)[\s\S]*?syncRoute\(\{\}\)/)
  assert.match(view, /function closeSession\(\)[\s\S]*?syncRoute\(\{\}\)/)
  // The composer project selector is NOT a navigation helper any more: it adds a
  // WORKING project instead of switching the active one (see the next test).
  assert.match(view, /function selectProject\([\s\S]*?\$storex\.harness\.addWorkingProject\(projectId\)/)
})

test('the project selector sets a working project, never the active one', () => {
  const view = read('src/views/HarnessModeView.vue')

  // Choosing a project appends a node to the left bar and targets the ticket.
  assert.match(view, /function selectProject\([\s\S]*?\$storex\.harness\.addWorkingProject\(projectId\)/)
  assert.match(view, /function selectProject\([\s\S]*?workingProjectId\.value = projectId/)
  // It must not switch the active project any more.
  assert.doesNotMatch(
    view,
    /function selectProject\([\s\S]{0,900}?activeProjectChanged/,
    'selectProject must not switch the active project'
  )
  // The ticket is created in the composer project (a working/child project).
  assert.match(view, /project_id: composerProject\.value\?\.project_id \|\| undefined/)
  // The working projects are restored per active project.
  assert.match(view, /\$storex\.harness\.restoreWorkingProjects\(projectId\)/)
})

test('the diagnostics panel is opened as an app, never by pushing a route', () => {
  const view = read('src/views/HarnessModeView.vue')

  assert.match(view, /function openDiagnostics\(\) \{\s*\$storex\.ui\.openApp\('harness'\)\s*\}/)
  assert.doesNotMatch(view, /\$router\.push\(\{\s*name: 'harness-mode'/)
})
