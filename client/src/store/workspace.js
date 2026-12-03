import { getterTree, mutationTree, actionTree } from 'typed-vuex'
import { $storex } from '.'
import { API } from '../api/api'

export const namespaced = true

// Shared in-flight load so the router guard and the shell do not race.
let contextPromise = null
let contextPromiseProjectId = ''

const STORAGE_KEY = 'codx.workspace.project'

/**
 * Project-rooted workspace state.
 *
 * The PROJECT is the root of the product: a project that owns linked projects
 * behaves exactly like a company did. Everything a project screen needs is
 * therefore resolved from the project's own context
 * (`GET /api/projects/{id}/context`, see `codx/junior/project/context.py`):
 *
 * • `scope_project_ids` — the projects this one owns (itself, its descendants
 *   and the projects linked to it). It is the isolation boundary: nothing
 *   outside it is ever listed, switched to or reported.
 * • `projects` — descriptors of those projects (role, description, team).
 * • `teams` / `missions` / `spaces` / `members` — the content that belongs to
 *   them, already filtered server-side by the same boundary.
 *
 * The company store survives as a compatibility facade for the company screens
 * that are still being migrated; it reads its visibility from here, so there is
 * exactly one authority on "which projects can I see".
 */
export const state = () => ({
  /** Project whose context is loaded. */
  projectId: '',
  /** Last context payload received from the server. */
  context: null,
  loaded: false,
  loading: false,
  error: null
})

export const getters = getterTree(state, {
  /** The project the workspace is rooted in. */
  activeProjectId: (state) =>
    String(state.projectId || state.context?.context_project_id || ''),

  /** Descriptor of the root project. */
  contextProject: (state) => state.context?.project || null,

  /** True once a context has been received. */
  hasContext: (state) => Boolean(state.context),

  /**
   * The isolation boundary: the projects this one owns.
   *
   * While no context has been loaded the answer is the active project alone —
   * never "every project". A missing payload must never widen the scope.
   */
  scopeProjectIds: (state) => {
    const scope = state.context?.scope_project_ids
    if (Array.isArray(scope) && scope.length) return scope.map(String)
    const active = String(state.projectId || '')
    return active ? [active] : []
  },

  /** Alias kept for the screens that still read the company-era name. */
  visibleProjectIds: (state, getters) => getters.scopeProjectIds,

  /** The root of the context is the project itself. */
  rootProjectIds: (state, getters) => {
    const roots = state.context?.root_project_ids
    if (Array.isArray(roots) && roots.length) return roots.map(String)
    const active = getters.activeProjectId
    return active ? [active] : []
  },

  childProjectIds: (state) =>
    (state.context?.child_project_ids || []).map(String),

  linkedProjectIds: (state) =>
    (state.context?.linked_project_ids || []).map(String),

  /** Project descriptors of the scope (already filtered server-side). */
  projects: (state) => state.context?.projects || [],

  /** The real project objects of the scope, ready for the UI. */
  projectsInScope: (state, getters) => {
    const all = $storex.projects?.allProjects || []
    const allowed = new Set(getters.scopeProjectIds)
    if (!allowed.size) return []
    return all.filter(project => allowed.has(String(project.project_id)))
  },

  childProjects: (state) => state.context?.child_projects || [],

  linkedProjects: (state, getters) => {
    const contextProjects = state.context?.linked_projects
    if (Array.isArray(contextProjects) && contextProjects.length) {
      return contextProjects
    }
    const descriptors = new Map(
      (state.context?.projects || []).map(project => [String(project.project_id), project])
    )
    return getters.linkedProjectIds
      .map(id => descriptors.get(String(id)))
      .filter(Boolean)
  },

  teams: (state) => state.context?.teams || [],
  missions: (state) => state.context?.missions || [],
  spaces: (state) => state.context?.spaces || [],
  members: (state) => state.context?.members || [],

  /** Company document that still holds the content, if any. */
  companyId: (state) => String(state.context?.company_id || ''),

  /**
   * The dashboard payload the workspace screens render.
   *
   * It travels with the project context (built from the project's OWN document
   * and filtered by its isolation scope), so a screen never fetches
   * `GET /api/companies/{id}/snapshot` to address a document by id.
   */
  snapshot: (state) => state.context?.snapshot || null,

  canSeeProject: (state, getters) => (projectId) =>
    getters.scopeProjectIds.includes(String(projectId || ''))
})

