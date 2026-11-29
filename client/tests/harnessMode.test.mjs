/**
 * Tests of the harness effort-tier helpers (client/src/utils/harnessMode.js).
 *
 * Run with: `cd client && node --test tests/harnessMode.test.mjs`
 */
import assert from 'node:assert/strict'
import test from 'node:test'

import {
  DEFAULT_HARNESS_WORKSPACE,
  HARNESS_TIERS,
  HARNESS_WORKSPACES,
  followUpProfiles,
  modeForProfiles,
  tierHint,
  tierProfileName,
  workspaceHint,
  workspaceLabel
} from '../src/utils/harnessMode.js'

test('maps the two tiers to their harness profiles', () => {
  assert.equal(tierProfileName('standard'), 'codx-junior')
  assert.equal(tierProfileName('deep'), 'codx-junior-max')
  // Unknown modes fall back to the standard tier.
  assert.equal(tierProfileName(''), 'codx-junior')
  assert.equal(HARNESS_TIERS.length, 2)
  assert.match(tierHint('deep'), /codx-junior-max/)
})

test('resolves the persisted tier from the session profiles', () => {
  assert.equal(modeForProfiles(['codx-junior', 'software_developer']), 'standard')
  assert.equal(modeForProfiles(['codx-junior-max', 'software_developer']), 'deep')
  assert.equal(modeForProfiles([]), 'standard')
  assert.equal(modeForProfiles(null), 'standard')
})

test('a follow-up replaces the effort tier and keeps the other profiles', () => {
  assert.deepEqual(
    followUpProfiles(['codx-junior', 'software_developer', 'qa'], 'deep'),
    ['codx-junior-max', 'software_developer', 'qa']
  )
  assert.deepEqual(
    followUpProfiles(['codx-junior-max', 'software_developer'], 'standard'),
    ['codx-junior', 'software_developer']
  )
  // max inherits codx-junior: never compose both tiers.
  assert.deepEqual(followUpProfiles(['codx-junior'], 'deep'), ['codx-junior-max'])
  // No duplicate profiles even when the caller already sent one.
  assert.deepEqual(
    followUpProfiles(['software_developer', 'software_developer'], 'standard'),
    ['codx-junior', 'software_developer']
  )
  assert.deepEqual(followUpProfiles([], 'standard'), ['codx-junior'])
})

test('the two workspace modes are current branch (default) and worktree', () => {
  assert.deepEqual(
    HARNESS_WORKSPACES.map(workspace => workspace.id),
    ['current', 'worktree']
  )
  // A new chat runs in the project checkout unless a worktree is requested.
  assert.equal(DEFAULT_HARNESS_WORKSPACE, 'current')
  assert.equal(workspaceLabel('current'), 'Current branch')
  assert.equal(workspaceLabel('worktree'), 'Worktree')
  // Unknown values fall back to the default mode, never to an empty label.
  assert.equal(workspaceLabel(''), 'Current branch')
  assert.match(workspaceHint('worktree'), /checkout/)
  assert.match(workspaceHint('current'), /project checkout/)
})
