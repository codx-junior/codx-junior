/**
 * One person's settings — the role picker.
 *
 *   node --test tests/UserSecuritySettings.test.mjs
 *
 * The picker offered four hardcoded ids (`admin`, `company_admin`, `manager`,
 * `user`), which drifted from the catalogue the API enforces: a role created in
 * *Roles & permissions* could not be assigned, and `external_collaborator` was
 * missing from the list. It now reads the catalogue and falls back to the five
 * shipped roles when the request fails, and it explains the chosen role.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const source = readFileSync(join(ROOT, 'src/components/security/UserSecuritySettings.vue'), 'utf8')

test('the options come from the role catalogue', () => {
  assert.match(source, /v-for="option in roleOptions"/)
  assert.match(source, /userRolesModule\(this\.\$api\)\.catalog\(\)/, 'it reads the same catalogue the API applies')
})

test('the role list is not hardcoded any more', () => {
  // The project-permission select keeps its own `admin` / `user` options: that
  // is a different concept and it is out of scope here.
  const roleSelect = source.match(/data-ui="user-role-select"[\s\S]*?<\/select>/)[0]
  assert.match(roleSelect, /v-for="option in roleOptions"/)
  assert.equal(roleSelect.includes('<option value='), false, 'the role list comes from the catalogue')
  for (const legacy of ['>company admin</option>', '>company manager</option>']) {
    assert.equal(source.includes(legacy), false, `${legacy} is a drift risk`)
  }
})

test('the five shipped roles are the fallback when the catalogue is unreachable', () => {
  for (const id of ['admin', 'company_admin', 'manager', 'user', 'external_collaborator']) {
    assert.match(source, new RegExp(`id: '${id}'`), `${id} must stay selectable offline`)
  }
  assert.match(source, /source = this\.roles\.length \? this\.roles : FALLBACK_ROLES/)
})

test('a role the catalogue does not know is still shown, not silently dropped', () => {
  assert.match(source, /if \(current && !options\.some\(\(option\) => option\.id === current\)\)/)
})

test('the label asks the question the administrator has', () => {
  assert.match(source, /What can this person do\?/)
  assert.match(source, /selectedRole\.description/, 'the chosen role is explained under the select')
  assert.match(source, /What each role allows is set in/)
})
