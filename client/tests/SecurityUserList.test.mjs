/**
 * Users screen — one question per tab.
 *
 *   node --test tests/SecurityUserList.test.mjs
 *
 * The screen used to render the role editor (49 feature switches) on top of the
 * people list, so the list started below the fold and nobody could tell which
 * of the two things they were editing. The tabs are the fix and they are easy to
 * break with a refactor: a `v-if` dropped from `RoleProfiles` puts the editor
 * back on top of the people.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const source = readFileSync(join(ROOT, 'src/components/security/SecurityUserList.vue'), 'utf8')

test('people is the tab that opens first', () => {
  assert.match(source, /activeTab: 'people'/, 'the people list is the default view')
  assert.match(source, /:class="activeTab === 'people' && 'tab-active'"/)
  assert.match(source, /:class="activeTab === 'roles' && 'tab-active'"/)
})

test('the role editor only renders in its own tab', () => {
  assert.match(source, /<RoleProfiles v-if="activeTab === 'roles'" \/>/)
  assert.equal(
    source.includes('<RoleProfiles />'),
    false,
    'an unconditional mount puts the editor above the people again'
  )
})

test('the people list and its counters stay together on their tab', () => {
  const peopleBlocks = source.match(/v-if="activeTab === 'people'"/g) || []
  assert.equal(peopleBlocks.length, 3, 'the header action, the stats and the cards are all gated by the people tab')
})

test('each tab says what it is for in plain words', () => {
  assert.match(source, />\s*People\s*</)
  assert.match(source, /Roles &amp; permissions/)
  assert.match(source, /People of this workspace, and what each role is allowed to use\./)
})

test('the header action belongs to the people tab only', () => {
  assert.match(source, /v-if="activeTab === 'people'" class="btn btn-primary btn-sm gap-1" @click="addNewUser"/)
  assert.match(source, /New person/, 'the button names the thing it creates')
})

test('the tabs are addressable by automation', () => {
  assert.match(source, /data-ui="users-people-tab"/)
  assert.match(source, /data-ui="users-roles-tab"/)
})

test('the screen carries no corrupted tailwind class', () => {
  assert.equal(source.includes('text-base-content-ERROR'), false)
})