export const mutations = mutationTree(state, {
  setProjectId(state, projectId) {
    state.projectId = String(projectId || '')
  },
  setContext(state, context) {
    state.context = context || null
  },
  setLoaded(state, value) {
    state.loaded = !!value
  },
  setLoading(state, value) {
    state.loading = !!value
  },
  setError(state, error) {
    state.error = error || null
  }
})

function rememberProject(projectId) {
  try {
    localStorage.setItem(STORAGE_KEY, String(projectId || ''))
  } catch {
    // Storage is optional (private mode): the URL is the other source of truth.
  }
}

function rememberedProject() {
  try {
    return localStorage.getItem(STORAGE_KEY) || ''
  } catch {
    return ''
  }
}

export const actions = actionTree(
  { state, getters, mutations },
  {
    async init() {
      // The context belongs to a project: it is loaded when one becomes active.
    },

    /**
     * Load the context of one project.
     *
     * @param {Object} payload
     * @param {String} payload.projectId Project id or name (defaults to the
     *   project the workspace is already rooted in).
     * @param {Boolean} payload.force Reload even when a context is cached.
     * @returns {Promise<Object|null>} The context payload.
     */
    async load({ state }, payload = {}) {
      const projectId = String(payload.projectId || state.projectId || '').trim()
      if (!projectId) return null
      if (
        !payload.force
        && state.context
        && String(state.projectId) === projectId
      ) {
        return state.context
      }
      mutations.setLoading(state, true)
      mutations.setError(state, null)
      try {
        const context = await API.projects.context(projectId, {
          includeContent: payload.includeContent !== false
        })
        if (!context) {
          mutations.setError(state, `No context for project "${projectId}"`)
          return null
        }
        mutations.setProjectId(state, context.context_project_id || projectId)
        mutations.setContext(state, context)
        mutations.setLoaded(state, true)
        rememberProject(context.context_project_id || projectId)
        return context
      } catch (error) {
        mutations.setError(state, error?.message || String(error))
        return null
      } finally {
        mutations.setLoading(state, false)
      }
    },

    /**
     * Root the workspace in one project and load its context.
     *
     * A project switch must not leak the previous project's content, so the
     * cached context is dropped before the request starts.
     */
    async select({ state }, payload = {}) {
      const projectId = String(
        typeof payload === 'string' ? payload : payload?.projectId || ''
      ).trim()
      if (!projectId) return null
      const changed = String(state.projectId) !== projectId
      if (changed) {
        mutations.setProjectId(state, projectId)
        mutations.setContext(state, null)
        mutations.setLoaded(state, false)
      }
      return $storex.workspace.load({ projectId, force: changed })
    },

    /**
     * Load the context of the active project when one is known.
     *
     * The router calls this before resolving a project URL: it must not need a
     * company round-trip to know which projects are reachable.
     */
    async ensureLoaded({ state }) {
      const projectId = String(
        state.projectId || $storex.projects?.activeProject?.project_id || ''
      ).trim()
      if (!projectId) return null
      if (state.loaded && String(state.projectId) === projectId && state.context) {
        return state.context
      }
      if (contextPromise && contextPromiseProjectId === projectId) {
        return contextPromise
      }
      contextPromiseProjectId = projectId
      contextPromise = $storex.workspace
        .load({ projectId })
        .finally(() => {
          contextPromise = null
          contextPromiseProjectId = ''
        })
      return contextPromise
    },

    /** Reload the active context (after a link/team change). */
    async refresh({ state }) {
      const projectId = String(state.projectId || '')
      if (!projectId) return null
      return $storex.workspace.load({ projectId, force: true })
    },

    /**
     * Remember the project of the previous session so `/` lands where the user
     * left off. Replaces the company-keyed `lastActiveProject:<companyId>`.
     */
    rememberProject(_, projectId) {
      if (projectId) rememberProject(projectId)
    },

    reset({ state }) {
      mutations.setProjectId(state, '')
      mutations.setContext(state, null)
      mutations.setLoaded(state, false)
      mutations.setError(state, null)
    }
  }
)

export { rememberedProject, STORAGE_KEY as WORKSPACE_PROJECT_STORAGE_KEY }
