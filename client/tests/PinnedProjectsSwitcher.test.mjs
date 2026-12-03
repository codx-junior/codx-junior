/**
 * `components/layout/PinnedProjectsSwitcher.vue` — the sidebar quick switcher.
 *
 * It is the SAME list the pickers star: the component speaks the user's
 * vocabulary ("Favorites"), and the visit of a project is recorded by the
 * canonical switch of `store/project.js`, so every entry point (picker, sidebar,
 * top bar, deep link) feeds one persisted list.
 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

const pinnedSwitcher = await readFile(
  new URL('../src/components/layout/PinnedProjectsSwitcher.vue', import.meta.url),
  'utf8'
)
const projectStore = await readFile(
  new URL('../src/store/project.js', import.meta.url),
  'utf8'
)

test('the sidebar switcher speaks the same favorite language as the pickers', () => {
  assert.match(pinnedSwitcher, /Favorites/)
  assert.match(pinnedSwitcher, /Remove from favorites/)
})

test('the canonical project switch records the visit', () => {
  const switchBody = projectStore.slice(projectStore.indexOf('async activeProjectChanged ('))
  assert.match(
    switchBody,
    /\$storex\.ui\.recordProjectVisit\?\.\(state\.activeProject\?\.project_id\)/,
    'every entry point (picker, sidebar, deep link) feeds one list'
  )
  assert.ok(
    switchBody.indexOf('recordProjectVisit') < switchBody.indexOf('syncRouteProjectPrefix'),
    'the visit is recorded while the project is being activated'
  )
})
