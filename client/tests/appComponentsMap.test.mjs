/**
 * The app → component map is the contract between `config/apps.js` and the
 * lazily loaded screens: an app key that is missing here renders an empty
 * panel, and a path that does not exist fails only at runtime, when the user
 * opens the screen (after a redeploy, on the chunk the browser cannot find).
 *
 * This test therefore checks the two things a static map can get wrong:
 * every mapped `import('../...')` resolves to a real file, and the screens this
 * change introduces are registered under the key their app defines.
 *
 * Run with: node --test tests/*.test.mjs
 */
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'

const here = dirname(fileURLToPath(import.meta.url))
const source = path => readFile(resolve(here, path), 'utf8')

const componentsMap = await source('../src/config/appComponentsMap.js')
const apps = await source('../src/config/apps.js')

// `lazy(() => import('../views/HomeView.vue'))` → '../views/HomeView.vue'
const importPaths = [...componentsMap.matchAll(/lazy\(\(\) => import\('([^']+)'\)\)/g)]
  .map(match => match[1])

test('every lazily loaded component path points to an existing file', async () => {
  assert.ok(importPaths.length > 20, 'the map should hold the whole application')
  const missing = []
  for (const relative of importPaths) {
    try {
      await source(resolve(here, '../src/config', relative))
    } catch (error) {
      missing.push(relative)
    }
  }
  assert.deepEqual(missing, [])
})

test('every app of the registry resolves to a component', () => {
  const componentKeys = new Set(
    [...componentsMap.matchAll(/^ {2}'?([a-zA-Z0-9_-]+)'?: lazy/gm)].map(
      match => match[1]
    )
  )
  const appComponents = [...apps.matchAll(/component: '([^']+)'/g)].map(
    match => match[1]
  )
  const missing = appComponents.filter(component => !componentKeys.has(component))
  assert.deepEqual(missing, [])
})

test('the work area registers the overview and keeps Planning', () => {
  assert.match(
    componentsMap,
    /'work-overview': lazy\(\(\) => import\('\.\.\/components\/kanban\/board\/WorkOverviewView\.vue'\)\)/
  )
  assert.match(
    componentsMap,
    /'planning': lazy\(\(\) => import\('\.\.\/components\/kanban\/board\/PlanningView\.vue'\)\)/
  )
  assert.match(apps, /component: 'work-overview'/)
  assert.match(apps, /component: 'planning'/)
})
