import { getterTree, mutationTree, actionTree } from 'typed-vuex'
import { $storex } from '.'
import {
  addWorkingProject as withWorkingProject,
  normalizeWorkingProjects,
  readWorkingProjects,
  removeWorkingProject as withoutWorkingProject,
  writeWorkingProjects
} from '../utils/harnessProjects'

/**
 * Harness mode store: the DSH-like session list and the selected session.
 *
 * A session is a normal codx-junior task chat (the backend creates it on the
 * project's Harness board and appends the harness contract). The chat document
 * returned by the session endpoint is registered in the regular chats store, so
 * streamed message events keep updating it in place — harness mode is a lens,
 * not a second conversation store.
 *
 * `codx-junior-harness` is intentionally a REST store: the run state that needs
 * low latency (messages, tool events) already travels on the chat socket.
 */

export const namespaced = true

const inflightSessions = {}
const inflightDetails = {}

function harnessApi() {
  const project = $storex.projects?.activeProject
  return project?.$api || $storex.api
}

/**
 * API of ONE project, addressed by id.
 *
 * Harness mode runs in the ACTIVE project and in every WORKING project the
 * composer selector added (a child project, typically). Each project carries
 * its own API — built with its own `codx_path` — so a ticket of a child project
 * runs against that project's checkout and never against the active one.
 *
 * @param {string} [projectId] - Project id ('' = the active project).
 * @returns {object} The project API.
 */
function apiForProjectId(projectId = '') {
  const id = String(projectId || '').trim()
  if (!id) return harnessApi()
  const project = $storex.projects?.allProjectsById?.[id]
  return project?.$api || harnessApi()
}

/** Project a loaded session belongs to (the store tags it on load). */
function projectIdOfSession(state, sessionId) {
  const id = String(sessionId || '').trim()
  if (!id) return ''
  const session = (state.sessions || []).find(item => String(item.session_id) === id)
  return String(session?.project_id || '').trim()
}

/** Active project id, the default owner of every harness operation. */
function activeProjectId() {
  return String($storex.projects?.activeProject?.project_id || '').trim()
}

/**
 * Socket event the harness service broadcasts whenever the session list
 * changes (created / updated / removed). Keep in sync with
 * `api/codx/junior/harness/session_events.py`.
 */
export const HARNESS_SESSIONS_EVENT = 'codx-junior-harness-sessions'

/**
 * Coarse-change coalescing: a `changed` event (no summary shipped) answers
 * with ONE list request, never one per event.
 */
const SESSION_RELOAD_DEBOUNCE = 900
let sessionsReloadTimer = null

/**
 * Whether a project's sessions belong to the list this client shows.
 *
 * The harness list holds the ACTIVE project plus the working ones. A session
 * event is a BROADCAST, so it reaches every open client, including a tab
 * working on another project: only sessions of these projects may enter the
 * cached list. An event without a resolvable project is accepted (the coarse
 * fallback reloads the list anyway).
 *
 * @param {object} state - Harness store state (carries `workingProjects`).
 * @param {string} projectId - Project the event belongs to.
 * @returns {boolean} Whether the event concerns this client's list.
 */
function inSessionScope(state, projectId) {
  const id = String(projectId || '').trim()
  if (!id) return true
  const scope = [activeProjectId(), ...(state.workingProjects || []).map(String)]
  return scope.filter(Boolean).includes(id)
}

/** Project a socket event belongs to, resolved from its `codx_path`. */
function projectIdOfCodxPath(codxPath) {
  const path = String(codxPath || '').trim()
  if (!path) return ''
  const found = ($storex.projects?.allProjects || []).find(
    project => String(project?.codx_path || '').trim() === path
  )
  return String(found?.project_id || '').trim()
}

function errorMessage(error) {
  return error?.response?.data?.detail ||
    error?.response?.data?.message ||
    error?.message ||
    String(error)
}

