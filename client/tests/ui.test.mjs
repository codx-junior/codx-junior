/**
 * `store/ui.js` tab routing (no DOM).
 *
 * Home is a real app (HomeView, registered in config/apps.js). `setActiveTab`
 * must therefore resolve it through the unified `openApp()` opener in every
 * mode. Treating Home as "no app" only cleared the active panel (empty desktop
 * welcome instead of HomeView) and was a complete no-op outside mobile, which
 * is why the Apps → Home link did nothing.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')

test('setActiveTab resolves Home through the unified opener', () => {
  const ui = read('src/store/ui.js')

  assert.match(
    ui,
    /setActiveTab\(state, tab\) \{[\s\S]{0,700}?if \(tab === 'home'\) \{\s*state\.activeTab = 'home'\s*\$storex\.ui\.openApp\('home'\)/
  )
  // The mobile-only branch is what left the link dead everywhere else.
  assert.doesNotMatch(ui, /if \(state\.isMobile\) \{\s*\$storex\.ui\.openApp\('home'\)/)
  assert.doesNotMatch(ui, /if \(tab === 'home'\) \{[\s\S]{0,200}?state\.activeApp = null/)
})

test('any other tab keeps going through openApp', () => {
  const ui = read('src/store/ui.js')

  assert.match(
    ui,
    /state\.activeTab = tab\s*\$storex\.ui\.openApp\(tab\)\s*\$storex\.ui\.saveState\(\)/
  )
  // The public helpers delegate instead of duplicating the routing rules.
  assert.match(ui, /openHome\(\) \{\s*\$storex\.ui\.setActiveTab\('home'\)\s*\}/)
  assert.match(ui, /openTasks\(\) \{\s*\$storex\.ui\.setActiveTab\('task-list'\)\s*\}/)
})
