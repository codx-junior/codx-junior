/**
 * Settings assistant panel: the field help of a proposal (no DOM).
 *
 * The panel lists the changes waiting for approval. The API knows the settings
 * MODEL (`GET /api/settings-assistant/schema`: type, default, meaning and the
 * API file:line of every field), so each proposed entry must show the help of
 * the field it touches instead of a bare dotted path.
 *
 * `ai_models.tool_timeout_seconds` is nested: the help has to be resolved
 * through `fields[].fields[]`, not by looking the whole path up as one name.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const panel = readFileSync(join(ROOT, 'src/components/settings/SettingsAssistant.vue'), 'utf8')

test('the panel loads the field documentation with the same scope it edits', () => {
  assert.match(
    panel,
    /\/api\/settings-assistant\/schema\?scope=\$\{this\.scope\}/,
    'the schema is requested for the panel scope'
  )
  assert.match(
    panel,
    /async onOpen\(\) {[\s\S]*await this\.loadSchema\(\)[\s\S]*await this\.loadChanges\(\)/,
    'the documentation is loaded before the proposals are shown'
  )
})

test('a missing schema never blocks the panel', () => {
  assert.match(
    panel,
    /catch \(error\) {\s*this\.schema = null\s*}/,
    'a failed schema request leaves the null help and keeps the panel usable'
  )
})

test('the nested help walks fields[] down the dotted path', () => {
  assert.match(panel, /let entries = fields/, 'the walk starts at the top level')
  assert.match(
    panel,
    /entries = found\.fields \|\| \[\]/,
    'a nested model continues the walk in its own fields'
  )
  assert.match(
    panel,
    /if \(!found\) return ''/,
    'an unknown field has no help'
  )
  assert.match(
    panel,
    /\[found\?\.type, found\?\.description\]\.filter\(Boolean\)\.join\(' · '\)/,
    'the help is the type plus the meaning of the field'
  )
})

test('every proposed entry renders its field help', () => {
  assert.match(
    panel,
    /v-for="entry in change\.entries"[\s\S]*v-if="fieldHelp\(entry\.path\)"[\s\S]*{{ fieldHelp\(entry\.path\) }}/,
    'the entry shows the documentation of the field it changes'
  )
})
