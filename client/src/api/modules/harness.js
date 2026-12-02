/**
 * Harness API module.
 *
 * Observability and audit surface of the native codx-junior harness:
 * the append-only audit journal (`.codx/harness/audit.jsonl`) and the
 * worker/watchdog health of the project.
 *
 * Read-only: the journal is written by the orchestration runtime, the chat
 * engine and the harness watchdog, never through HTTP.
 */

export const harnessModule = (API) => ({
  /**
   * Read the harness audit journal (newest first).
   *
   * Entries register every piece of harness work: `task_requested`, run
   * lifecycle (`run_created` ... `run_completed`), step dispatches and
   * finishes, notifications and worker supervision (`worker_stalled` /
   * `worker_restarted` / `worker_recovered`).
   *
   * @param {object} [params] - { limit, offset, event, run_id, chat_id }
   *   `run_id` / `chat_id` scope the journal to one harness task.
   */
  audit(params = {}) {
    const query = new URLSearchParams()
    if (params.limit) query.set('limit', String(params.limit))
    if (params.offset) query.set('offset', String(params.offset))
    if (params.event) query.set('event', params.event)
    if (params.run_id) query.set('run_id', params.run_id)
    if (params.chat_id) query.set('chat_id', params.chat_id)
    const qs = query.toString()
    return API.get(`/api/harness/audit${qs ? `?${qs}` : ''}`)
  },

  /**
   * Harness health: worker presence, active runs and watchdog state.
   */
  status() {
    return API.get('/api/harness/status')
  },

  // ── Harness mode: sessions ───────────────────────────────────────────────
  // A harness session is a normal task chat executed by the codx-junior
  // profile in task mode. The API returns the DSH-like view model directly
  // (phase, timings, preview, worktree diff) and schedules the turn in the
  // background, so streaming and cancellation are the normal chat ones.

  /**
   * List the project's harness sessions (newest first).
   *
   * @param {object} [params] - { limit, phase }
   */
  sessions(params = {}) {
    const query = new URLSearchParams()
    if (params.limit) query.set('limit', String(params.limit))
    if (params.phase) query.set('phase', params.phase)
    const qs = query.toString()
    return API.get(`/api/harness/sessions${qs ? `?${qs}` : ''}`)
  },

  /**
   * Create a harness session from a ticket.
   *
   * @param {object} payload - { prompt, name, profiles, model, budget_cxjcoins,
   *   branch, workspace, attachments }
   *   `branch` is the ticket branch. `workspace` chooses where the chat runs:
   *   `worktree` (default) cuts an isolated task worktree from `branch` and
   *   leaves the main checkout untouched; `current` runs in the project
   *   checkout on `branch` (checked out when needed) and leaves the changes in
   *   the working tree. The backend persists the choice and every follow-up
   *   turn honours it.
   */
  createSession(payload = {}) {
    return API.post('/api/harness/sessions', payload)
  },

  /**
   * Archive harness sessions.
   *
   * Feeds the branch node menu (archive every task of a branch) and the project
   * menu (archive the done tasks / every task). Nothing is deleted: the tasks
   * move to the project archive and can be restored.
   *
   * @param {object} [payload] - { session_ids, branch, phase, all_sessions }
   * @returns {Promise<{archived: string[], count: number, failed: Array}>}.
   */
  archiveSessions(payload = {}) {
    return API.post('/api/harness/sessions/archive', {
      session_ids: payload.session_ids || [],
      branch: payload.branch || undefined,
      phase: payload.phase || undefined,
      all_sessions: !!payload.all_sessions
    })
  },

  /** One session: chat, metrics, worktree, changed files, run and audit. */
  session(sessionId) {
    return API.get(`/api/harness/sessions/${encodeURIComponent(sessionId)}`)
  },

  /**
   * Append a follow-up message; the API schedules its turn.
   *
   * A message sent while the session is working is queued: the API keeps one
   * runner per session and processes the queued messages when the running turn
   * finishes.
   */
  promptSession(sessionId, payload = {}) {
    return API.post(
      `/api/harness/sessions/${encodeURIComponent(sessionId)}/prompt`,
      payload
    )
  },

  /**
   * Run the waiting messages of a session NOW, in parallel with the running turn.
   *
   * A message written while the session is working is queued: the runner of the
   * session processes it after the current turn, one after another. This starts
   * an immediate turn on top of the running one without touching that queue.
   */
  runNow(sessionId, payload = {}) {
    return API.post(
      `/api/harness/sessions/${encodeURIComponent(sessionId)}/run-now`,
      { message_id: payload.message_id || undefined }
    )
  },

  /**
   * Stop a session and RESET it.
   *
   * Cancels the running turn AND closes everything that keeps the session in
   * phase `running` (a message queued while no background turn could start, a
   * response left open by an interrupted turn). Without the reset the row keeps
   * saying "Working" while nothing executes and the stop does nothing, because
   * there is no turn left to cancel.
   *
   * @param {string} sessionId - Session (= task chat) id.
   * @param {object} [payload] - { reason } error text stamped on the closed turn.
   */
  stopSession(sessionId, payload = {}) {
    return API.post(
      `/api/harness/sessions/${encodeURIComponent(sessionId)}/stop`,
      { reason: payload.reason || undefined }
    )
  },

  /**
   * Merge the session worktree into its base branch and remove the worktree.
   *
   * Only the worktree is merged and removed (`worktree` workspace sessions):
   * the task branch is kept and nothing is pushed. A conflict is returned as
   * `{status: 'conflict', conflicts: [...], message}` with the worktree intact,
   * so it can be resolved and merged again.
   */
  mergeSession(sessionId, payload = {}) {
    return API.post(
      `/api/harness/sessions/${encodeURIComponent(sessionId)}/merge`,
      payload
    )
  }
})
