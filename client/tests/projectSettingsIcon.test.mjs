/**
 * Project settings: saving reloads the stored project, and the Delete section.
 *
 *  - After `Save changes` the stored project info must be refreshed, so a new
 *    name or icon shows up in the menus and lists WITHOUT reloading the page.
 *    `settings.read()` only refreshed the form; the catalogue
 *    (`$storex.projects.allProjects`) was never updated, so every other view
 *    kept rendering the previous icon.
 *  - The delete button used to `$emit('delete')` into the void: the view is a
 *    route, not a component with a listener, so the project was never removed.
 *
 * The icon resolution itself lives in `projectIcon.test.mjs` and the file
 * explorer in `ProjectFilePicker.test.mjs`.
 *
 * Run with: `cd client && npm test`
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')

const api = read('src/api/api.js')
const store = read('src/store/project.js')
const view = read('src/views/ProjectSettings.vue')

test('saving the settings refreshes the stored project catalogue', () => {
  assert.match(
    view,
    /const saved = await this\.\$project\.\$api\.settings\.save\(payload\)/,
    'the save keeps the response'
  )
  assert.match(
    view,
    /await this\.\$storex\.projects\.applyProjectSettings\(saved\)/,
    'the new name/icon is applied to the catalogue right after saving'
  )
  assert.match(store, /applyProjectSettings\(\{ state \}, settings\) \{/)

  const merge = store
    .split('applyProjectSettings({ state }, settings) {')[1]
    .split('removeProject({ state }, projectId) {')[0]
  assert.match(merge, /'project_name',\s*'project_icon',/, 'the icon and the name travel together')
  assert.match(merge, /'project_icon_path'/, 'the stored icon value is refreshed too')
  assert.doesNotMatch(
    merge,
    /setAllProjects/,
    'the merge updates the objects in place: replacing them would drop $api/$state'
  )
})

test('the icon is saved as stored, not as the resolved URL', () => {
  assert.match(view, /payload\.project_icon = this\.iconValue/)
  assert.doesNotMatch(
    view,
    /v-model="settings\.project_icon"/,
    'the input edits the stored value, never the resolved URL'
  )
  assert.match(
    view,
    /this\.iconValue = this\.settings\?\.project_icon_path \?\? this\.settings\?\.project_icon \?\? ''/,
    'the form starts from the stored value'
  )
})

test('the delete section removes the project through the API', () => {
  assert.match(view, /data-ui="delete-project"/, 'the section has a stable hook')
  assert.match(view, /data-ui="delete-project-confirm"[\s\S]{0,80}@click\.stop="deleteProject"/)
  assert.match(
    view,
    /async deleteProject\(\) \{[\s\S]{0,900}await this\.\$storex\.api\.projects\.delete\(codxPath\)/
  )
  assert.match(
    view,
    /deleteProject[\s\S]{0,1200}\$storex\.projects\.removeProject\(projectId\)/,
    'the deleted project leaves the client catalogue'
  )
  assert.match(
    view,
    /deleteProject[\s\S]{0,1400}\$storex\.projects\.loadAllProjects\(\)/,
    'the catalogue is reloaded before leaving the screen'
  )
  assert.match(view, /data-ui="delete-project-error"/, 'a refused delete is reported')
  assert.match(view, /async deleteProject\(\) \{\s*if \(this\.deleting\) return/, 'a double click deletes once')
})

test('the delete request carries the project and is awaitable', () => {
  assert.match(
    api,
    /delete\(codxPath\) \{[\s\S]{0,600}return API\.delete\(`\/api\/projects\$\{query\}`\)/,
    'the DELETE is awaited by the view'
  )
  assert.match(
    store,
    /removeProject\(\{ state \}, projectId\) \{[\s\S]{0,400}delete state\.allProjectsById\[projectId\]/
  )
})

test('the delete tab is labelled Delete and is documented', () => {
  assert.match(view, /\{ id: 'danger', label: 'Delete', icon: 'fa-trash' \}/)
})
