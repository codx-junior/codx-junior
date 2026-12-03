import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// ─────────────────────────────────────────────────────────────────────────────
// PROJECT-FIRST CONTRACT
//
// The PROJECT is the root of the product: a project that owns linked projects
// behaves like a company did. The company is no longer the entry point, the URL
// root, or the authority over which projects exist — its document survives only
// for the screens that are still being migrated. These assertions read the
// sources (no browser) and pin that contract.
// ─────────────────────────────────────────────────────────────────────────────

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

const routerSource = await read('../src/router/index.ts')
const appSource = await read('../src/App.vue')

test('the application root is the project workspace, not the company shell', () => {
  const rootStart = routerSource.indexOf("path: '/'")
  const block = routerSource.slice(rootStart, routerSource.indexOf('},', rootStart))
  assert.match(block, /name: 'root'/, 'the root route is still called root')
  assert.doesNotMatch(
    block,
    /component: CompanyView/,
    'the company shell is no longer the entry point'
  )
  assert.match(
    block,
    /app: 'projects'/,
    'a fresh install lands on the project picker that adds the first repository'
  )
})

test('project screens are mounted under the project, not under a company', () => {
  assert.match(
    routerSource,
    /path: `\/:projectName\/workspace\$\{route\.path\}`/,
    'every project route is mounted under /:projectName/workspace'
  )
  assert.match(
    routerSource,
    /alias: `\/:companySlug\/workspace\/:projectName\$\{route\.path\}`/,
    'the company-prefixed form stays only as a legacy alias'
  )
})

test('landing on a project does not need a company round-trip', () => {
  const start = routerSource.indexOf('function workspaceTarget()')
  const block = routerSource.slice(start, routerSource.indexOf('\n}', start))
  assert.doesNotMatch(block, /company/, 'the landing target is resolved from projects')
  assert.match(block, /projectName/, 'the target is the project segment')
  assert.doesNotMatch(
    routerSource,
    /companies\.lookup/,
    'a project URL never resolves a company first'
  )
})

test('a project name in the first segment opens its workspace', () => {
  // `/<projectName>` used to bounce to `/` and ask to pick a project again.
  assert.match(
    routerSource,
    /if \(to\.name === 'company-home'\)/,
    'the first segment is resolved by the company-home guard'
  )
  assert.match(
    routerSource,
    /findProject\(slug\)/,
    'a first segment that names a project wins over a company slug'
  )
  assert.match(
    routerSource,
    /\/workspace`, to\.query/,
    'it redirects to the project workspace'
  )
})

test('the router scopes the workspace to the project isolation scope', () => {
  assert.match(
    routerSource,
    /function scopedProjectIds\(\)/,
    'there is one scope helper'
  )
  assert.match(
    routerSource,
    /\$storex\.workspace\?\.visibleProjectIds/,
    'the scope comes from the project context'
  )
  assert.match(
    routerSource,
    /is outside this project's scope/,
    'a project outside the scope is refused'
  )
})

test('the shell lands from the workspace context, not from a company', () => {
  assert.doesNotMatch(
    appSource,
    /companyEnabled\.value && !company\?\.slug/,
    'the shell no longer blocks until a company exists'
  )
  assert.match(
    appSource,
    /\$storex\.workspace\?\.ensureLoaded/,
    'the shell loads the project context'
  )
})
