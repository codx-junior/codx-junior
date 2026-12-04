import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// ─────────────────────────────────────────────────────────────────────────────
// CREATE SANDBOX — THE LAST STEP ALWAYS ANSWERS, AND IT ALWAYS LEAVES A MACHINE
//
// Reported twice:
//
//   1. the wizard walked the user to the notes step, "Create sandbox" was
//      pressed and nothing happened — `create()` opened with
//      `if (!company.value) return`, a silent no-op that fired whenever the
//      company catalogue was empty;
//   2. after that was fixed the space was created and CoWorking showed nothing
//      running: the custom branch only scaffolded an image definition (nothing
//      is built by `createCoworkingImage`) and never started a machine.
//
// The contract these assertions protect:
//
//   1. `create()` never bails out silently — a missing company is resolved
//      again on the button the user pressed and, when it cannot be, it becomes
//      an error the step shows;
//   2. the coworking space is created on the resolved company;
//   3. a sandbox always ends with a machine to open, whichever branch ran.
// ─────────────────────────────────────────────────────────────────────────────

const read = path => readFile(new URL(path, import.meta.url), 'utf8')
const squash = text => text.replace(/\s+/g, ' ')

const wizard = await read('../src/components/setup/SandboxWizard.vue')

/** The body of one function of the SFC script, from its signature to the `\n}`. */
function functionBody(source, signature) {
  const start = source.indexOf(signature)
  assert.notEqual(start, -1, `${signature} is missing from the wizard`)
  const end = source.indexOf('\n}\n', start)
  assert.notEqual(end, -1, `${signature} has no closing brace`)
  return source.slice(start, end)
}

test('create() never returns silently on a missing company', () => {
  const create = functionBody(wizard, 'async function create()')

  assert.doesNotMatch(
    create,
    /if \(!company\.value\) return/,
    'a silent return is what made the button look dead'
  )
})

test('create() resolves the company on the click, not only on load', () => {
  const create = functionBody(wizard, 'async function create()')

  assert.match(create, /const target = company\.value \|\| await resolveCompany\(\)/)
  assert.match(create, /API\.companies\.createSpace\(target\.id/)
})

test('a missing company is an error with a next step, not a dead button', () => {
  assert.match(wizard, /async function resolveCompany\(\)/)
  assert.match(wizard, /throw new Error\(/)
  assert.match(squash(wizard), /No company workspace is available for/)
})

test('a failing company read does not cancel the wizard steps', () => {
  const load = functionBody(wizard, 'async function load()')

  // The catalog is loaded whatever the company answer is, so "Suggest an image"
  // still works and the last step can report the real problem.
  assert.match(load, /API\.computers\.imageCatalog/)
  assert.match(load, /const current = await resolveCompany\(\)/)
  assert.doesNotMatch(
    load,
    /No company workspace is available for this installation/,
    'the old load() aborted the whole wizard with this message and a bare return'
  )
})

test('the sandbox always ends with a machine to open', () => {
  const create = functionBody(wizard, 'async function create()')

  assert.match(
    create,
    /if \(needsCustom\.value \|\| !selected\.value\)/,
    'with no image picked the project image is scaffolded instead of an empty space'
  )
  assert.match(create, /API\.computers\.createCoworkingImage\(/)
  assert.match(create, /\$storex\.browsers\.createSession\(/)
})

test('the scaffolded-image branch still starts a machine', () => {
  const create = functionBody(wizard, 'async function create()')
  const scaffold = create.slice(create.indexOf('API.computers.createCoworkingImage('))

  // `createCoworkingImage` only writes the definition folder: nothing is built,
  // so a space that stopped there had no machine ("the sandbox exists but in
  // CoWorking I see nothing running"). The default desktop starts instead.
  assert.match(scaffold, /\$storex\.browsers\.createSession\(/)
  assert.match(scaffold, /image: FALLBACK_DESKTOP_IMAGE/)
  assert.match(
    wizard,
    /const FALLBACK_DESKTOP_IMAGE = 'lscr\.io\/linuxserver\/webtop:debian-kde'/
  )
})

test('the button reports the work it is doing', () => {
  assert.match(squash(wizard), /:disabled="creating" @click="create"/)
  assert.match(wizard, /v-if="creating" class="loading loading-spinner loading-xs"/)
})