export const state = () => ({
  sessions: [],
  // Session detail by id: `{ session, chat, metrics, workspace, diff, files, run, audit }`.
  details: {},
  activeSessionId: '',
  // Monotonic token bumped by `startNewSession` ("New chat" launchers). An
  // already mounted harness view watches it to drop the selected session AND the
  // `?session=` query, so the composer is shown instead of the last visit.
  newSessionRequest: 0,
  // Projects the harness works in BESIDES the active one: the working projects
  // picked with the composer selector. Ids only (the project objects come from
  // the projects store) and persisted per active project.
  workingProjects: [],
  loadingSessions: false,
  loadingSession: false,
  error: null,
  loaded: false,
  lastLoadedAt: 0
})

export const getters = getterTree(state, {
  /** Session summary by id (from the list or from a loaded detail). */
  sessionById: state => (id) => {
    if (!id) return null
    return state.details[id]?.session ||
      state.sessions.find(session => session.session_id === id) ||
      null
  },
  /** Detail of the selected session, when loaded. */
  activeSession: state => (
    state.activeSessionId ? state.details[state.activeSessionId] || null : null
  ),
  /** Chat of the selected session, when loaded. */
  activeChat: (state, getters) => getters.activeSession?.chat || null,
  /** Number of sessions currently running (sidebar badge). */
  runningCount: state => state.sessions.filter(session => session.phase === 'running').length
})

export const mutations = mutationTree(state, {
  setSessions(state, sessions) {
    state.sessions = Array.isArray(sessions) ? sessions : []
    state.loaded = true
    state.lastLoadedAt = Date.now()
  },
  upsertSession(state, session) {
    if (!session?.session_id) return
    const index = state.sessions.findIndex(item => item.session_id === session.session_id)
    if (index === -1) {
      state.sessions = [session, ...state.sessions]
      return
    }
    state.sessions.splice(index, 1, { ...state.sessions[index], ...session })
  },
  /**
   * Drop sessions from the cached list (archived on any client).
   *
   * The list is the left bar of every open tab: an archive made in another tab
   * arrives as a `removed` socket event and the row has to go away here too.
   */
  removeSessions(state, sessionIds) {
    const ids = new Set((sessionIds || []).map(id => String(id || '')).filter(Boolean))
    if (!ids.size) return
    state.sessions = state.sessions.filter(item => !ids.has(String(item.session_id)))
    if (ids.has(String(state.activeSessionId))) state.activeSessionId = ''
    Object.keys(state.details).forEach(id => {
      if (ids.has(String(id))) delete state.details[id]
    })
  },
  setDetail(state, detail) {
    if (!detail?.session?.session_id) return
    state.details = {
      ...state.details,
      [detail.session.session_id]: detail
    }
    const index = state.sessions.findIndex(item => item.session_id === detail.session.session_id)
    if (index === -1) state.sessions = [detail.session, ...state.sessions]
    else state.sessions.splice(index, 1, { ...state.sessions[index], ...detail.session })
  },
  setActiveSessionId(state, sessionId) {
    state.activeSessionId = sessionId || ''
  },
  /**
   * Forget the selected session and announce the "new chat" intent.
   *
   * Clearing the id alone is enough for a view that is not mounted yet (it
   * renders the composer); the token is what an already mounted view watches to
   * also drop the `?session=` query and stop re-selecting on a later remount.
   */
  requestNewSession(state) {
    state.activeSessionId = ''
    state.newSessionRequest += 1
  },
  setLoadingSessions(state, loading) {
    state.loadingSessions = !!loading
  },
  setLoadingSession(state, loading) {
    state.loadingSession = !!loading
  },
  setError(state, error) {
    state.error = error || null
  },
  /** Replace the working projects of the active project. */
  setWorkingProjects(state, projectIds) {
    state.workingProjects = normalizeWorkingProjects(projectIds, activeProjectId())
  },
  reset(state) {
    state.sessions = []
    state.details = {}
    state.activeSessionId = ''
    state.error = null
    state.loaded = false
    state.lastLoadedAt = 0
    // Working projects belong to the active project: switching it drops them.
    state.workingProjects = []
  }
})

