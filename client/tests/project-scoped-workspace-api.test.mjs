import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// ─────────────────────────────────────────────────────────────────────────────
// PROJECT-SCOPED WORKSPACE API
//
// The PROJECT is the root of the product, so a workspace screen must not know
// that a "company" document exists — and above all it must not be able to name
// one. `API.workspace` is the single surface the panels use: it injects the
// document id resolved from the project context, so a screen has no id to pass
// and no id to guess.
//
// These assertions read the sources because the suite runs without a browser.
// ─────────────────────────────────────────────────────────────────────────────

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

const module = await read('../src/api/modules/workspace.js')
const companies = await read('../src/api/modules/companies.js')
const api = await read('../src/api/api.js')
const store = await read('../src/store/index.js')
const shell = await read('../src/views/CompanyView.vue')

/** Panels that used to hold a company handle. */
const PANELS = [
  'CompanyBusiness',
  'CompanyChatPanel',
  'CompanyFiles',
  'CompanyGoalDialog',
  'CompanySecurity',
  'CompanySettings',
  'CompanyTickets',
  'CompanyWork'
]

test('the workspace surface injects the id resolved from the project context', () => {
  assert.match(module, /export function setWorkspaceScope/)
  assert.match(module, /function requireScope\(method\)/)
  assert.match(
    module,
    /throw new Error\(`workspace\.\$\{method\}: no project workspace is bound`\)/,
    'a call without a bound project fails loudly instead of hitting the API'
  )
  // The id is the first argument of every delegated call, so a panel passes none.
  assert.match(
    module,
    /return \(\.\.\.args\) => requireScope\(name\)\.then\(\(id\) => fn\(id, \.\.\.args\)\)/,
    'the id is injected as the first argument, so a panel passes none'
  )
})

test('the workspace surface is bound to the project context, not to a catalogue', () => {
  assert.match(store, /setWorkspaceScope\(\{/)
  assert.match(store, /resolve: \(\) => storex\.workspace\.companyId/)
  assert.match(store, /ensure: \(\) => storex\.workspace\.ensureLoaded\(\)/)
  assert.match(
    store,
    /import \{ setWorkspaceScope \} from '\.\.\/api\/modules\/workspace'/,
    'the binding is a registration: the API layer never imports the store'
  )
})

test('the installation-level catalogue is not part of a project screen', () => {
  assert.match(module, /const DENIED = new Set\(\['list', 'create', 'onboarding', 'saveOnboarding'\]\)/)
  for (const name of ['list', 'create', 'onboarding', 'saveOnboarding']) {
    assert.ok(
      module.includes(`'${name}'`),
      `${name} must stay a catalogued/installation capability, not a project one`
    )
  }
  // `lookup` was the last bootstrap call a project screen could reach. It is
  // no longer denied on the project surface: both the route and the client
  // method are deleted, so there is nothing left to expose or deny.
  assert.ok(
    !companies.includes('lookup(projectId'),
    'the company lookup is deleted, not merely denied'
  )
  assert.match(
    module,
    /if \(DENIED\.has\(name\)\) return/,
    'denied methods are not exposed on the project surface'
  )
})

test('`API.workspace` is built from the companies module with the id removed', () => {
  assert.match(api, /get workspace\(\)/)
  assert.match(api, /workspaceModule\(API\.companies\)/)
  assert.match(api, /import \{ workspaceModule \} from '\.\/modules\/workspace'/)
})

test('no workspace panel accepts a company id or holds the company API', async () => {
  for (const name of PANELS) {
    const source = await read(`../src/components/company/${name}.vue`)
    assert.doesNotMatch(
      source,
      /companyId: \{ type: String/,
      `${name} must not take a company id prop`
    )
    assert.doesNotMatch(
      source,
      /const api = API\.companies/,
      `${name} must use the project-scoped surface`
    )
    assert.match(
      source,
      /const api = API\.workspace/,
      `${name} addresses the workspace of the active project`
    )
    assert.doesNotMatch(
      source,
      /api\.[a-zA-Z]+\(props\.companyId/,
      `${name} passes no document id to the API`
    )
  }
})

test('the panels whose loaders waited for an id read it from the project context', async () => {
  for (const name of ['CompanyChatPanel', 'CompanyFiles', 'CompanySecurity', 'CompanyTickets']) {
    const source = await read(`../src/components/company/${name}.vue`)
    assert.match(
      source,
      /const workspaceId = computed\(\(\) => \$storex\.workspace\.companyId\)/,
      `${name} resolves the workspace document from the project context`
    )
  }
})

test('the shell renders the workspace instead of resolving a company by slug', () => {
  assert.match(shell, /const activeId = computed\(\(\) => \$storex\.workspace\.companyId\)/)
  assert.match(shell, /const snapshot = computed\(\(\) => \$storex\.workspace\.snapshot\)/)
  assert.match(
    shell,
    /const api = API\.workspace/,
    'the shell uses the project-scoped surface'
  )
  assert.doesNotMatch(
    shell,
    /:company-id="activeId"/,
    'no panel is handed a document id'
  )
  assert.doesNotMatch(
    shell,
    /api\.onboarding\(\)/,
    'a project screen does not consult the installation onboarding state'
  )
  assert.doesNotMatch(
    shell,
    /name: 'company-home'/,
    'section navigation stays inside the project (`/<project>/workspace/company`)'
  )
})

test('section navigation is project-first', () => {
  assert.match(shell, /function workspaceRoute\(sectionId = ''\)/)
  assert.match(shell, /name: 'project-company'/)
  assert.match(
    shell,
    /function activeProjectName\(\)[\s\S]{0,220}\$storex\.workspace\.contextProject\?\.project_name/,
    'the URL project falls back to the context project'
  )
})

test('the workspace document id is the one the context resolved', async () => {
  const workspaceStore = await read('../src/store/workspace.js')
  assert.match(
    workspaceStore,
    /companyId: \(state\) => String\(state\.context\?\.company_id \|\| ''\)/,
    'the id is never composed on the client'
  )
  assert.match(workspaceStore, /snapshot: \(state\) => state\.context\?\.snapshot \|\| null/)
})
