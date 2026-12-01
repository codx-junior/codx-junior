/**
 * Project settings collapsible bar (no DOM).
 *
 * The settings view used to render a fixed `w-64` sidebar (its "drawer") plus a
 * duplicated daisyUI `.drawer` block for small screens and a second top tab
 * strip. There is now exactly ONE collapsible bar at every width: expanded it
 * shows icons + labels, collapsed it turns into a `w-16` icon rail where every
 * icon keeps its label through a tooltip (`title`) and `aria-label`. The
 * collapsed flag lives in the ui store so the choice survives a reload.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')

const view = read('src/views/ProjectSettings.vue')
const uiStore = read('src/store/ui.js')

test('the settings bar is collapsible: w-64 expanded, w-16 icon rail collapsed', () => {
  assert.match(
    view,
    /settingsBarCollapsed \? 'w-16' : 'w-64'/,
    'the bar width follows the collapsed flag'
  )
  assert.match(view, /transition-all duration-200/, 'the width change is animated')
  assert.doesNotMatch(
    view,
    /<aside class="hidden @md:flex w-64/,
    'the fixed-width sidebar is gone'
  )
})

test('collapsed: only icons stay, labels are hidden but reachable', () => {
  // Icons are always rendered.
  assert.match(view, /<i :class="`fa-solid \$\{item\.icon\} w-4 text-center`"><\/i>/)
  // Labels disappear in the collapsed rail.
  assert.match(view, /<span v-if="!settingsBarCollapsed" class="text-sm">\{\{ item\.label \}\}<\/span>/)
  // Every icon keeps its meaning: tooltip when collapsed + aria-label always.
  assert.match(view, /:title="settingsBarCollapsed \? item\.label : null"/)
  assert.match(view, /:aria-label="item\.label"/)
  assert.match(view, /:aria-current="activeTab === item\.id \? 'page' : null"/)
  // Icons are centred in the rail instead of left aligned.
  assert.match(view, /settingsBarCollapsed \? 'justify-center px-0 py-3' : 'text-left px-4 py-3 gap-3'/)
})

test('the collapsed rail keeps the footer actions as icon buttons', () => {
  assert.match(view, /:title="settingsBarCollapsed \? 'Reload' : null"/)
  assert.match(view, /:title="settingsBarCollapsed \? 'Save changes' : null"/)
  assert.match(view, /<span v-if="!settingsBarCollapsed">Reload<\/span>/)
  assert.match(view, /<span v-if="!settingsBarCollapsed">Save Changes<\/span>/)
})

test('the bar has an expand and a collapse control wired to toggleSettingsBar', () => {
  assert.match(view, /title="Expand settings bar"[\s\S]{0,200}@click="toggleSettingsBar"/)
  assert.match(view, /title="Collapse settings bar"[\s\S]{0,200}@click="toggleSettingsBar"/)
  assert.match(view, /toggleSettingsBar\(\) \{[\s\S]{0,200}setProjectSettingsCollapsed/)
})

test('the collapsed state is persisted in the ui store', () => {
  assert.match(uiStore, /projectSettingsCollapsed: false/, 'state default is expanded')
  assert.match(
    uiStore,
    /setProjectSettingsCollapsed\(state, collapsed\) \{[\s\S]{0,200}state\.projectSettingsCollapsed = Boolean\(collapsed\)[\s\S]{0,120}saveState\(\)/,
    'the mutation writes the flag and persists the ui state'
  )
  assert.match(view, /this\.\$storex\?\.ui\?\.projectSettingsCollapsed/, 'the view reads the stored flag')
})

test('there is no drawer any more: the bar is the only navigation', () => {
  // No daisyUI drawer markup, no drawer toggle/overlay/side and no menu button.
  assert.doesNotMatch(view, /class="drawer/, 'no .drawer component is rendered')
  assert.doesNotMatch(view, /drawer-toggle|drawer-overlay|drawer-side|drawer-content/)
  assert.doesNotMatch(view, /project-settings-drawer/)
  assert.doesNotMatch(view, /fa-bars/, 'no hamburger that opens a drawer')
  // The bar itself is visible at every width instead of only above @md.
  assert.match(
    view,
    /class="flex shrink-0 bg-base-200 border-r border-base-100 flex-col transition-all duration-200"/
  )
  assert.doesNotMatch(view, /hidden @md:flex/, 'the bar is never hidden behind a breakpoint')
  // No duplicated top tab strip either: the bar is the only tab control.
  assert.doesNotMatch(view, /Tab Navigation/)
})

test('every settings pane is rendered once (the drawer copy is gone)', () => {
  const panes = ['general', 'git', 'ai', 'mcp', 'knowledge', 'traefik', 'miscellaneous', 'danger']
  for (const pane of panes) {
    const matcher = new RegExp(`activeTab === '${pane}'`, 'g')
    const found = view.match(matcher) || []
    assert.equal(found.length, 1, `pane '${pane}' must exist exactly once, found ${found.length}`)
  }
})

test('the bar starts collapsed on narrow screens so the content keeps room', () => {
  assert.match(view, /collapseBarOnNarrowScreen\(\) \{[\s\S]{0,400}max-width: 767px/)
  assert.match(view, /mounted\(\) \{[\s\S]{0,120}this\.collapseBarOnNarrowScreen\(\)/)
})

test('the settings rows stack on narrow screens', () => {
  assert.match(view, /flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-6/)
  assert.match(view, /class="w-full sm:w-96/)
})
