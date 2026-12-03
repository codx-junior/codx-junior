/**
 * Project ordering for the pickers — favorites first, then recently visited.
 *
 * "Select Project", the Home picker and the top-bar switcher list every project
 * the user can see, so the one they work on today used to be buried in an
 * alphabetical/path list. Two personal signals decide now (see
 * `src/utils/projectOrdering.js`):
 *
 *   • favorites — the projects the user starred (the same list the sidebar
 *     quick switcher pins),
 *   • recently visited — recorded by the canonical project switch.
 *
 * Everything else keeps the server order (`last_access_time` desc, then name),
 * so a user with no signals sees the list exactly as before.
 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  favoriteProjects,
  orderProjects,
  prioritizeWithinRank,
  projectId,
  projectRank,
  recentlyVisitedProjects,
  splitProjects
} from '../src/utils/projectOrdering.js'

const project = (id, name, lastAccess = null) => ({
  project_id: id,
  project_name: name,
  last_access_time: lastAccess
})

const A = project(1, 'Alpha', '2026-03-01T00:00:00Z')
const B = project(2, 'Beta', '2026-03-09T00:00:00Z')
const C = project(3, 'Gamma', '2026-03-05T00:00:00Z')
const D = project(4, 'Delta', null)
const ALL = [A, B, C, D]

const names = projects => projects.map(p => p.project_name)

test('the rank is favorite, then recently visited, then the rest', () => {
  const options = { favoriteIds: [3], recentIds: [1] }
  assert.equal(projectRank(C, options), 0)
  assert.equal(projectRank(A, options), 1)
  assert.equal(projectRank(B, options), 2)
  assert.equal(projectRank(null, options), 2, 'a missing project never ranks as a favorite')
})

test('ids compared as strings, so a number and a string id are the same project', () => {
  assert.equal(projectId({ project_id: 7 }), '7')
  assert.equal(projectRank({ project_id: 7 }, { favoriteIds: ['7'] }), 0)
})

test('favorites come first in the order the user starred them', () => {
  assert.deepEqual(
    names(orderProjects(ALL, { favoriteIds: [3, 1], recentIds: [] })),
    ['Gamma', 'Alpha', 'Beta', 'Delta']
  )
})

test('then the recently visited projects, most recent first', () => {
  assert.deepEqual(
    names(orderProjects(ALL, { favoriteIds: [3], recentIds: [4, 1] })),
    ['Gamma', 'Delta', 'Alpha', 'Beta']
  )
})

test('the rest keep the server order: last access desc, then name', () => {
  // No signals at all: identical to the list the pickers showed before.
  assert.deepEqual(names(orderProjects(ALL)), ['Beta', 'Gamma', 'Alpha', 'Delta'])
})

test('ids that resolve to no project are skipped, never holes', () => {
  assert.deepEqual(
    names(orderProjects(ALL, { favoriteIds: [99, 2], recentIds: [98] })),
    ['Beta', 'Gamma', 'Alpha', 'Delta']
  )
})

test('a project listed as favorite and recent appears once', () => {
  assert.deepEqual(
    names(orderProjects(ALL, { favoriteIds: [1], recentIds: [1, 2] })),
    ['Alpha', 'Beta', 'Gamma', 'Delta']
  )
})

test('favorites and recently visited are separate groups', () => {
  assert.deepEqual(names(favoriteProjects(ALL, [1, 3])), ['Alpha', 'Gamma'])
  assert.deepEqual(
    names(recentlyVisitedProjects(ALL, { favoriteIds: [3], recentIds: [1, 2] })),
    ['Alpha', 'Beta'],
    'a favorite is not repeated in the recent group'
  )
})

test('splitProjects returns the three groups the picker renders', () => {
  const { favorites, recent, others } = splitProjects(ALL, { favoriteIds: [2], recentIds: [4] })
  assert.deepEqual(names(favorites), ['Beta'])
  assert.deepEqual(names(recent), ['Delta'])
  assert.deepEqual(names(others), ['Gamma', 'Alpha'])
})

test('inside the same match rank the favorites and the recent decide', () => {
  // Three projects match equally well: the user signals reorder them, and the
  // match quality of the groups above is untouched.
  const grouped = [A, B, C, D]
  assert.deepEqual(
    names(prioritizeWithinRank(grouped, { favoriteIds: [3], recentIds: [4] })),
    ['Gamma', 'Delta', 'Alpha', 'Beta']
  )
})

test('prioritizeWithinRank keeps the incoming order for equal priority', () => {
  const grouped = [D, A, B, C]
  assert.deepEqual(names(prioritizeWithinRank(grouped, {})), ['Delta', 'Alpha', 'Beta', 'Gamma'])
})
