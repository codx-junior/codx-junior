import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// ─────────────────────────────────────────────────────────────────────────────
// CompanyWizard — a plain editor, with no blocking mode at all
//
// The company is optional content of a PROJECT. The wizard once armed itself
// as `mandatory` from `setup_required` served by `/api/companies/onboarding`,
// which locked the owner inside it (no close, no skip, no way past the company
// step) on every installation that had not named a company. That gate is gone,
// and with it the `mandatory` prop: no host passes it any more, so every branch
// that depended on it is removed rather than left unreachable.
//
// The suite reads the source because it runs without a browser.
// ─────────────────────────────────────────────────────────────────────────────

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

const wizardSource = await read('../src/components/company/CompanyWizard.vue')
const companyView = await read('../src/views/CompanyView.vue')

test('the wizard has no blocking mode left', () => {
  assert.doesNotMatch(
    wizardSource,
    /mandatory/,
    'the mandatory prop and every branch it guarded are removed'
  )
  assert.doesNotMatch(
    wizardSource,
    /props\.mandatory \|\|/,
    'mandatory must never be re-introduced by OR-ing it with a server flag'
  )
  assert.doesNotMatch(
    wizardSource,
    /setupRequired/,
    'the wizard keeps no local copy of a server setup flag'
  )
  assert.doesNotMatch(
    wizardSource,
    /setup_required \?\?/,
    'the wizard does not read the setup gate from the onboarding payload'
  )
})

test('the wizard is always dismissible', () => {
  // No guard may stand between the owner and the exit.
  assert.match(
    wizardSource,
    /function close\(\)\s*\{\s*\/\/[^\n]*\n\s*emit\('close'\)/s,
    'closing is unconditional'
  )
  assert.match(
    wizardSource,
    /async function skipWizard\(\)\s*\{\s*saving\.value = true/s,
    'skipping the whole assistant is unconditional'
  )
  // The controls themselves are rendered without a condition.
  assert.match(wizardSource, /aria-label="Close the wizard"/, 'the close control exists')
  assert.match(wizardSource, /@click="skipWizard"/, 'the skip-setup control exists')
  assert.doesNotMatch(
    wizardSource,
    /v-if="!mandatory"/,
    'no control is rendered conditionally on a blocking mode'
  )
  assert.doesNotMatch(
    wizardSource,
    /v-if="mandatory"/,
    'no "required" affordance survives'
  )
})

test('the company step stays the one step the wizard collects', () => {
  assert.match(
    wizardSource,
    /async function skipStep\(\)\s*\{[\s\S]*?if \(current === 'company'\) return/s,
    'the company step is not skippable, every other step is'
  )
})

test('the wizard never claims the workspace is locked', () => {
  assert.doesNotMatch(wizardSource, /stays locked/i, 'the locked-workspace copy is gone')
  assert.doesNotMatch(wizardSource, /company mode/i, 'the retired company-mode copy is gone')
  assert.match(
    wizardSource,
    /Nothing in the workspace waits for it/,
    'the welcome copy states that nothing waits for the wizard'
  )
})

test('no host asks for a blocking wizard any more', () => {
  assert.match(companyView, /<CompanyWizard/, 'the company screen still mounts the wizard')
  assert.doesNotMatch(
    companyView,
    /<CompanyWizard[\s\S]{0,400}?\bmandatory\b/,
    'the company screen does not pass a blocking flag'
  )
})

test('the onboarding payload is still read for the wizard state', () => {
  assert.match(
    wizardSource,
    /const onboarding = await API\.companies\.onboarding\(\)/,
    'the document still resumes where the owner stopped'
  )
  assert.match(
    wizardSource,
    /state\.value = onboarding\?\.state \|\| null/,
    'the stored state is applied'
  )
})

test('the company screen still offers the wizard on demand', () => {
  assert.match(companyView, /function openSetupAssistant\(\)/, 'the editor is reachable')
  assert.match(
    companyView,
    /openSetupAssistant/,
    'the entry point is wired into the company screen'
  )
})
