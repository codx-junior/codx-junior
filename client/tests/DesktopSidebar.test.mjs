/**
 * `components/layout/DesktopSidebar.vue` — the left bar that hosts the docked
 * voice assistant.
 *
 * The rule under test: the bar expands/collapses through the store actions
 * (`expandSidebar` / `collapseSidebar`), NOT by flipping the flag, because
 * collapsing is what undocks a docked assistant (a 64px rail cannot host the
 * panel) and expanding is what makes room for it again.
 */
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'

const here = dirname(fileURLToPath(import.meta.url))
const source = readFileSync(resolve(here, '../src/components/layout/DesktopSidebar.vue'), 'utf8')

test('collapsing and expanding go through the store actions', () => {
  const toggle = source.match(/toggleCollapse\(\) \{([\s\S]*?)\n    \},/)
  assert.ok(toggle, 'toggleCollapse must exist')
  assert.match(toggle[1], /isSidebarExpanded/)
  assert.match(toggle[1], /collapseSidebar\(\)/)
  assert.match(toggle[1], /expandSidebar\(\)/)
  assert.doesNotMatch(toggle[1], /toggleSidebar\(\)/, 'the raw flag flip no longer undocks')
})

test('the two widths of the rail stay the single source of layout', () => {
  assert.match(source, /isCollapsed \? 'w-16' : 'w-64'/)
})