export const actions = actionTree(
  { state, getters, mutations },
  {
    /**
     * Load the harness sessions of the active project AND of the working ones.
     *
     * Every session is tagged with the project it came from: that is what the
     * sidebar uses to render one node per project and what tells the store which
     * API a follow-up/prompt/merge must use.
     *
     * @param {object} payload
     * @param {number} [payload.limit] - Max sessions per project (default 50).
     * @param {boolean} [payload.silent] - Do not toggle the loading flag (poll).
     */
    async loadSessions({ state, commit }, { limit = 50, silent = false } = {}) {
      const scopes = [activeProjectId(), ...(state.workingProjects || [])].filter(Boolean)
      const sources = scopes
        .map(id => ({ id, api: apiForProjectId(id) }))
        .filter(entry => entry.api?.harness?.sessions)
      if (!sources.length) return state.sessions
      if (inflightSessions.request) return inflightSessions.request
      if (!silent) commit('setLoadingSessions', true)
      commit('setError', null)
      const request = (async () => {
        try {
          const lists = await Promise.all(sources.map(async ({ id, api }) => {
            try {
              const payload = await api.harness.sessions({ limit })
              return (payload?.sessions || []).map(session => ({ ...session, project_id: id }))
            } catch (error) {
              // One unreachable working project must not empty the whole tree.
              return []
            }
          }))
          commit('setSessions', lists.flat())
          return state.sessions
        } catch (error) {
          commit('setError', errorMessage(error))
          return state.sessions
        } finally {
          commit('setLoadingSessions', false)
          delete inflightSessions.request
        }
      })()
      inflightSessions.request = request
      return request
    },

    /**
     * Load one session and register its chat document in the chats store.
     *
     * @param {object} payload
     * @param {string} payload.id - Session/chat id.
     * @param {boolean} [payload.silent] - Poll refresh.
     */
    async loadSession({ state, commit }, { id, silent = false } = {}) {
      if (!id) return null
      const api = apiForProjectId(projectIdOfSession(state, id))
      if (!api?.harness?.session) return null
      if (inflightDetails[id]) return inflightDetails[id]
      if (!silent) commit('setLoadingSession', true)
      const request = (async () => {
        try {
          const detail = await api.harness.session(id)
          commit('setError', null)
          commit('setDetail', detail)
          if (detail?.chat?.id && $storex.chats?.registerChatDocument) {
            $storex.chats.registerChatDocument(detail.chat)
          }
          return detail
        } catch (error) {
          commit('setError', errorMessage(error))
          return state.details[id] || null
        } finally {
          commit('setLoadingSession', false)
          delete inflightDetails[id]
        }
      })()
      inflightDetails[id] = request
      return request
    },

    /**
     * Create a session and select it.
     *
     * The backend persists the chat and the harness brief; the caller starts
     * the AI turn through the normal chat socket (`$storex.projects.chatWihProject`).
     */
    async createSession({ commit }, payload = {}) {
      // `project_id` selects the working project the ticket runs in (a child
      // project, typically). Without it the ticket runs in the active project.
      const projectId = String(payload.project_id || '').trim() || activeProjectId()
      const api = apiForProjectId(projectId)
      if (!api?.harness?.createSession) throw new Error('Harness API is not available')
      const session = await api.harness.createSession(payload)
      commit('setError', null)
      commit('upsertSession', { ...session, project_id: projectId })
      commit('setActiveSessionId', session.session_id)
      return session
    },

    /**
     * Run the WAITING messages of a session now, in parallel.
     *
     * A message written while the session is working is queued and processed
     * after the running turn; this bypasses that queue for the user that does
     * not want to wait (the `Run now` action of a waiting message).
     */
    async runNow({ state, commit }, { id, message_id } = {}) {
      const api = apiForProjectId(projectIdOfSession(state, id))
      if (!api?.harness?.runNow) throw new Error('Harness API is not available')
      const result = await api.harness.runNow(id, { message_id })
      commit('setError', null)
      return result
    },

    /**
     * Stop a session and RESET it so a new message can restart the work.
     *
     * A session only LOOKS busy when a message was queued and its background
     * turn never started, or when a turn was interrupted with its response left
     * open: the phase stays `running` and the header says "Working" while
     * nothing executes. The endpoint closes that stuck turn (and its durable
     * record), so the row returns to an idle phase and the next message starts a
     * fresh turn.
     *
     * @param {object} payload
     * @param {string} payload.id - Session/chat id.
     */
    async stopSession({ state, commit }, { id, reason = '' } = {}) {
      if (!id) return null
      const api = apiForProjectId(projectIdOfSession(state, id))
      if (!api?.harness?.stopSession) throw new Error('Harness API is not available')
      const detail = await api.harness.stopSession(id, { reason })
      commit('setError', null)
      if (detail?.session?.session_id) commit('setDetail', detail)
      return detail
    },

    /**
     * Append a follow-up message to a session, then start the turn.
     *
     * @returns {Promise<object| null>} The updated detail.
     */
    async promptSession(
      { state, commit },
      { id, content, profiles = [], model = null, attachments = [] } = {}
    ) {
      const api = apiForProjectId(projectIdOfSession(state, id))
      if (!api?.harness?.promptSession) throw new Error('Harness API is not available')
      const detail = await api.harness.promptSession(id, {
        content,
        profiles,
        model,
        attachments
      })
      commit('setError', null)
      commit('setDetail', detail)
      if (detail?.chat?.id && $storex.chats?.registerChatDocument) {
        $storex.chats.registerChatDocument(detail.chat)
      }
      return detail
    },

    /**
     * Merge the session worktree into its base branch and remove the worktree.
     *
     * The action has exactly those two side effects: the task branch is merged
     * and the worktree deleted. A conflict comes back as
     * `{status: 'conflict', conflicts: [...], message}` with the worktree kept,
     * so the user (or the assistant) resolves it and merges again.
     *
     * @param {object} payload - { id }
     * @returns {Promise<object|null>} The merge result.
     */
    async mergeSession({ state, commit }, { id } = {}) {
      const api = apiForProjectId(projectIdOfSession(state, id))
      if (!api?.harness?.mergeSession) throw new Error('Harness API is not available')
      const result = await api.harness.mergeSession(id)
      commit('setError', null)
      return result
    },

    /**
     * Archive sessions and drop them from the sidebar.
     *
     * The left bar groups the sessions per branch, so archiving is offered on
     * the branch node (every task of that branch) and on the project node
     * (the done tasks or every task).
     *
     * @param {object} payload
     * @param {string[]} [payload.sessionIds] - Explicit sessions.
     * @param {string} [payload.branch] - Every session bound to this branch.
     * @param {string} [payload.phase] - Only this phase (`done`).
     * @param {boolean} [payload.allSessions] - Every session of the project.
     * @returns {Promise<{archived: string[], count: number, failed: Array}>}.
     */
    async archiveSessions(
      { state, commit },
      { sessionIds = [], branch = '', phase = '', allSessions = false } = {}
    ) {
      // Explicit ids belong to the project of the first one; a branch/phase
      // archive is a project-node action and targets the active project.
      const api = apiForProjectId(projectIdOfSession(state, (sessionIds || [])[0]))
      if (!api?.harness?.archiveSessions) throw new Error('Harness API is not available')
      const result = await api.harness.archiveSessions({
        session_ids: sessionIds,
        branch,
        phase,
        all_sessions: allSessions
      })
      const archived = new Set((result?.archived || []).map(String))
      if (archived.size) {
        commit(
          'setSessions',
          state.sessions.filter(item => !archived.has(String(item.session_id)))
        )
        if (archived.has(String(state.activeSessionId))) commit('setActiveSessionId', '')
      }
      return result
    },

    /**
     * Apply one `codx-junior-harness-sessions` socket event.
     *
     * The server is the only writer: it announces a created/updated session
     * WITH the new summary, so the cached row is patched in place and the view
     * needs no request at all. `removed` carries the ids that left the list,
     * and a coarse `changed` (no summary) falls back to ONE debounced reload.
     *
     * @param {object} payload - { action, session, session_id, session_ids,
     *   codx_path, project_id }
     * @returns {boolean} Whether the payload was applied.
     */
    onSessionsEvent({ state, commit, dispatch }, payload = {}) {
      const action = String(payload.action || '').toLowerCase()
      const projectId = String(
        payload.project_id || projectIdOfCodxPath(payload.codx_path) || ''
      ).trim()
      // Another project's session never enters this client's tree.
      if (!inSessionScope(state, projectId)) return false
      const session = payload.session || null
      if (
        session?.session_id &&
        (action === 'created' || action === 'updated' || action === 'upserted')
      ) {
        commit('upsertSession', {
          ...session,
          project_id: projectId || session.project_id || ''
        })
        return true
      }
      const ids = [
        ...(payload.session_ids || []),
        payload.item?.session_id,
        payload.session_id
      ].filter(Boolean).map(String)
      if (action === 'removed' || action === 'deleted') {
        if (!ids.length) return dispatch('scheduleSessionsReload')
        commit('removeSessions', ids)
        return true
      }
      // Coarse change (or a payload we cannot apply): one debounced reload.
      return dispatch('scheduleSessionsReload')
    },

    /**
     * Coalesce coarse change events into ONE list request.
     *
     * Bursts are normal (several sessions finishing together, a batch archive),
     * so the request is deferred and dropped when one is already scheduled.
     */
    scheduleSessionsReload({ dispatch }) {
      if (sessionsReloadTimer) return false
      sessionsReloadTimer = setTimeout(() => {
        sessionsReloadTimer = null
        dispatch('loadSessions', { silent: true }).catch(() => {})
      }, SESSION_RELOAD_DEBOUNCE)
      return true
    },

    /** Select a session (without loading it). */
    selectSession({ commit }, sessionId) {
      commit('setActiveSessionId', sessionId || '')
    },

    /**
     * "New chat": open the harness view on the composer ("Into the Unknown").
     *
     * The launchers (left bar, sidebar menu, avatar menu, mobile menu) call this
     * before opening the app, so the workspace never reopens on the session the
     * user visited last.
     */
    startNewSession({ commit }) {
      commit('requestNewSession')
    },

    /**
     * Load the working projects stored for an active project.
     *
     * Called when the view mounts and whenever the active project changes: the
     * list belongs to the workspace, not to the page.
     */
    restoreWorkingProjects({ commit }, project) {
      const id = String(project || activeProjectId()).trim()
      const stored = readWorkingProjects(globalThis.localStorage, id)
      commit('setWorkingProjects', stored)
      return stored
    },

    /**
     * Add a project as a WORKING project (a new node in the left bar).
     *
     * This never changes the active project: the app keeps running around the
     * current workspace while the next ticket is created in the chosen one.
     */
    addWorkingProject({ state, commit }, project) {
      const next = withWorkingProject(state.workingProjects, project, activeProjectId())
      commit('setWorkingProjects', next)
      writeWorkingProjects(globalThis.localStorage, activeProjectId(), next)
      return next
    },

    /** Drop a working project node (the project itself is untouched). */
    removeWorkingProject({ state, commit }, project) {
      const next = withoutWorkingProject(state.workingProjects, project)
      commit('setWorkingProjects', next)
      writeWorkingProjects(globalThis.localStorage, activeProjectId(), next)
      return next
    },

    /** Clear the store (project switch / logout). */
    reset({ commit }) {
      commit('reset')
    }
  }
)
