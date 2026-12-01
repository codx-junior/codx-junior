import { getterTree, mutationTree, actionTree } from 'typed-vuex'

/**
 * Commit attempts of the project (status, sha or error) and the notifications.
 *
 * Two problems this module solves:
 *
 * 1. **A commit must not end when the view does.** The repository view unmounts
 *    the moment the user navigates elsewhere, and a commit triggered from it
 *    used to lose its notification with the component: the user never learned
 *    whether the commit landed. The attempt now lives in the store, so the
 *    promise keeps running and the result is announced wherever the user is.
 * 2. **Every attempt is visible later.** The backend records each attempt in
 *    `.codx/logs/commits.jsonl` (`engine/commit_log.py`, `GET
 *    /api/git/repo/commit/log`); this module keeps the recent history for the
 *    panel and adds the in-flight attempts that the server has not finished.
 *
 * Toasts are shown when the repository view is **not** the visible screen: while
 * the user is looking at the commit composer the inline notice is enough, and a
 * toast would only duplicate it. The view registers itself with
 * `setRepoVisible` on mount / unmount.
 */

export const namespaced = true

/** Attempts kept locally (the server keeps the full log). */
const MAX_ENTRIES = 30

const now = () => new Date().toISOString()

/** First 8 characters of a sha (or nothing). */
const shortSha = (value) => String(value || '').slice(0, 8)

/** Subject of a commit message, short enough for a toast. */
const firstLine = (value) => String(value || '').split('\n')[0].slice(0, 80)

/** Human message of a failed commit (axios body or plain Error). */
const detailOf = (error) => {
  const detail = error?.response?.data?.detail
  if (typeof detail === 'string' && detail) return detail
  if (detail?.message) return detail.message
  return error?.message || String(error || 'Commit failed')
}

export const state = () => ({
  // Attempts returned by the backend log, newest first
  attempts: [],
  // Attempts started by this client and still in flight
  running: [],
  loading: false,
  error: null,
  loadedAt: 0,
  // True while the repository view is mounted and on screen (no toast then)
  repoVisible: false
})

export const mutations = mutationTree(state, {
  setAttempts(state, attempts) {
    state.attempts = Array.isArray(attempts) ? attempts.slice(0, MAX_ENTRIES) : []
    state.loadedAt = Date.now()
  },
  upsertAttempt(state, attempt) {
    if (!attempt || !attempt.id) return
    const others = state.attempts.filter((item) => item.id !== attempt.id)
    state.attempts = [attempt, ...others].slice(0, MAX_ENTRIES)
  },
  setRunning(state, attempt) {
    if (!attempt || !attempt.id) return
    state.running = [attempt, ...state.running.filter((item) => item.id !== attempt.id)]
  },
  clearRunning(state, id) {
    state.running = state.running.filter((item) => item.id !== id)
  },
  setLoading(state, value) {
    state.loading = !!value
  },
  setError(state, value) {
    state.error = value || null
  },
  setRepoVisible(state, value) {
    state.repoVisible = !!value
  }
})

export const getters = getterTree(state, {
  /** In-flight and recorded attempts, newest first (what the panel renders). */
  entries: (state) => [...state.running, ...state.attempts],
  /** Number of commits currently running. */
  runningCount: (state) => state.running.length,
  /** True while at least one commit is in progress. */
  hasRunning: (state) => state.running.length > 0
})

export const actions = actionTree(
  { state, getters, mutations },
  {
    /**
     * Tell the store whether the repository view is on screen.
     *
     * @param {Object} context - Vuex context.
     * @param {boolean} visible - The commit composer is visible.
     */
    setRepoVisible({ commit }, visible) {
      commit('setRepoVisible', visible)
    },

    /**
     * Reload the recorded attempts from the backend log.
     *
     * Never rejects: a commit already happened, so a log that cannot be read
     * must not turn it into a failure.
     *
     * @param {Object} context - Vuex context.
     * @param {Object} payload - `{ api, limit }`.
     * @returns {Promise<Array>} The attempts (the previous ones on failure).
     */
    async load({ commit, state }, { api, limit = MAX_ENTRIES } = {}) {
      if (!api?.repo?.commitLog) return state.attempts
      commit('setLoading', true)
      try {
        const payload = await api.repo.commitLog({ limit })
        const attempts = Array.isArray(payload) ? payload : (payload?.attempts || [])
        commit('setAttempts', attempts)
        commit('setError', null)
        return attempts
      } catch (error) {
        commit('setError', detailOf(error))
        return state.attempts
      } finally {
        commit('setLoading', false)
      }
    },

    /**
     * Run a commit, recording the attempt and announcing the result.
     *
     * The commit travels over the socket event transport (`api.repo.commit`),
     * so nothing waits on an HTTP response: the caller can leave the view and
     * the store still owns the attempt until it settles.
     *
     * @param {Object} context - Vuex context.
     * @param {Object} payload - `{ api, params }` (`params` = commit payload).
     * @returns {Promise<Object>} The commit result.
     * @throws {Error} The commit failure (the caller keeps its inline error).
     */
    async commit({ commit, dispatch, rootGetters, state }, { api, params } = {}) {
      if (!api?.repo?.commit) throw new Error('No project API available')
      const options = params || {}
      const attempt = {
        id: `local-${Date.now()}`,
        status: 'running',
        started_at: now(),
        message: String(options.message || '').trim(),
        branch: options.branch || '',
        files: [],
        file_count: 0,
        source: 'ui',
        local: true
      }
      commit('setRunning', attempt)
      // The toast is the notification channel when the user is NOT looking at
      // the repository view: the commit keeps running while they work elsewhere.
      const toast = rootGetters['toast/toastApi'] || {}
      const notify = () => !state.repoVisible
      if (notify() && typeof toast.info === 'function') {
        toast.info(`Committing${attempt.message ? `: ${firstLine(attempt.message)}` : '…'}`, 2500)
      }
      try {
        const result = await api.repo.commit(options)
        const stored = result?.commit_log || {}
        const files = stored.files || result?.files || []
        const entry = {
          ...attempt,
          ...stored,
          status: 'success',
          finished_at: stored.finished_at || now(),
          commit: stored.commit || result?.commit || '',
          short_commit: stored.short_commit || result?.short_commit || '',
          files,
          file_count: files.length
        }
        commit('clearRunning', attempt.id)
        commit('upsertAttempt', entry)
        if (notify() && typeof toast.success === 'function') {
          const sha = shortSha(entry.short_commit || entry.commit)
          toast.success(
            `Commit ${sha || 'done'} on ${entry.branch || 'the repository'}`,
            5000
          )
        }
        dispatch('load', { api })
        return result
      } catch (error) {
        const message = detailOf(error)
        commit('clearRunning', attempt.id)
        commit('upsertAttempt', { ...attempt, status: 'failed', finished_at: now(), error: message })
        if (notify() && typeof toast.error === 'function') {
          toast.error(`Commit failed: ${message}`, 9000)
        }
        throw error
      }
    }
  }
)
