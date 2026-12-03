import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// ─────────────────────────────────────────────────────────────────────────────
// COMPANIES MODULE — the surface a project screen can still reach
//
// `API.companies` is the raw REST module over `/api/companies/*`. After the
// project became the root of the product every screen goes through
// `API.workspace` (see `project-scoped-workspace-api.test.mjs`), which injects
// the document id from the project context. That left 23 methods with no caller
// at all, and the routes behind them were deleted (see
// `api/tests/test_company_route_surface.py`).
//
// This suite pins the reduced module so a method cannot come back without a
// consumer and a route behind it.
// ─────────────────────────────────────────────────────────────────────────────

const source = await readFile(
  new URL('../src/api/modules/companies.js', import.meta.url),
  'utf8'
)

/** Methods that lost their last caller and were deleted with their routes. */
const REMOVED = [
  'lookup',
  'space',
  'writeSpaceFile',
  'journal',
  'addOrgUnit',
  'updateOrgUnit',
  'deleteOrgUnit',
  'addTeam',
  'updateTeam',
  'deleteTeam',
  'resolveTeam',
  'addTeamMembers',
  'removeTeamMembers',
  'setTeamLead',
  'deleteMission',
  'runCycle',
  'members',
  'addMember',
  'updateMember',
  'removeMember',
  'ticketSummary',
  'configureTicket',
  'updateChat'
]

/** The methods the shell, the panels and the MCP tool still use. */
const SURVIVING = [
  'list',
  'references',
  'onboarding',
  'saveOnboarding',
  'get',
  'create',
  'update',
  'uploadLogo',
  'removeLogo',
  'setProjects',
  'remove',
  'snapshot',
  'security',
  'scanSecurity',
  'actors',
  'assistantChat',
  'listChats',
  'createChat',
  'syncChatMembers',
  'deleteChat',
  'spaces',
  'createSpace',
  'updateSpace',
  'deleteSpace',
  'spaceFiles',
  'spaceFileUrl',
  'createSpaceFolder',
  'uploadSpaceFile',
  'deleteSpaceEntry',
  'tickets',
  'ticket',
  'createTicket',
  'commentTicket',
  'queueTicket',
  'runTicket',
  'cancelTicket',
  'reviewTicket',
  'linkProject',
  'unlinkProject',
  'addMission',
  'updateMission',
  'dispatchMission',
  'acceptMission',
  'rejectMission',
  'approveMission',
  'denyMission',
  'transitionMission',
  'syncMissions',
  'updateAutonomy'
]

test('the callerless methods are gone from the module', () => {
  for (const name of REMOVED) {
    assert.doesNotMatch(
      source,
      new RegExp(`^  ${name}\\(`, 'm'),
      `${name} had no caller: its route is deleted, so the method goes with it`
    )
  }
})

test('the methods a consumer still calls are kept', () => {
  for (const name of SURVIVING) {
    assert.match(
      source,
      new RegExp(`^  ${name}\\(`, 'm'),
      `${name} is still called: keep it and its route together`
    )
  }
})

test('the module declares exactly the reduced surface', () => {
  const declared = [...source.matchAll(/^  ([a-zA-Z][\w]*)\(/gm)].map(m => m[1])

  assert.equal(
    declared.length,
    49,
    'a new method needs a consumer, a route and this number'
  )
  assert.deepEqual(
    [...declared].sort(),
    [...SURVIVING].sort(),
    'every declared method is either surviving or was added on purpose'
  )
})

test('no removed route path survives in the module', () => {
  for (const path of [
    '/journal',
    '/org-units',
    '/teams',
    '/cycle',
    '/members',
    '/tickets/summary',
    '/configure'
  ]) {
    assert.ok(
      !source.includes(path),
      `${path} has no route any more: the client must not build it`
    )
  }
})
