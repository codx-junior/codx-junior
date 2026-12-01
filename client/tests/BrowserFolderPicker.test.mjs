/**
 * `BrowserFolderPicker` is the project explorer shared by the browser settings
 * and the coworking image gallery.
 *
 * The gallery ticket asked for the base folder to be *selected in the explorer*
 * ("like the Downloads folder selector"), so the picker has to expose: a single
 * mode for one folder, the already-chosen folder as `modelValue`, and a caller
 * hint telling what the folder is for (a build context, not the browser
 * downloads).
 */
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const read = path => readFileSync(resolve(here, '..', path), 'utf8')

const picker = read('src/components/browsers/BrowserFolderPicker.vue')

test('BrowserFolderPicker accepts a caller hint for its help line', () => {
  assert.match(
    picker,
    /hint: \{ type: String, default: '' \}/,
    'the hint prop must exist'
  )
  assert.match(
    picker,
    /\{\{ hint \|\| \(allowMultiple/,
    'the hint must win over the browser wording'
  )
  // The browser settings keep their own wording when no hint is sent.
  assert.match(picker, /Select the project folders the browser must be able to read and write\./)
  assert.match(picker, /Select the project folder the browser must use\./)
})

test('BrowserFolderPicker selects one folder in single mode', () => {
  assert.match(picker, /mode: \{ type: String, default: 'multiple' \}/)
  assert.match(picker, /allowMultiple\(\) \{\s*return this\.mode !== 'single'/)
  // Single mode keeps exactly one entry and emits an array on confirm.
  assert.match(picker, /return kept\.slice\(0, 1\)/)
  assert.match(picker, /return this\.allowMultiple \? `Add \$\{total\} folder\(s\)` : 'Select folder'/)
  assert.match(picker, /\$emit\('select', selection\)/)
  assert.match(picker, /selected: \[\.\.\.\(this\.modelValue \|\| \[\]\)\]/)
})
