/**
 * The settings screen documents itself.
 *
 * The user asked for the settings to be explained in the same screen (or a
 * right-hand panel) including their special behaviour, "for example with the
 * dependencies". These tests keep that contract: a documentation panel next to
 * the form, one entry per field of every tab, and an explicit explanation of
 * the three dependency lists.
 *
 * The file is named after the module (SettingsDocsPanel.vue) on purpose: the
 * QA gate maps a changed source to the tests whose file name contains its stem.
 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const read = path => readFileSync(resolve(here, '..', path), 'utf8')

const view = read('src/views/ProjectSettings.vue')
const panel = read('src/components/project_settings/SettingsDocsPanel.vue')

test('the settings view renders the documentation panel next to the form', () => {
  assert.match(
    view,
    /import SettingsDocsPanel from '@\/components\/project_settings\/SettingsDocsPanel\.vue'/
  )
  assert.match(view, /<SettingsDocsPanel :tab="activeTab" \/>/)
  assert.match(
    view,
    /<div class="flex-1 flex overflow-hidden min-w-0">[\s\S]{0,200}flex-1 overflow-y-auto p-4 sm:p-8/,
    'the form and the panel share a row'
  )
})

test('the panel is collapsible and announced for accessibility', () => {
  assert.match(panel, /data-ui="settings-docs-panel"/)
  assert.match(panel, /data-ui="settings-docs-toggle"[\s\S]{0,200}@click="open = !open"/)
  assert.match(panel, /:aria-expanded="String\(open\)"/)
  assert.match(panel, /aria-label="Settings documentation"/)
})

test('every settings tab has documentation', () => {
  const navIds = [...view.matchAll(/\{ id: '([a-z]+)', label:/g)].map(match => match[1])
  assert.ok(navIds.length >= 8, `expected the full navigation, found ${navIds.join(', ')}`)
  for (const id of navIds) {
    assert.match(panel, new RegExp(`^  ${id}: \\{`, 'm'), `tab '${id}' is documented`)
  }
})

test('the three dependency lists are documented one by one', () => {
  for (const field of [
    'project_dependencies',
    'read_project_dependencies',
    'read_write_project_dependencies'
  ]) {
    assert.match(panel, new RegExp(`name: '${field}'`), `${field} has its own entry`)
  }
})

test('the special behaviour of the dependencies is explained', () => {
  assert.match(panel, /title: 'How the three dependency lists differ'/)
  assert.match(panel, /title: 'One project, one list'/)
  assert.match(panel, /title: 'Rules the pickers enforce'/)
  assert.match(panel, /only widens the search/)
  assert.match(panel, /never opened by the file tools/)
  assert.match(panel, /cannot depend on itself/)
  assert.match(panel, /flagged in yellow/)
  assert.match(panel, /does not need to be listed|do not need to be listed/)
})

test('the notes are rendered, not only declared', () => {
  assert.match(panel, /data-ui="settings-docs-note"/)
  assert.match(panel, /v-for="note in doc\.notes"/)
  assert.match(panel, /v-for="field in doc\.fields"/)
})
