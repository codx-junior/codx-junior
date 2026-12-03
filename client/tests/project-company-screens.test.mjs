import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// ─────────────────────────────────────────────────────────────────────────────
// THE COMPANY SCREENS ARE RE-HOMED ON THE PROJECT
//
// Phase 5 of the cleanup: the company stops being the root entity. The screens
// (teams, missions, portfolio, spaces, members) survive, but they render and
// edit the **project's own document** — `GET /api/projects/{id}/context`
// publishes its id, and `store/company.js` binds to it. Two properties must hold:
//
//   1. a project URL never resolves through the installation company catalogue,
//   2. the company store reads the project's document, not the catalogue.
//
// The suite reads sources because it runs without a browser or a server.
// ─────────────────────────────────────────────────────────────────────────────

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

const routerSource = await read('../src/router/index.ts')
const companyStore = await read('../src/store/company.js')
const workspaceStore = await read('../src/store/workspace.js')
const appSource = await read('../src/App.vue')
const mainMenu = await read('../src/components/main-menu/MainMenuItems.vue')
const apiSource = await read('../src/api/api.js')

test('the company screens are mounted inside the project workspace', () => {
  assert.match(
    routerSource,
    /path: '\/company\/:section\?'/,
    'teams/missions/portfolio are project-relative screens'
  )
  assert.match(
    routerSource,
    /name: 'project-company'/,
    'the re-homed screen has its own route name'
  )
  assert.match(
    routerSource,
    /path: `\/:projectName\/workspace\$\{route\.path\}`/,
    'PROJECT_ROUTES are prefixed with the project, so /<project>/workspace/company'
  )
})

test('a project URL is resolved before any company catalogue', () => {
  const projectLookup = routerSource.indexOf(
    'const project = ($storex.projects.allProjects || []).find'
  )
  const catalogLookup = routerSource.indexOf('$storex.company.ensureLoaded()')
  assert.ok(projectLookup > -1, 'the guard resolves the project')
  assert.ok(catalogLookup > -1, 'the legacy company lookup still exists as a fallback')
  assert.ok(
    projectLookup < catalogLookup,
    'the project is resolved first: a legacy company slug is only a fallback'
  )
})

test('the legacy company section URLs land on the re-homed screen', () => {
  assert.match(
    routerSource,
    /if \(COMPANY_SECTIONS\.includes\(tail\.split\('\/'\)\[0\]\)\) \{\s+tail = `company\/\$\{tail\}`/,
    '/<project>/teams and /<project>/missions become the company section'
  )
})

test('entering the re-homed screen binds the company store to the project', () => {
  assert.match(
    routerSource,
    /if \(to\.name === 'project-company'\) \{\s+await \$storex\s+\.company\.bindToProject\(\{ projectId: project\.project_id \}\)/,
    'the guard binds the project document before the screen renders'
  )
})

test('the company store reads the project document, not the catalogue', () => {
  assert.match(
    companyStore,
    /async bindToProject/,
    'the store can bind itself to a project'
  )
  assert.match(
    companyStore,
    /const companyId = String\(\$storex\.workspace\?\.companyId \|\| ''\)/,
    'the document id comes from the project context'
  )
  assert.match(
    companyStore,
    /mutations\.setCompanies\(state, \[/,
    'the store publishes a single project document'
  )
  assert.match(
    workspaceStore,
    /companyId: \(state\) => String\(state\.context\?\.company_id \|\| ''\)/,
    'the workspace store is the source of the document id'
  )
  // A project context short-circuits the catalogue read.
  const ensureLoaded = companyStore.slice(
    companyStore.indexOf('async ensureLoaded'),
    companyStore.indexOf('async loadCompanies')
  )
  assert.match(
    ensureLoaded,
    /await \$storex\.company\.bindToProject\(\)/,
    'ensureLoaded binds to the project before touching the catalogue'
  )
  assert.ok(
    ensureLoaded.indexOf('bindToProject') < ensureLoaded.indexOf('loadPromise ='),
    'the project document wins over the catalogue'
  )
})

test('no company catalogue endpoint is used by the project screens', () => {
  assert.match(
    apiSource,
    /context\(projectId, \{ includeContent = true \} = \{\}\)/,
    'the project context is the source of the content'
  )
})

test('the landing never routes to a company dashboard', () => {
  assert.doesNotMatch(
    appSource,
    /name: 'company-home'/,
    'the shell does not send any landing to a company slug'
  )
  assert.match(
    appSource,
    /const target = workspaceTarget\(\)/,
    'the landing resolves the project workspace'
  )
})

test('the launcher opens the project-scoped company screen', () => {
  assert.match(
    mainMenu,
    /name: 'project-company'/,
    'the menu opens /<project>/workspace/company'
  )
  assert.doesNotMatch(
    mainMenu,
    /name: 'company-home'/,
    'the menu no longer opens an installation-wide dashboard'
  )
})
