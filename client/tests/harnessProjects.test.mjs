/**
 * Working projects of harness mode.
 *
 * The composer selector must NOT switch the active project any more: it adds a
 * working project (a child project, typically), the project the next ticket
 * runs in, and that project becomes a node of the left bar. These rules are
 * pure, so they are tested here instead of through the UI.
 *
 *   node --test tests/harnessProjects.test.mjs
 */
import test from 'node:test'
import assert from 'node:assert/strict'

import {
  addWorkingProject,
  normalizeWorkingProjects,
  projectIdOf,
  readWorkingProjects,
  removeWorkingProject,
  sessionProjectId,
  sessionsOfProject,
  workingProjectsStorageKey,
  writeWorkingProjects
} from '../src/utils/harnessProjects.js'

function storageStub() {
  const data = new Map()
  return {
    data,
    getItem: key => (data.has(key) ? data.get(key) : null),
    setItem: (key, value) => data.set(key, value),
    removeItem: key => data.delete(key)
  }
}

test('projectIdOf accepts an object or a bare id', () => {
  assert.equal(projectIdOf({ project_id: 'codx-api' }), 'codx-api')
  assert.equal(projectIdOf(' codx-api '), 'codx-api')
  assert.equal(projectIdOf(null), '')
})

test('the active project is never a working project', () => {
  assert.deepEqual(normalizeWorkingProjects(['main', 'child'], 'main'), ['child'])
  assert.deepEqual(normalizeWorkingProjects([{ project_id: 'main' }], 'main'), [])
})

test('the working list keeps the insertion order and never duplicates', () => {
  assert.deepEqual(normalizeWorkingProjects(['a', 'b', 'a', 'c'], 'main'), ['a', 'b', 'c'])
})

test('adding a project is idempotent and skips the active one', () => {
  assert.deepEqual(addWorkingProject([], 'child', 'main'), ['child'])
  assert.deepEqual(addWorkingProject(['child'], 'child', 'main'), ['child'])
  assert.deepEqual(addWorkingProject(['child'], 'main', 'main'), ['child'])
})

test('removing a project drops exactly that node', () => {
  assert.deepEqual(removeWorkingProject(['a', 'b'], 'a'), ['b'])
  assert.deepEqual(removeWorkingProject(['a', 'b'], 'zzz'), ['a', 'b'])
})

test('the working list is stored per active project', () => {
  assert.notEqual(
    workingProjectsStorageKey('main'),
    workingProjectsStorageKey('other')
  )
  const storage = storageStub()
  writeWorkingProjects(storage, 'main', ['child'])
  assert.deepEqual(readWorkingProjects(storage, 'main'), ['child'])
  // Another workspace does not see the list of the first one.
  assert.deepEqual(readWorkingProjects(storage, 'other'), [])
})

test('an empty list clears the stored key instead of keeping "[]"', () => {
  const storage = storageStub()
  writeWorkingProjects(storage, 'main', ['child'])
  writeWorkingProjects(storage, 'main', [])
  assert.equal(storage.getItem(workingProjectsStorageKey('main')), null)
})

test('a storage failure never throws', () => {
  const broken = {
    getItem() { throw new Error('denied') },
    setItem() { throw new Error('denied') },
    removeItem() { throw new Error('denied') }
  }
  assert.deepEqual(readWorkingProjects(broken, 'main'), [])
  assert.deepEqual(writeWorkingProjects(broken, 'main', ['child']), ['child'])
})

test('a session without project_id belongs to the active project', () => {
  assert.equal(sessionProjectId({ session_id: 's1' }, 'main'), 'main')
  assert.equal(sessionProjectId({ project_id: 'child' }, 'main'), 'child')
})

test('sessions are split per project node', () => {
  const sessions = [
    { session_id: 's1' },
    { session_id: 's2', project_id: 'child' },
    { session_id: 's3', project_id: 'main' }
  ]
  assert.deepEqual(
    sessionsOfProject(sessions, 'main', 'main').map(item => item.session_id),
    ['s1', 's3']
  )
  assert.deepEqual(
    sessionsOfProject(sessions, 'child', 'main').map(item => item.session_id),
    ['s2']
  )
})
