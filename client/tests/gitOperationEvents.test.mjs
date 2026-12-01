/**
 * Long git operations over Socket.IO events (client transport).
 *
 * The Git view used to answer a fetch / pull / push / commit / merge through a
 * blocking REST call, so an operation slower than the HTTP hops in front of the
 * API was reported as a timeout even though it had succeeded.
 *
 * `runGitOperation` sends the request and resolves with the result of the
 * `codx-junior-git-operation-response` event (correlated by `request_id`). These
 * tests pin the promises that make the swap safe:
 *
 *  - no socket (or a disconnected one) returns `null`, so `repo.js` falls back
 *    to the REST endpoint instead of losing the operation,
 *  - the request carries the project `codx_path`, the operation and its params,
 *  - the response resolves / rejects the matching request only, and a failure
 *    is shaped exactly like an axios failure (`response.data.detail`), so the
 *    `requires_credentials` dialog keeps working,
 *  - the listener follows the socket manager when it is recreated on reconnect.
 *
 * Run with: node --test tests/gitOperationEvents.test.mjs
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import test from 'node:test'

import {
  GIT_OPERATION_REQUEST_EVENT,
  GIT_OPERATION_RESPONSE_EVENT,
  gitOperationError,
  pendingGitOperations,
  resetGitOperationEvents,
  runGitOperation,
  socketForGitOperations,
  supportsGitOperationEvents
} from '../src/api/gitOperationEvents.js'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')

/** Minimal stand-in for the API SocketManager (only what the transport uses). */
class FakeSocket {
  constructor({ connected = true } = {}) {
    this.connected = connected
    this.handlers = new Map()
    this.emitted = []
  }

  on(event, handler) {
    this.handlers.set(event, handler)
  }

  emit(event, payload) {
    this.emitted.push({ event, payload })
  }

  /** Deliver a server event to the listener registered by the transport. */
  receive(event, payload) {
    const handler = this.handlers.get(event)
    if (!handler) throw new Error(`no listener registered for ${event}`)
    handler(payload)
  }

  get lastRequest() {
    return this.emitted[this.emitted.length - 1]?.payload
  }
}

const apiWith = (socket, codxPath = '/p/.codx') => ({
  socket,
  activeProject: { codx_path: codxPath }
})

test.beforeEach(() => resetGitOperationEvents())
test.afterEach(() => resetGitOperationEvents())

test('the event names are the documented pair', () => {
  assert.equal(GIT_OPERATION_REQUEST_EVENT, 'codx-junior-git-operation')
  assert.equal(GIT_OPERATION_RESPONSE_EVENT, 'codx-junior-git-operation-response')
})

test('without a connected socket the caller must use REST (null)', () => {
  assert.equal(runGitOperation(apiWith(null), 'fetch'), null)
  assert.equal(runGitOperation(apiWith(undefined), 'fetch'), null)

  const offline = new FakeSocket({ connected: false })
  assert.equal(runGitOperation(apiWith(offline), 'fetch'), null)
  assert.equal(offline.emitted.length, 0)
  assert.equal(supportsGitOperationEvents(apiWith(offline)), false)
  assert.equal(supportsGitOperationEvents(apiWith(new FakeSocket())), true)
})

test('the request carries the project, the operation and its params', async () => {
  const socket = new FakeSocket()
  const promise = runGitOperation(apiWith(socket), 'push', {
    remote: 'origin',
    branch: 'main'
  })

  assert.equal(socket.emitted.length, 1)
  const { event, payload } = socket.emitted[0]
  assert.equal(event, GIT_OPERATION_REQUEST_EVENT)
  assert.equal(payload.operation, 'push')
  assert.equal(payload.codx_path, '/p/.codx')
  assert.deepEqual(payload.params, { remote: 'origin', branch: 'main' })
  assert.match(payload.request_id, /^git-\d+-\d+$/)
  assert.equal(pendingGitOperations(), 1)

  socket.receive(GIT_OPERATION_RESPONSE_EVENT, {
    request_id: payload.request_id,
    operation: 'push',
    ok: true,
    result: { success: true, remote: 'origin' }
  })

  assert.deepEqual(await promise, { success: true, remote: 'origin' })
  assert.equal(pendingGitOperations(), 0)
})

