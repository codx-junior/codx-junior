/**
 * Roles & permissions — the plain-language layer of the security screen.
 *
 *   node --test tests/roleProfiles.test.mjs
 *
 * The screen translates a technical role document (49 feature flags, wildcard
 * tool patterns) into four readable groups and four tool presets. Two failures
 * would be invisible in the UI and expensive in production, so they are
 * asserted here:
 *
 * 1. **A lost feature** — a catalog feature that no group renders would stay off
 *    for an allowlist role: saving the screen would silently revoke it.
 * 2. **A preset that does not round-trip** — the presets are only sugar over
 *    `mode/allow/deny`; if a preset cannot be recognised after a save, an
 *    administrator sees "custom rules" and stops trusting the screen.
 */
import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import test from 'node:test'

import {
  FEATURES,
  FEATURE_GROUPS,
  TOOL_PRESETS,
  accessHeadline,
  catalogFeatures,
  featureEnabled,
  groupFeatures,
  groupLabels,
  roleSummaryLines,
  slugify,
  toolPresetOf,
  toolsForPreset
} from '../src/utils/roleProfiles.js'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')

/** The shipped manifest, read from the API project (skipped outside the repo). */
const MANIFEST_PATH = join(ROOT, '..', 'api', 'codx', 'junior', 'features.json')
const manifest = existsSync(MANIFEST_PATH)
  ? JSON.parse(readFileSync(MANIFEST_PATH, 'utf8'))
  : null

/** The catalog payload shape `GET /api/user-roles` returns. */
const areas = () => [
  {
    area: 'Talk',
    features: [
      { id: 'chats', name: 'Chat with the agent' },
      { id: 'teams', name: 'Teams & messenger' },
      { id: 'meetings', name: 'Company meetings' },
      { id: 'calendar', name: 'Calendar & scheduling' }
    ]
  },
  {
    area: 'Work',
    features: [
      { id: 'projects', name: 'Project import & switching' },
      { id: 'knowledge', name: 'Knowledge (RAG) index' }
    ]
  },
  {
    area: 'Platform',
    features: [
      { id: 'mobile', name: 'Mobile shell' },
      { id: 'brand-new-feature', name: 'A feature nobody mapped yet' }
    ]
  }
]

const externalCollaborator = () => ({
  id: 'external_collaborator',
  name: 'External collaborator',
  features: { mode: 'allowlist', allow: ['chats', 'teams', 'meetings', 'calendar', 'knowledge'], deny: [] },
  tools: { mode: 'allowlist', allow: ['channel_summary', 'project_read_file'], deny: ['run_command'] },
  chat: {
    blocked_profiles: ['software_developer'],
    prompt_injection_guard: true,
    allow_delegation: false,
    allow_autonomy: false
  },
  limits: { max_tokens_per_day: 50000, max_profiles: 1 }
})

const administrator = () => ({
  id: 'admin',
  name: 'Administrator',
  features: { mode: 'all', allow: [], deny: [] },
  tools: { mode: 'all', allow: [], deny: [] },
  chat: { blocked_profiles: [], prompt_injection_guard: false, allow_delegation: true, allow_autonomy: true },
  limits: { max_tokens_per_day: null, max_profiles: null }
})

// ---------------------------------------------------------------------------
// Nothing is lost
// ---------------------------------------------------------------------------

test('every catalog feature is rendered in exactly one group', () => {
  const groups = groupFeatures(areas(), externalCollaborator())
  const rendered = groups.flatMap((group) => group.features.map((feature) => feature.id))
  assert.equal(rendered.length, catalogFeatures(areas()).length, 'a feature is duplicated or dropped')
  assert.equal(new Set(rendered).size, rendered.length, 'a feature appears twice')
})

test('a feature added later falls back to the technical group instead of vanishing', () => {
  const groups = groupFeatures(areas(), externalCollaborator())
  const technical = groups.find((group) => group.id === 'technical')
  const unknown = technical.features.find((feature) => feature.id === 'brand-new-feature')
  assert.ok(unknown, 'an unmapped id must still be rendered')
  assert.equal(unknown.label, 'A feature nobody mapped yet', 'the manifest name is the fallback label')
  assert.equal(technical.advanced, true, 'the technical group is folded away, not shown first')
})

