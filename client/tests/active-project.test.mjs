import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import {
  activeProjectKey,
  resolveActiveProject
} from '../src/utils/activeProject.js'
import {
  companyActiveProjectKey,
  resolveCompanyActiveProject
} from '../src/utils/companyActiveProject.js'

// ─────────────────────────────────────────────────────────────────────────────
// ACTIVE PROJECT ↔ PROJECT SCOPE
//
// The PROJECT is the root of the product, so the active-project memory is keyed
// by the workspace instead of by a company id. A cold load restores the project
// the user left; a project outside the scope is never restored.
// ─────────────────────────────────────────────────────────────────────────────

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

const projects = [
  { project_id: 'a-1', project_name: 'a-one' },
  { project_id: 'a-2', project_name: 'codx-junior' },
  { project_id: 'b-1', project_name: 'b-one' },
  { project_id: 'b-child', project_name: 'b-child' }
]

test('the project memory is one workspace key', () => {
  assert.equal(activeProjectKey(), 'codx.workspace.project')
})

test('the deprecated company helper returns the workspace key', () => {
  // Company id is accepted and ignored: there is one scope now.
  assert.equal(companyActiveProjectKey('company-a'), activeProjectKey())
  assert.equal(companyActiveProjectKey(''), activeProjectKey())
})

test('a project inside the scope is kept without a reload', () => {
  const result = resolveActiveProject(projects, {
    activeProjectId: 'a-1',
    scopeProjectIds: ['a-1', 'a-2']
  })
  assert.equal(result.project.project_id, 'a-1')
  assert.equal(result.changed, false)
  assert.equal(result.valid, true)
})

test('a project outside the scope is replaced by the remembered project', () => {
  const result = resolveActiveProject(projects, {
    activeProjectId: 'b-1',
    scopeProjectIds: ['a-1', 'a-2'],
    rememberedProjectId: 'a-2',
    lastProjectId: 'b-1'
  })
  assert.equal(result.project.project_id, 'a-2')
  assert.equal(result.changed, true)
})

test('the installation last project is ignored when it is out of scope', () => {
  const result = resolveActiveProject(projects, {
    activeProjectId: 'b-1',
    scopeProjectIds: ['a-1', 'a-2'],
    lastProjectId: 'b-1'
  })
  assert.equal(result.project.project_id, 'a-2', 'falls back to the default project')
  assert.equal(result.changed, true)
})

test('a cold restore prefers the project memory over the server active project', () => {
  const result = resolveActiveProject(projects, {
    activeProjectId: 'a-1',
    scopeProjectIds: ['a-1', 'a-2'],
    rememberedProjectId: 'a-2',
    preferRemembered: true
  })
  assert.equal(result.project.project_id, 'a-2')
  assert.equal(result.changed, true)
})

test('the scope root is preferred over an arbitrary scope project', () => {
  const result = resolveActiveProject(projects, {
    activeProjectId: '',
    scopeProjectIds: ['b-1', 'a-1'],
    rootProjectId: 'a-1'
  })
  assert.equal(result.project.project_id, 'a-1')
})

test('a child project is valid when the scope contains it', () => {
  const result = resolveActiveProject(projects, {
    activeProjectId: 'b-child',
    scopeProjectIds: ['b-1', 'b-child']
  })
  assert.equal(result.project.project_id, 'b-child')
  assert.equal(result.changed, false)
})

test('an empty scope clears the active project', () => {
  const result = resolveActiveProject(projects, {
    activeProjectId: 'a-1',
    scopeProjectIds: []
  })
  assert.equal(result.project, null)
  assert.equal(result.changed, true)
  assert.equal(result.valid, false)
})

test('the company-era adapter keeps working for the screens being migrated', () => {
  const result = resolveCompanyActiveProject(projects, {
    activeProjectId: 'b-1',
    visibleProjectIds: ['a-1', 'a-2'],
    linkedProjectIds: ['a-1', 'a-2'],
    rememberedProjectId: 'a-2'
  })
  assert.equal(result.project.project_id, 'a-2')
})

test('the project store remembers the project with the workspace key', async () => {
  const store = await read('../src/store/project.js')
  assert.match(store, /activeProjectKey/)
  assert.match(store, /resolveActiveProject/)
  assert.match(store, /clearActiveProject/)
  assert.match(
    store,
    /\$storex\.workspace\?\.select/,
    'activating a project loads its context'
  )
})

test('the workspace store owns the scope, the company store only mirrors it', async () => {
  const workspace = await read('../src/store/workspace.js')
  assert.match(workspace, /scope_project_ids/)
  assert.match(workspace, /projects\/\$\{encodeURIComponent\(projectId\)\}\/context|\$\{projectId\}\/context|API\.projects\.context/)
  const company = await read('../src/store/company.js')
  assert.match(
    company,
    /scopedByProject\(\)/,
    'the company facade defers to the project scope'
  )
})

test('the shell roots itself in the project, not in a company switch', async () => {
  const shell = await read('../src/views/CompanyView.vue')
  // The project is the root: the shell loads the project context and binds the
  // workspace document to it. There is no company catalogue to reconcile the
  // active project against any more.
  assert.match(shell, /\$storex\.workspace\.ensureLoaded\(\)/)
  assert.match(shell, /\$storex\.company\.bindToProject\(\)/)
  assert.doesNotMatch(
    shell,
    /reconcileActiveCompanyProject/,
    'company-era reconciliation is gone: the context IS the scope'
  )
})