test('a failure rejects with the REST-shaped detail (plain message)', async () => {
  const socket = new FakeSocket()
  const promise = runGitOperation(apiWith(socket), 'commit', { message: 'fix: x' })
  const requestId = socket.lastRequest.request_id

  socket.receive(GIT_OPERATION_RESPONSE_EVENT, {
    request_id: requestId,
    operation: 'commit',
    ok: false,
    error: 'nothing to commit',
    detail: 'nothing to commit'
  })

  await assert.rejects(promise, (error) => {
    assert.equal(error.message, 'nothing to commit')
    assert.equal(error.operation, 'commit')
    // Exactly the shape `withCredentialRequest` / GitView inspect.
    assert.equal(error.response.data.detail, 'nothing to commit')
    return true
  })
})

test('a rejected remote keeps the requires_credentials detail', () => {
  const detail = {
    requires_credentials: true,
    remote: 'upstream',
    operation: 'push',
    message: 'Authentication failed'
  }

  const error = gitOperationError({
    request_id: 'git-1-1',
    operation: 'push',
    ok: false,
    error: 'Authentication failed',
    detail
  })

  assert.equal(error.message, 'Authentication failed')
  assert.deepEqual(error.response.data.detail, detail)
  // What `GitCredentialsRequiredError` branches on.
  assert.equal(error.response.data.detail.requires_credentials, true)
})

test('a response for another request never settles this one', async () => {
  const socket = new FakeSocket()
  const promise = runGitOperation(apiWith(socket), 'fetch')
  const requestId = socket.lastRequest.request_id

  socket.receive(GIT_OPERATION_RESPONSE_EVENT, {
    request_id: 'git-other',
    operation: 'fetch',
    ok: true,
    result: { ignored: true }
  })
  assert.equal(pendingGitOperations(), 1)

  socket.receive(GIT_OPERATION_RESPONSE_EVENT, {
    request_id: requestId,
    operation: 'fetch',
    ok: true,
    result: { success: true }
  })

  assert.deepEqual(await promise, { success: true })
})

test('the listener follows a recreated socket manager', async () => {
  const first = new FakeSocket()
  // Never settled on purpose: the reset of `afterEach` rejects it.
  runGitOperation(apiWith(first), 'fetch').catch(() => {})
  assert.equal(socketForGitOperations(apiWith(first)), first)

  // `API.initSocket()` builds a new manager on every reconnect.
  const second = new FakeSocket()
  const promise = runGitOperation(apiWith(second), 'pull')
  assert.equal(socketForGitOperations(apiWith(second)), second)

  second.receive(GIT_OPERATION_RESPONSE_EVENT, {
    request_id: second.lastRequest.request_id,
    operation: 'pull',
    ok: true,
    result: { success: true }
  })

  assert.deepEqual(await promise, { success: true })
})

test('the git view operations are routed over events with a REST fallback', () => {
  const source = readFileSync(join(ROOT, 'src/api/modules/repo.js'), 'utf8')

  // Every long operation goes through the event transport...
  for (const operation of [
    'fetch',
    'pull',
    'push',
    'commit',
    'commit_message',
    'merge',
    'rebase',
    'create_branch',
    'checkout_branch',
    'delete_branch',
    'stage',
    'unstage',
    'discard',
    'validate'
  ]) {
    assert.ok(
      source.includes(`'${operation}',`),
      `repo.js no longer routes ${operation} over the event transport`
    )
  }

  // ...and the transport is the one that falls back to REST when offline.
  assert.ok(source.includes("import { runGitOperation } from '../gitOperationEvents'"))
  assert.ok(source.includes('const gitOperation = (API, operation, params, restCall) =>'))
  assert.ok(source.includes('if (!overEvents) return restCall()'))
})