test('every feature shipped in the manifest has a human label and a real group', (t) => {
  if (!manifest) {
    t.skip('features.json not available (client package used standalone)')
    return
  }
  const groupIds = new Set(FEATURE_GROUPS.map((group) => group.id))
  const missing = []
  for (const feature of manifest.features) {
    const meta = FEATURES[feature.id]
    if (!meta) missing.push(`${feature.id} (no friendly label)`)
    else if (!groupIds.has(meta.group)) missing.push(`${feature.id} (unknown group ${meta.group})`)
    else if (!meta.hint) missing.push(`${feature.id} (no explanation)`)
  }
  assert.deepEqual(missing, [], 'every shipped feature is described for a non-technical administrator')
})

test('the friendly map only names groups that exist and never keeps an orphan entry', () => {
  const groupIds = new Set(FEATURE_GROUPS.map((group) => group.id))
  for (const [id, meta] of Object.entries(FEATURES)) {
    assert.ok(groupIds.has(meta.group), `${id} points at the unknown group ${meta.group}`)
    assert.ok(meta.label && meta.hint, `${id} needs a label and a hint`)
  }
  if (!manifest) return
  const shipped = new Set(manifest.features.map((feature) => feature.id))
  const orphans = Object.keys(FEATURES).filter((id) => !shipped.has(id))
  assert.deepEqual(orphans, [], 'a renamed feature left a dead entry in the friendly map')
})

// ---------------------------------------------------------------------------
// The role document is read, not rewritten
// ---------------------------------------------------------------------------

test('the three feature modes are read the way the API applies them', () => {
  const restricted = externalCollaborator()
  assert.equal(featureEnabled(restricted, 'chats'), true)
  assert.equal(featureEnabled(restricted, 'projects'), false)

  const everything = administrator()
  assert.equal(featureEnabled(everything, 'projects'), true)
  assert.equal(featureEnabled(everything, 'anything-added-later'), true)

  const everythingButInfra = {
    ...administrator(),
    features: { mode: 'all', allow: [], deny: ['infra'] }
  }
  assert.equal(featureEnabled(everythingButInfra, 'infra'), false, 'deny always wins')
  assert.equal(featureEnabled(everythingButInfra, 'projects'), true)
})

test('turning a group on and off produces the allow list the screen would save', () => {
  const role = externalCollaborator()
  const groups = groupFeatures(areas(), role)
  const talk = groups.find((group) => group.id === 'collaboration')
  assert.equal(talk.granted, 4, 'the four collaboration features are on')
  assert.deepEqual(groupLabels(role, areas()), ['Talk & meet', 'Work & files'], 'the card lists only what is granted')
})

test('the headline explains the role in one short phrase', () => {
  assert.equal(accessHeadline(administrator(), areas()), 'Every feature')
  assert.equal(accessHeadline(externalCollaborator(), areas()), '5 of 8 features')
  assert.equal(
    accessHeadline({ features: { mode: 'allowlist', allow: [], deny: [] } }, areas()),
    'No features'
  )
  assert.equal(
    accessHeadline({ features: { mode: 'all', allow: [], deny: ['infra', 'logs'] } }, areas()),
    'Everything except 2'
  )
})

// ---------------------------------------------------------------------------
// Tool presets: sugar that survives a save
// ---------------------------------------------------------------------------

test('each preset is recognised after being written to the role', () => {
  for (const preset of TOOL_PRESETS) {
    const role = { tools: toolsForPreset(preset.id) }
    assert.equal(toolPresetOf(role), preset.id, `${preset.id} does not round-trip`)
  }
})

test('the preselected recommendation is the careful policy', () => {
  const recommended = TOOL_PRESETS.find((preset) => preset.recommended)
  assert.equal(recommended.id, 'careful')
  assert.equal(recommended.tools.mode, 'all')
  assert.ok(recommended.tools.deny.includes('run_command'), 'a shell must never be the default')
  assert.ok(recommended.tools.deny.includes('docker_*'), 'containers are not part of a default grant')
})

test('a hand written policy is reported as custom instead of being snapped to a preset', () => {
  assert.equal(toolPresetOf({ tools: externalCollaborator().tools }), 'custom')
  assert.equal(toolPresetOf({ tools: { mode: 'all', allow: [], deny: ['something'] } }), 'custom')
  assert.equal(toolPresetOf({}), 'full', 'the API default of a role without a tool policy is every tool')
})

test('a preset copy can be edited without mutating the shipped definition', () => {
  const tools = toolsForPreset('readonly')
  tools.allow.push('run_command')
  assert.equal(toolsForPreset('readonly').allow.includes('run_command'), false)
})

