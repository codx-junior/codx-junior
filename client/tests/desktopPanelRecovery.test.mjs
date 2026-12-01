// Desktop panels are code-split apps: a panel that fails to load must be able
// to heal itself. Three contract checks, all source level (this suite runs with
// `node --test` and has no browser):
//   1. the lazy loader retries a failed chunk import (stale chunk after deploy),
//   2. the desktop re-adds a panel that errored once before dropping it,
//   3. a saved layout that cannot be restored is dropped, not retried forever.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const read = (relative) => readFileSync(join(here, '..', relative), 'utf8')

const appComponentsMap = read('src/config/appComponentsMap.js')
const desktop = read('src/components/desktop/Desktop.vue')
const views = read('src/store/views.js')

test('lazily loaded apps retry a failed chunk import', () => {
  // The Repository (git-view) app is one of these lazy chunks.
  assert.match(appComponentsMap, /'git-view': lazy\(\(\) => import\('\.\.\/components\/repo\/GitView\.vue'\)\)/)
  assert.match(appComponentsMap, /const lazy = \(loader\) => defineAsyncComponent\(\{[\s\S]*?loader,/)
  const lazyBlock = appComponentsMap.slice(appComponentsMap.indexOf('const lazy ='))
  assert.match(lazyBlock, /onError\(error, retry, fail, attempts\) \{/)
  assert.match(lazyBlock, /if \(attempts <= 2\) \{\s*retry\(\)/)
  assert.match(lazyBlock, /\} else \{\s*fail\(\)/)
})

test('a failing panel is re-added once before it is removed', () => {
  const handler = desktop.slice(desktop.indexOf('onPanelError(event) {'))
  const body = handler.slice(0, handler.indexOf('\n    },'))
  // The re-add comes BEFORE the unconditional removal that killed the tab.
  assert.match(body, /this\.panelRetries\[panelId\] = attempts \+ 1/)
  assert.match(body, /this\.\$storex\.views\.removePanelFromDesktop\(panelId\)\s*this\.\$nextTick\(\(\) => this\.syncPanelsWithApps\(\)\)/)
  assert.match(body, /if \(panelId && openApp && attempts < 1\)/)
  assert.match(desktop, /panelRetries: \{\}/)
})

test('a layout that cannot be restored is dropped instead of retried', () => {
  const action = views.slice(views.indexOf('async autoLoadLastLayout('))
  const body = action.slice(0, action.indexOf('async createEmptyLayout('))
  assert.match(body, /try \{\s*desktopApi\.fromJSON\(layout\)/)
  assert.match(body, /catch \(restoreError\)/)
  // The broken layout must not survive in the storage: otherwise every reload
  // restores the same broken dockview JSON and the tab never loads again.
  assert.match(body, /localStorage\.removeItem\(key\)/)
  assert.match(body, /state\.loadedView = false/)
  assert.match(body, /await \$storex\.views\.createEmptyLayout\(\)/)
})
