import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'

// ─────────────────────────────────────────────────────────────────────────────
// PROJECT-SCOPED COMPANY STORE
//
// The company document used to be global: the screens listed every document of
// the installation (`GET /api/companies`) and then asked the dashboard payload
// by id (`GET /api/companies/{id}/snapshot`). Once the document moved into
// `<project>/.codx/company`, that flow became the last cross-project read on the
// client side: a request running in `codx-junior-it` could name any container.
//
// Inside a project there is exactly ONE document — the project's own — and its
// dashboard payload travels with the project context, already scoped by the
// server. These assertions pin that: the catalogue and the snapshot route are
// gone from the project flow, and the only remaining callers are the bootstrap
// screens that genuinely have no project context.
// ─────────────────────────────────────────────────────────────────────────────

const here = dirname(fileURLToPath(import.meta.url))
const storePath = join(here, '..', 'src', 'store', 'company.js')

const source = await readFile(storePath, 'utf8')

/** The body of one store action, from its declaration to the next one. */
function action(name) {
  const start = source.indexOf(`async ${name}({ state }`)
  assert.notEqual(start, -1, `the store declares the '${name}' action`)
  const next = source.indexOf('\n    async ', start + 1)
  return source.slice(start, next === -1 ? source.length : next)
}

test('the snapshot travels with the project context', () => {
  assert.match(
    source,
    /function contextSnapshot\(companyId\)/,
    'the store derives the dashboard payload from the project context'
  )
  assert.match(
    source,
    /return \$storex\.workspace\?\.context\?\.snapshot \|\| null/,
    'the payload is read from the context, not fetched by company id'
  )
})

test('the context snapshot never answers for another document', () => {
  const body = source.slice(
    source.indexOf('function contextSnapshot(companyId)'),
    source.indexOf('export const getters')
  )

  assert.match(
    body,
    /if \(companyId && contextCompanyId !== String\(companyId\)\) return null/,
    'a different company id is refused instead of being answered with the scope payload'
  )
})

test('loading inside a project never reads the installation catalogue', () => {
  const body = action('loadCompanies')

  assert.match(
    body,
    /if \(\$storex\.workspace\?\.projectId\) \{\s*\n\s*await \$storex\.company\.bindToProject\(\)/,
    'the project context short-circuits the catalogue'
  )
  const guard = body.indexOf('$storex.workspace?.projectId')
  const call = body.indexOf('API.companies.list()')
  assert.ok(
    guard !== -1 && (call === -1 || guard < call),
    'the project guard runs before any catalogue request'
  )
})

test('selecting the project document skips the catalogue and the snapshot route', () => {
  const body = action('select')

  assert.match(
    body,
    /if \(!skipList && !\$storex\.workspace\?\.projectId\) \{/,
    'the catalogue is only read when there is no project context'
  )
  assert.match(
    body,
    /const scopedSnapshot = contextSnapshot\(companyId\)/,
    'the project document is rendered from the context payload'
  )
  const scoped = body.indexOf('const scopedSnapshot')
  const remote = body.indexOf('API.companies.snapshot(')
  assert.ok(
    scoped !== -1 && (remote === -1 || scoped < remote),
    'the context payload is preferred over the remote snapshot'
  )
})

test('refreshing inside a project reloads the project context', () => {
  const body = action('refresh')

  assert.match(
    body,
    /if \(\$storex\.workspace\?\.projectId\) \{\s*\n\s*\/\/[^\n]*\n(?:\s*\/\/[^\n]*\n)*\s*await \$storex\.workspace\.refresh\(\)/,
    'the refresh goes through the project context'
  )
})

test('the bootstrap flows still work without a project context', () => {
  const body = action('select')

  assert.match(
    body,
    /const snapshot = await API\.companies\.snapshot\(companyId\)/,
    'a request with no project (login/bootstrap) keeps the company route'
  )
  assert.match(
    source,
    /async loadCompanies\(\{ state \}\) \{\s*\n\s*if \(!\$storex\.api\.user\) return \[\]/,
    'the catalogue still exists for the flows that have no project to isolate against'
  )
})