// ---------------------------------------------------------------------------
// One sentence per role
// ---------------------------------------------------------------------------

test('a guest role reads like a sentence, not like a policy document', () => {
  const lines = roleSummaryLines(externalCollaborator(), areas())
  assert.match(lines[0], /^Can use Talk & meet/)
  assert.ok(lines.some((line) => /never runs commands|changes anything|custom tool rules/.test(line)))
  assert.ok(
    lines.some((line) => /[Hh]idden instructions/.test(line)),
    'the prompt-injection guard is explained in plain words'
  )
  assert.ok(lines.some((line) => /50,000 tokens per person/.test(line)))
  assert.ok(lines.some((line) => /unattended/.test(line)))
  for (const line of lines) {
    assert.equal(/allowlist|deny|mode|wildcard/i.test(line), false, `"${line}" leaks engine jargon`)
  }
})

test('the administrator summary says it opens everything and has no cap', () => {
  const lines = roleSummaryLines(administrator(), areas())
  assert.deepEqual(lines, [
    'Can use every part of the app.',
    'The assistant can do everything this person can do.',
    'No daily limit.'
  ])
})

test('a role that opens everything except a few parts names them', () => {
  const lines = roleSummaryLines({ features: { mode: 'all', allow: [], deny: ['infra', 'logs'] } }, areas())
  assert.equal(lines[0], 'Can use every part of the app except Infrastructure and Logs & monitoring.')
})

test('a role with no feature cannot be described as having some', () => {
  const lines = roleSummaryLines({ features: { mode: 'allowlist', allow: [], deny: [] } }, areas())
  assert.equal(lines[0], 'Cannot open any part of the app.')
})

// ---------------------------------------------------------------------------
// Identity
// ---------------------------------------------------------------------------

test('the id is derived from the name and is always a valid role id', () => {
  const cases = [
    ['External collaborator', 'external_collaborator'],
    ['Visitante externo', 'visitante_externo'],
    ['  QA / Reviewer  ', 'qa_reviewer'],
    ['A'.repeat(80), 'a'.repeat(64)]
  ]
  for (const [name, expected] of cases) {
    const id = slugify(name)
    assert.equal(id, expected)
    assert.match(id, /^[a-z0-9_-]{1,64}$/, `${name} produces an id the API would reject`)
  }
})

// ---------------------------------------------------------------------------
// The screen itself
// ---------------------------------------------------------------------------

test('the roles screen uses the shared plain-language layer', () => {
  const source = read('src/components/security/RoleProfiles.vue')
  assert.match(source, /from '@\/utils\/roleProfiles'/, 'the screen reuses the tested helpers')
  assert.match(source, /toolPresets/, 'the tool policy is chosen through presets')
  assert.match(source, /At a glance/, 'a role is summarised before it is edited')
  assert.match(source, /data-ui="role-save"/, 'the save action is addressable by automation')
  assert.equal(
    /textarea[^>]*allowTools|v-model="allowTools"/.test(source),
    false,
    'the raw comma separated textareas are gone from the main flow'
  )
})

test('people and permissions live in separate tabs', () => {
  const source = read('src/components/security/SecurityUserList.vue')
  assert.match(source, /<RoleProfiles v-if="activeTab === 'roles'" \/>/, 'roles render in their own tab')
  assert.match(source, /v-if="activeTab === 'people'" class="grid grid-cols-3/, 'people keep the summary')
  assert.equal(
    source.includes('RoleProfiles />'),
    false,
    'roles are no longer mounted above the people list'
  )
})

test('the account screen offers the catalogue instead of four hardcoded roles', () => {
  const source = read('src/components/security/UserSecuritySettings.vue')
  assert.match(source, /v-for="option in roleOptions"/)
  assert.match(source, /What can this person do\?/, 'the label asks the real question')
  assert.equal(
    source.includes('<option value="company_admin">company admin</option>'),
    false,
    'the hardcoded list is gone'
  )
})

test('the touched screens do not carry the broken tailwind class', () => {
  for (const path of [
    'src/components/security/SecurityUserList.vue',
    'src/components/security/UserSecuritySettings.vue',
    'src/components/security/RoleProfiles.vue'
  ]) {
    assert.equal(read(path).includes('text-base-content-ERROR'), false, `${path} keeps a corrupted class`)
  }
})
