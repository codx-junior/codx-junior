/**
 * `ProjectFilePicker` — the project file explorer used to choose the icon.
 *
 * The icon setting used to be a URL text input only. It now accepts the path of
 * a file inside the project, and that path is chosen from the project tree
 * instead of typed: the picker browses the project files API and emits the
 * project relative path, so the icon keeps working when the project folder
 * moves.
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

const picker = read('src/components/project/ProjectFilePicker.vue')
const view = read('src/views/ProjectSettings.vue')

test('the picker lists only images and browses the project tree', () => {
  assert.match(picker, /IMAGE_EXTENSIONS = \['\.png'/)
  assert.match(picker, /accepts\(fileName\) \{[\s\S]{0,220}this\.accept\.some/)
  assert.match(picker, /files\.list\(target\)/)
  assert.match(picker, /const path = this\.relativePath\(absolute\)/, 'paths are project relative')
  assert.match(picker, /v-for="folder in folders"/, 'folders are navigable')
  assert.match(picker, /v-for="file in images"/, 'only images are offered')
  assert.match(picker, /data-ui="project-icon-picker-files"/)
})

test('a chosen file emits its project relative path', () => {
  assert.match(picker, /emits: \['select', 'close'\]/)
  assert.match(
    picker,
    /this\.\$emit\('select', file\.path\)/,
    'the stored form is the project relative path'
  )
  assert.match(picker, /this\.\$emit\('close'\)/)
  assert.match(picker, /projectIconFileUrl\(this\.project, entry\.absolute\)/, 'previews are served by the API')
})

test('the picker closes with a button and with Escape', () => {
  assert.match(picker, /<modal :close="true"/)
  assert.match(picker, /handleWindowKeydown\(event\) \{[\s\S]{0,120}Escape/)
  assert.match(picker, /beforeUnmount\(\) \{[\s\S]{0,120}removeEventListener/)
})

test('the settings screen opens the picker for the icon field', () => {
  assert.match(
    view,
    /import ProjectFilePicker from '@\/components\/project\/ProjectFilePicker\.vue'/
  )
  assert.match(
    view,
    /data-ui="project-icon-picker"[\s\S]{0,120}@click="showIconPicker = true"/
  )
  assert.match(view, /<ProjectFilePicker[\s\S]{0,160}@select="onIconSelected"/)
  assert.match(
    view,
    /onIconSelected\(path\) \{[\s\S]{0,120}this\.iconValue = String\(path \|\| ''\)/
  )
  assert.match(
    view,
    /iconPreview\(\) \{[\s\S]{0,220}projectIconUrl/,
    'the preview renders a project file path'
  )
})
