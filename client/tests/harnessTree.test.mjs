/**
 * Harness tree grouping: chats are grouped by the ticket branch SAVED in the
 * chat model, and the chats without one land in the "Unknown" node.
 *
 * Run with: `cd client && node --test tests/harnessTree.test.mjs`
 */
import assert from 'node:assert/strict'
import test from 'node:test'

import {
  SESSION_PREVIEW_CHARS,
  UNKNOWN_BRANCH,
  UNKNOWN_BRANCH_KEY,
  branchKey,
  harnessTreeRows,
  sessionPreview,
  sortSessionsByCreation
} from '../src/utils/harnessTree.js'

const session = (id, branch, extra = {}) => ({
  session_id: id,
  name: `chat ${id}`,
  branch,
  phase: 'idle',
  ...extra
})

test('branchKey uses the recorded branch and falls back to unknown', () => {
  assert.equal(branchKey({ branch: 'feature/a' }), 'feature/a')
  assert.equal(branchKey({ branch: '  ' }), UNKNOWN_BRANCH_KEY)
  assert.equal(branchKey({}), UNKNOWN_BRANCH_KEY)
  assert.equal(branchKey(null), UNKNOWN_BRANCH_KEY)
})

test('chats are grouped by the ticket branch saved in the chat model', () => {
  const rows = harnessTreeRows([
    session('1', 'feature/a'),
    session('2', 'feature/b'),
    session('3', 'feature/a')
  ])

  const headers = rows.filter(row => row.__branchHeader)
  assert.deepEqual(headers.map(row => row.__branchLabel), ['feature/a', 'feature/b'])
  assert.deepEqual(headers.map(row => row.__branchCount), [2, 1])
  assert.deepEqual(
    rows.filter(row => !row.__branchHeader).map(row => [row.session_id, row.__branchKey]),
    [['1', 'feature/a'], ['3', 'feature/a'], ['2', 'feature/b']]
  )
})

test('chats without a branch are grouped in the Unknown node, sorted last', () => {
  const rows = harnessTreeRows([
    session('1', ''),
    session('2', 'feature/a'),
    session('3')
  ])

  const headers = rows.filter(row => row.__branchHeader)
  assert.deepEqual(headers.map(row => row.__branchLabel), ['feature/a', UNKNOWN_BRANCH])
  const unknown = headers[headers.length - 1]
  assert.equal(unknown.__branchUnknown, true)
  // No branch name: the branch menu (diff/merge/archive by branch) is not offered.
  assert.equal(unknown.__branch, '')
  assert.equal(unknown.__branchCount, 2)
  assert.deepEqual(
    rows.filter(row => !row.__branchHeader && row.__branchKey === UNKNOWN_BRANCH_KEY).map(row => row.session_id),
    ['1', '3']
  )
})

test('the checked out branch is sorted first and marked as current', () => {
  const rows = harnessTreeRows(
    [session('1', 'aaa'), session('2', 'zzz'), session('3', '')],
    { currentBranch: 'zzz' }
  )

  const headers = rows.filter(row => row.__branchHeader)
  assert.deepEqual(headers.map(row => row.__branchLabel), ['zzz', 'aaa', UNKNOWN_BRANCH])
  assert.deepEqual(headers.map(row => row.__branchCurrent), [true, false, false])
})

test('a collapsed branch renders its header only', () => {
  const rows = harnessTreeRows(
    [session('1', 'feature/a'), session('2', 'feature/b')],
    { collapsed: ['feature/a'] }
  )

  assert.deepEqual(
    rows.map(row => row.__branchHeader ? `header:${row.__branchKey}` : row.session_id),
    ['header:feature/a', 'header:feature/b', '2']
  )
})

test('search filters sessions and drops the empty branches', () => {
  const rows = harnessTreeRows(
    [
      session('1', 'feature/a', { name: 'Fix the export' }),
      session('2', 'feature/b', { name: 'Add docs' })
    ],
    { search: 'export' }
  )

  assert.deepEqual(rows.map(row => row.session_id), ['branch:feature/a', '1'])
})

test('running sessions are counted per branch', () => {
  const rows = harnessTreeRows([
    session('1', 'feature/a', { phase: 'running' }),
    session('2', 'feature/a')
  ])

  const [header] = rows
  assert.equal(header.__branchHeader, true)
  assert.equal(header.__branchRunning, 1)
})

test('tasks keep creation order inside a branch, never the last-update order', () => {
  const rows = harnessTreeRows([
    session('old', 'feature/a', {
      created_at: '2026-11-01T10:00:00+00:00',
      // The oldest task was updated last and is running: it must NOT jump up.
      updated_at: '2026-11-29T09:00:00+00:00',
      last_activity_at: '2026-11-29T09:00:00+00:00',
      phase: 'running'
    }),
    session('new', 'feature/a', {
      created_at: '2026-11-03T10:00:00+00:00',
      updated_at: '2026-11-03T10:05:00+00:00'
    }),
    session('middle', 'feature/a', {
      created_at: '2026-11-02T10:00:00+00:00',
      updated_at: '2026-11-02T10:05:00+00:00'
    })
  ])

  assert.deepEqual(
    rows.filter(row => !row.__branchHeader).map(row => row.session_id),
    ['new', 'middle', 'old']
  )
})

test('sortSessionsByCreation is stable and ignores updates', () => {
  const sessions = [
    { session_id: 'a', created_at: '2026-11-01T10:00:00+00:00', updated_at: '2026-11-29T10:00:00+00:00' },
    { session_id: 'b', created_at: '2026-11-02T10:00:00+00:00', updated_at: '2026-11-02T10:00:00+00:00' }
  ]

  assert.deepEqual(sortSessionsByCreation(sessions).map(item => item.session_id), ['b', 'a'])
  // The input array is never mutated.
  assert.deepEqual(sessions.map(item => item.session_id), ['a', 'b'])
})

test('session preview keeps the first characters of the last message', () => {
  assert.equal(sessionPreview({ preview: '  Fix the   export  ' }), 'Fix the export')
  assert.equal(sessionPreview({ preview: '' }), '')
  assert.equal(sessionPreview({}), '')

  const long = 'x'.repeat(SESSION_PREVIEW_CHARS + 20)
  const preview = sessionPreview({ preview: long })
  assert.equal(preview.length, SESSION_PREVIEW_CHARS + 1)
  assert.ok(preview.endsWith('…'))
  assert.equal(sessionPreview({ description: 'Fallback description' }), 'Fallback description')
})

test('a branch without tasks is never a node under the project', () => {
  const rows = harnessTreeRows(
    [session('1', 'main'), session('2', 'codx/task/123-fix')],
    { currentBranch: 'codx/task/123-fix' }
  )

  const headers = rows.filter(row => row.__branchHeader)
  // Only the branches owning chats: the checked out one first, the rest alphabetically.
  assert.deepEqual(
    headers.map(row => row.__branchLabel),
    ['codx/task/123-fix', 'main']
  )
  assert.deepEqual(headers.map(row => row.__branchCount), [1, 1])
  // A worktree branch with no chat (and no empty project) renders no node at all.
  assert.deepEqual(harnessTreeRows([]), [])
  assert.deepEqual(harnessTreeRows([], { currentBranch: 'main' }), [])
  // A search never keeps a branch that has no matching chat.
  assert.deepEqual(harnessTreeRows([], { search: 'zzz' }), [])
})
