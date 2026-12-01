/**
 * Long git operations over Socket.IO events instead of REST.
 *
 * A remote sync (fetch / pull / push), a commit, a merge, a rebase or the AI
 * commit-message generation easily outlives the HTTP hops in front of the API
 * (browser, Traefik, the polling transport). Answered through REST, the request
 * was cut before the operation finished, so the Git view reported a timeout for
 * work that had actually succeeded.
 *
 * The backend therefore runs those operations off the request path and answers
 * with an **event** (`codx-junior-git-operation-response`, correlated by
 * `request_id`), while the REST call returns immediately. `runGitOperation`
 * sends the request and resolves with the result of the response event:
 *
 * ```js
 * const result = await runGitOperation(api, 'push', { remote: 'origin' })
 * ```
 *
 * It returns `null` when the socket is not connected, so the caller can fall
 * back to the REST endpoint. A socket failure rejects with an Error carrying
 * `error.response.data.detail` — the same shape an axios failure has — so the
 * existing REST error mapping (the `requires_credentials` credential dialog
 * included) keeps working untouched.
 */

/** Client → server: run one operation (`request_id`, `operation`, `params`). */
export const GIT_OPERATION_REQUEST_EVENT = 'codx-junior-git-operation'

/** Server → client: the result of one operation, correlated by `request_id`. */
export const GIT_OPERATION_RESPONSE_EVENT = 'codx-junior-git-operation-response'

/**
 * Safety net, not a timeout of the operation.
 *
 * The backend answers as soon as the work is done, however long that takes, so
 * this only fires when the response event was lost (socket dropped and the
 * operation finished while the client was offline). It is deliberately far
 * above the slowest operation: rejecting earlier would report a failure for a
 * push that is still running.
 */
export const GIT_OPERATION_TIMEOUT_MS = 15 * 60 * 1000

/** In-flight operations: `request_id` → `{ resolve, reject, timer }`. */
const pending = new Map()

/**
 * Socket the response listener is attached to. The manager is recreated on
 * every reconnect (`API.initSocket`), so the listener is re-attached whenever
 * the instance changes.
 */
let attachedSocket = null

/** Monotonic suffix that keeps two requests of the same millisecond apart. */
let requestSeq = 0

/**
 * Build the rejection of a failed operation.
 *
 * The detail mirrors the REST body (`HTTPException.detail`): a string for a
 * plain failure, or the machine readable `requires_credentials` payload. It
 * travels under `response.data.detail` so `GitCredentialsRequiredError` (and
 * every caller that inspects an axios error) sees exactly the same object.
 *
 * @param {Object} response - Response event payload.
 * @returns {Error} Rejection with the REST-like detail.
 */
export function gitOperationError(response) {
  const detail = response?.detail ?? response?.error ?? 'Git operation failed'
  const message = typeof response?.error === 'string' && response.error
    ? response.error
    : (typeof detail === 'string' ? detail : detail?.message) || 'Git operation failed'
  const error = new Error(message)
  error.operation = response?.operation || null
  error.response = { data: { detail } }
  return error
}

/**
 * Resolve or reject the pending operation of a response event.
 *
 * Unknown ids are ignored: a response for a request this client did not send
 * (or already settled) must never affect another operation.
 *
 * @param {Object} response - Response event payload.
 */
function settle(response) {
  const requestId = response?.request_id
  const entry = pending.get(requestId)
  if (!entry) return
  pending.delete(requestId)
  clearTimeout(entry.timer)
  if (response.ok) {
    entry.resolve(response.result)
  } else {
    entry.reject(gitOperationError(response))
  }
}

/**
 * Return the connected socket, attaching the response listener when needed.
 *
 * @param {Object} API - API instance.
 * @returns {Object|null} Socket manager, or null when it is not connected.
 */
export function socketForGitOperations(API) {
  const socket = API?.socket
  if (!socket || !socket.connected) return null
  if (attachedSocket !== socket) {
    socket.on(GIT_OPERATION_RESPONSE_EVENT, settle)
    attachedSocket = socket
  }
  return socket
}

/**
 * True when the event transport can be used (a connected socket).
 *
 * @param {Object} API - API instance.
 * @returns {boolean}
 */
export function supportsGitOperationEvents(API) {
  return !!socketForGitOperations(API)
}

/**
 * Run a git operation over the socket event transport.
 *
 * @param {Object} API - API instance.
 * @param {string} operation - Operation name (fetch, pull, push, commit,
 * commit_message, merge, rebase, create_branch, checkout_branch,
 * delete_branch).
 * @param {Object} [params] - Operation parameters (same names as the REST
 * payload).
 * @param {Object} [options] - Options.
 * @param {number} [options.timeoutMs] - Response safety timeout.
 * @returns {Promise<*>|null} The operation result, or null when the socket is
 * not connected (the caller must use its REST endpoint).
 *
 * @example
 * const result = await runGitOperation(api, 'fetch', { remote: 'origin' })
 */
export function runGitOperation(API, operation, params = {}, { timeoutMs } = {}) {
  const socket = socketForGitOperations(API)
  if (!socket) return null
  const requestId = `git-${Date.now()}-${++requestSeq}`
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      pending.delete(requestId)
      const error = new Error(
        `The ${operation} operation did not answer: it may still be running in the background, refresh the repository to see the result.`
      )
      error.operation = operation
      error.timeout = true
      reject(error)
    }, timeoutMs || GIT_OPERATION_TIMEOUT_MS)
    // Never keep a Node.js process (or a test run) alive for this timer.
    if (typeof timer.unref === 'function') timer.unref()

    pending.set(requestId, { resolve, reject, timer })
    socket.emit(GIT_OPERATION_REQUEST_EVENT, {
      codx_path: API?.activeProject?.codx_path,
      request_id: requestId,
      operation,
      params: params || {}
    })
  })
}

/**
 * Number of operations waiting for their response event.
 *
 * @returns {number}
 */
export function pendingGitOperations() {
  return pending.size
}

/**
 * Drop every pending operation and the socket listener (tests, logout).
 *
 * Pending promises are rejected so a caller never waits forever.
 */
export function resetGitOperationEvents() {
  pending.forEach((entry) => {
    clearTimeout(entry.timer)
    entry.reject(new Error('Git operation events were reset'))
  })
  pending.clear()
  attachedSocket = null
}
