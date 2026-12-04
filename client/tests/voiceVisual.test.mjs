/**
 * Visual routing of the voice call (`src/utils/voice/visual.js`).
 *
 * The contract: a request that is inherently visual (a deck, a prototype, a
 * board/status, a flow) is answered by `Slides`, `Mockups` or `Canvas` so the
 * artifact arrives as a message; everything else keeps the call's profile. An
 * explicit visual request wins over a pinned role, an implicit one never
 * replaces it, and nothing is routed when the profile does not exist in the
 * project (the server would fail the turn).
 *
 *   node tests/voiceVisual.test.mjs
 */
import assert from 'node:assert/strict'
import {
  availableProfileNames,
  canRouteProfile,
  isVisualProfile,
  knownProfile,
  requestProfileFor,
  turnProfileFor,
  visualIntent,
  visualRoute
} from '../src/utils/voice/visual.js'

const PROJECT = ['codx-junior', 'Slides', 'Mockups', 'Canvas', 'software_developer']

let failed = 0

async function test(name, fn) {
  try {
    await fn()
    console.log(`ok - ${name}`)
  } catch (err) {
    failed++
    console.error(`not ok - ${name}`)
    console.error(`  ${err.message}`)
  }
}

await test('a deck request is a Slides intent', () => {
  const intent = visualIntent('Can you build me a deck of the roadmap?')
  assert.equal(intent.profile, 'Slides')
  assert.equal(intent.kind, 'slides')
  assert.equal(intent.confidence, 'explicit')
  // Spanish, with accents, hits the same rule.
  assert.equal(visualIntent('prepárame una presentación del roadmap').profile, 'Slides')
  assert.equal(visualIntent('necesito diapositivas').profile, 'Slides')
})

await test('a prototype request is a Mockups intent', () => {
  assert.equal(visualIntent('make a mockup of the settings page').profile, 'Mockups')
  assert.equal(visualIntent('quiero un prototipo funcional').profile, 'Mockups')
  assert.equal(visualIntent('draw a wireframe for the login').profile, 'Mockups')
})

await test('a scene request is a Canvas intent', () => {
  assert.equal(visualIntent('open a canvas and sketch the flow').profile, 'Canvas')
  assert.equal(visualIntent('dibújame el flujo de alta').profile, 'Canvas')
  assert.equal(visualIntent('show me a diagram of the services').profile, 'Canvas')
})

await test('board and sprint status are inherently visual', () => {
  const status = visualIntent('what is the status of the tasks?')
  assert.equal(status.profile, 'Canvas')
  assert.equal(status.kind, 'board')
  assert.equal(status.confidence, 'implicit')
  assert.equal(visualIntent('cómo va el sprint').profile, 'Canvas')
  assert.equal(visualIntent('show me the burndown').profile, 'Canvas')
})

await test('ordinary conversation does not become a scene', () => {
  assert.equal(visualIntent('what time is it?'), null)
  assert.equal(visualIntent('rename the project to platform'), null)
  // "board" inside another word is not a board.
  assert.equal(visualIntent('buy a keyboard'), null)
  assert.equal(visualIntent(''), null)
  assert.equal(visualIntent(null), null)
})

await test('a visual answer is routed only when the profile exists', () => {
  assert.equal(canRouteProfile('Canvas', PROJECT), true)
  assert.equal(canRouteProfile('@Canvas', PROJECT), true)
  assert.equal(canRouteProfile('Canvas', ['codx-junior']), false)
  // Unknown list: never risk an unknown profile name on the server.
  assert.equal(canRouteProfile('Canvas', null), false)
  assert.equal(
    turnProfileFor({ text: 'make a mockup', available: ['codx-junior'] }),
    ''
  )
  assert.equal(
    turnProfileFor({ text: 'make a mockup', available: PROJECT }),
    'Mockups'
  )
  assert.deepEqual(availableProfileNames([{ name: '@Slides' }, 'Canvas']), [
    'Slides',
    'Canvas'
  ])
})

await test('an explicit visual request wins over a pinned role', () => {
  assert.equal(
    turnProfileFor({
      text: 'make a mockup of the board screen',
      profile: 'software_developer',
      available: PROJECT
    }),
    'Mockups'
  )
})

await test('an implicit visual request never replaces a pinned role', () => {
  assert.equal(
    turnProfileFor({
      text: 'what is the status of the tasks?',
      profile: 'software_developer',
      available: PROJECT
    }),
    ''
  )
  // ... but it does route when the call has no profile of its own.
  assert.equal(
    turnProfileFor({ text: 'what is the status of the tasks?', available: PROJECT }),
    'Canvas'
  )
})

await test('a visual profile picked by the user is kept', () => {
  assert.equal(isVisualProfile('Canvas'), true)
  assert.equal(isVisualProfile('software_developer'), false)
  assert.equal(
    turnProfileFor({
      text: 'now show me the deck again',
      profile: 'Canvas',
      available: PROJECT
    }),
    'Canvas'
  )
})

await test('the route describes what the call is showing', () => {
  const route = visualRoute({ text: 'show me the tasks board', available: PROJECT })
  assert.equal(route.profile, 'Canvas')
  assert.equal(route.kind, 'board')
  assert.match(route.reason, /board/i)
  assert.equal(visualRoute({ text: 'hello there', available: PROJECT }), null)
  assert.equal(
    visualRoute({ text: 'make a deck', available: ['codx-junior'] }),
    null
  )
})

await test('the request profile never names a missing profile', () => {
  // Regression: a call pinned to `Canvas` in a project that does not list it
  // failed every turn with `profile 'Canvas' not found`.
  assert.equal(knownProfile('Canvas', ['codx-junior']), '')
  assert.equal(knownProfile('Canvas', PROJECT), 'Canvas')
  assert.equal(knownProfile('@Canvas', PROJECT), 'Canvas')
  assert.equal(knownProfile('', PROJECT), '')
  // An unknown list keeps the caller's choice: there is nothing to compare with.
  assert.equal(knownProfile('Canvas', []), 'Canvas')
  assert.equal(knownProfile('Canvas', null), 'Canvas')

  assert.equal(requestProfileFor({ profile: 'Canvas', available: ['codx-junior'] }), '')
  assert.equal(requestProfileFor({ profile: 'Canvas', available: PROJECT }), 'Canvas')
  assert.equal(
    requestProfileFor({
      turnProfile: 'Mockups',
      profile: 'Canvas',
      available: ['codx-junior']
    }),
    'Mockups'
  )
  assert.equal(requestProfileFor({ available: PROJECT }), '')
})

if (failed) {
  console.error(`\n${failed} visual routing test(s) failed`)
  process.exit(1)
}
