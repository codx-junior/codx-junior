import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// ─────────────────────────────────────────────────────────────────────────────
// FIRST-RUN GATE CONTRACT (project-rooted)
//
// The PROJECT is the root of the product, so the only first-run requirement is
// a project. A company is optional content: the shell must never be replaced by
// the company wizard, and the gate reads the project count instead of the
// company onboarding state. These assertions read the sources (this suite runs
// without a browser), so they guard the wiring a refactor could restore.
// ─────────────────────────────────────────────────────────────────────────────

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

const appSource = await read('../src/App.vue')

test('the company wizard never replaces the app shell', () => {
  assert.doesNotMatch(
    appSource,
    /<CompanyWizard/,
    'the shell must not render the company wizard as a gate'
  )
  assert.doesNotMatch(
    appSource,
    /companies\.onboarding\(\)/,
    'the first-run gate must not read the company onboarding state'
  )
  assert.doesNotMatch(
    appSource,
    /setupRequired/,
    'no company setup flag may drive the shell any more'
  )
})

test('a project is the only hard requirement before the shell renders', () => {
  assert.match(
    appSource,
    /const projects = await API\.projects\.list\(false\)/,
    'the gate counts projects'
  )
  assert.match(
    appSource,
    /workspaceSetupRequired\.value = !\(Array\.isArray\(projects\) && projects\.length > 0\)/,
    'no project means the workspace wizard, whatever the company document says'
  )
  assert.match(
    appSource,
    /<WorkspaceWizard\s+:open="true"\s+mandatory/s,
    'the workspace wizard is the surviving gate'
  )
})

test('a failing project read falls to the guided flow instead of locking', () => {
  assert.match(
    appSource,
    /catch \(ex\) \{\s+\/\/ Fail toward the guided flow: the wizard can retry and explain\.\s+workspaceSetupRequired\.value = true/s,
    'an unreadable catalogue must not hold the product shut'
  )
})
