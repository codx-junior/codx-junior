/**
 * File browser entry names — colours and the cubes icon instead of badges.
 *
 *   node --test tests/fileEntryName.test.mjs
 *
 * The explorer used to decorate the entries with a "project" pill (a folder
 * that already is a codx-junior project) and with a git letter badge ("M" for
 * a modified file). Both badges are gone: a project folder is named with the
 * main colour of the theme and preceded by the cubes icon, and a changed file
 * is named with the colour of its git status, so a modified file is named with
 * the warning colour. Directories never take a status colour, because the
 * status of a folder is just the aggregate of its contents.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

import {
  PROJECT_ICON_CLASS,
  PROJECT_NAME_CLASS,
  entryNameClass,
  entryNameTitle,
  entryProjectIcon
} from '../src/utils/fileEntryName.js'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')

const explorer = read('src/components/filebrowser/FileExplorer.vue')

// The git status meta of the explorer is the source of truth for the colours:
// a modified file is the "M" entry of GIT_STATUS_META.
const modifiedColor = explorer.match(/M:\s*\{[^}]*color:\s*'(text-[a-z]+)'/)?.[1]
const MODIFIED = { code: 'M', label: 'Modified', color: modifiedColor }

test('a folder that already is a codx-junior project is named with the main colour', () => {
  assert.equal(PROJECT_NAME_CLASS, 'text-primary')
  const entry = { name: 'api', is_dir: true, is_codx_project: true }
  assert.equal(entryNameClass(entry, null), 'text-primary')
})

test('a modified file is named with the warning colour', () => {
  // The colour comes from the same meta as the (removed) "M" badge.
  assert.equal(modifiedColor, 'text-warning')
  const entry = { name: 'FileExplorer.vue', is_dir: false }
  assert.equal(entryNameClass(entry, MODIFIED), 'text-warning')
})

test('the main colour wins over the status colour', () => {
  const project = { name: 'client', is_dir: true, is_codx_project: true }
  assert.equal(entryNameClass(project, MODIFIED), 'text-primary')
})

test('directories never take a status colour', () => {
  const folder = { name: 'src', is_dir: true }
  assert.equal(entryNameClass(folder, MODIFIED), '')
})

test('an unchanged file and an entry without status keep the default colour', () => {
  assert.equal(entryNameClass({ name: 'README.md', is_dir: false }, null), '')
  assert.equal(entryNameClass({ name: 'README.md', is_dir: false }, { code: 'M' }), '')
  assert.equal(entryNameClass(null, MODIFIED), '')
})

test('a project folder is preceded by the cubes icon', () => {
  assert.equal(PROJECT_ICON_CLASS, 'fa-solid fa-cubes')
  const project = { name: 'api', is_dir: true, is_codx_project: true }
  assert.equal(entryProjectIcon(project), 'fa-solid fa-cubes')
  // Everything that is not a project gets no icon: not another folder, not a file
  assert.equal(entryProjectIcon({ name: 'src', is_dir: true }), '')
  assert.equal(entryProjectIcon({ name: 'index.js', is_dir: false }), '')
  assert.equal(entryProjectIcon({ name: 'index.js', is_dir: false, is_codx_project: false }), '')
  assert.equal(entryProjectIcon(null), '')
})

test('the tooltip keeps what the badges used to say', () => {
  const folder = { name: 'api', is_dir: true, is_codx_project: true }
  const file = { name: 'index.js', is_dir: false }
  assert.equal(entryNameTitle(folder, null), 'api · codx-junior project')
  assert.equal(entryNameTitle(file, MODIFIED), 'index.js · Modified')
  assert.equal(entryNameTitle({ name: 'src', is_dir: true }, MODIFIED), 'src')
  assert.equal(entryNameTitle({ name: 'plain.txt' }, null), 'plain.txt')
})
