/**
 * FileExplorer.vue — the entry tiles carry no badges.
 *
 *   node --test tests/FileExplorer.test.mjs
 *
 * The tile used to show a "project" pill (a folder that already is a
 * codx-junior project) and a git letter badge ("M" for a modified file). Both
 * are gone: a project folder is preceded by the cubes icon and named with the
 * main colour, and a changed file is named with the colour of its git status.
 * These assertions read the single file component itself, the colours and the
 * icon class come from utils/fileEntryName (see fileEntryName.test.mjs).
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')

const explorer = read('src/components/filebrowser/FileExplorer.vue')

test('the "project" pill and its cube logo are gone', () => {
  assert.doesNotMatch(explorer, /badge-primary badge-outline/, 'the "project" pill is gone')
  // The plain cube icon (the pill logo) was replaced by the cubes icon.
  assert.doesNotMatch(explorer, /fa-solid fa-cube(?!s)/, 'the pill cube icon is gone')
})

test('the git letter badge is gone', () => {
  assert.doesNotMatch(explorer, /gitStatusFor\(entry\)\.badge\b/, 'no git letter badge')
  assert.doesNotMatch(explorer, /gitStatusFor\(entry\)\.badgeClass/, 'no git badge class')
})

test('the list, the grid and the preview view all colour the entry name', () => {
  const occurrences = explorer.match(/nameClassFor\(entry\)/g) || []
  assert.ok(occurrences.length >= 3, `expected the three views to colour the name, got ${occurrences.length}`)
  assert.match(
    explorer,
    /nameClassFor\(entry\)\s*\{[\s\S]{0,200}?entryNameClass\(entry,\s*this\.gitStatusFor\(entry\)\)/,
    'nameClassFor feeds the entry status into the shared helper'
  )
})

test('the list, the grid and the preview view all render the cubes icon before the name', () => {
  const icons = explorer.match(/projectIconFor\(entry\)/g) || []
  // one `v-if` + one `:class` per view
  assert.ok(icons.length >= 6, `expected the cubes icon in the three views, got ${icons.length}`)
  assert.match(
    explorer,
    /projectIconFor\(entry\)\s*\{[\s\S]{0,200}?entryProjectIcon\(entry\)/,
    'projectIconFor comes from the shared helper'
  )
  // Every rendered icon sits before the name of the same entry
  const blocks = [...explorer.matchAll(/projectIconFor\(entry\)([\s\S]{0,400}?)nameClassFor\(entry\)/g)]
  assert.ok(blocks.length >= 3, `expected the icon and the name in the three views, got ${blocks.length}`)
})
