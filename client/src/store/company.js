import { getterTree, mutationTree, actionTree } from 'typed-vuex'
import { $storex } from '.'
import { API } from '../api/api'

export const namespaced = true

// Shared in-flight load so the router guard and the shell do not race.
let loadPromise = null

const STORAGE_KEY = 'codx.company.slug'

/**
 * Company store — DEPRECATED COMPATIBILITY FACADE.
 *
 * The PROJECT is the root of the product now (see `store/workspace.js`): a
 * project owns its linked projects, so the company document is no longer the
 * authority on *which projects exist*. This store survives only for the company
 * screens that are still being migrated (`views/CompanyView.vue`, the wizard and
 * the company settings panels), which render a company document and its
 * snapshot.
 *
 * The scope getters (`visibleProjectIds`, `rootProjectIds`, `companyProjects`,
 * `linkedProjects`, `linkedProjectIds`, `hasProject`) NO LONGER read the company
 * document when a project context is loaded: they delegate to the workspace
 * store, which is bounded by the project's isolation scope. That keeps one
 * authority on visibility — a project picker can never fall back to the
 * installation-wide employee catalogue of the default company.
 *
 * The document state below (`companies`, `activeId`, `snapshot`) is what the
 * remaining company screens render. It is read by `CompanyView` only; routing,
 * the shell and every project screen use `$storex.workspace`.
 */
export const state = () => ({
  companies: [],
  activeId: '',
  snapshot: null,
  loaded: false,
  loading: false,
  error: null
})

/** True when a project context is loaded, so the workspace owns the scope. */
function scopedByProject() {
  return Boolean($storex.workspace?.hasContext)
}

/**
 * The dashboard payload of the project the workspace is rooted in.
 *
 * The server builds it from the project's OWN document and filters it by the
 * project's isolation scope, which is what lets the screens render it without
 * addressing a company document by id (`GET /api/companies/{id}/snapshot`).
 *
 * @param {string} [companyId] Only answer when it is the workspace document.
 * @returns {Object|null} The snapshot, or null when there is no context.
 */
function contextSnapshot(companyId) {
  const contextCompanyId = String($storex.workspace?.companyId || '')
  if (!contextCompanyId) return null
  if (companyId && contextCompanyId !== String(companyId)) return null
  return $storex.workspace?.context?.snapshot || null
}

export const getters = getterTree(state, {
  /** The context payload of the project the workspace is rooted in. */
  context: () => $storex.workspace?.context || null,

  activeCompany: (state) =>
    state.companies.find(company => company.id === state.activeId) ||
    state.companies.find(company => company.is_default) ||
    state.companies[0] ||
    null,

  defaultCompany: (state) =>
    state.companies.find(company => company.is_default) || state.companies[0] || null,

  activeSlug: (state) => {
    const company = state.companies.find(item => item.id === state.activeId) ||
      state.companies.find(item => item.is_default) ||
      state.companies[0]
    return company?.slug || ''
  },

  activeRole: (state) => {
    if ($storex.users?.isAdmin) return 'admin'
    const company = state.companies.find(item => item.id === state.activeId)
    return (API.user?.companies || [])
      .find(item => item.company_id === (company?.id || state.activeId))?.role || ''
  },

  canManage: (state, getters) =>
    ['admin', 'manager'].includes(getters.activeRole),

  canAdmin: (state, getters) => getters.activeRole === 'admin',

  /**
   * Effective project visibility.
   *
   * With a project context loaded this is the project's isolation scope — the
   * server already answered "which projects do I own". Without one (login,
   * project picker, company dashboard on a fresh install) it falls back to the
   * company document, which is the bootstrap catalogue.
   */
  visibleProjectIds: (state) => {
    if (scopedByProject()) {
      return ($storex.workspace.visibleProjectIds || []).map(String)
    }
    if (Array.isArray(state.snapshot?.visible_project_ids)) {
      return state.snapshot.visible_project_ids.map(String)
    }
    const allProjects = $storex.projects?.allProjects || []
    const company = state.companies.find(item => item.id === state.activeId) ||
      state.companies.find(item => item.is_default) ||
      state.companies[0]
    if (company?.all_projects) return allProjects.map(project => String(project.project_id))
    const linked = (company?.project_ids || []).map(String)
    const children = (state.snapshot?.child_projects || []).map(item => String(item.project_id))
    return [...new Set([...linked, ...children])]
  },

  rootProjectIds: (state) => {
    if (scopedByProject()) {
      return ($storex.workspace.rootProjectIds || []).map(String)
    }
    if (Array.isArray(state.snapshot?.root_project_ids)) {
      return state.snapshot.root_project_ids.map(String)
    }
    const company = state.companies.find(item => item.id === state.activeId) ||
      state.companies.find(item => item.is_default) ||
      state.companies[0]
    if (company?.all_projects) {
      return ($storex.projects?.allProjects || [])
        .filter(project => !project.parentProject)
        .map(project => String(project.project_id))
    }
    return (company?.project_ids || []).map(String)
  },

  /**
   * Projects the advanced workspace may list.
   *
   * With a project context this is the isolation scope; otherwise the company
   * catalogue, and only while nothing is loaded the full discovery list
   * (login/bootstrap).
   */
  companyProjects: (state, getters) => {
    const allProjects = $storex.projects?.allProjects || []
    if (scopedByProject()) return $storex.workspace.projectsInScope || []
    if (!state.loaded && !state.companies.length) return allProjects
    const visible = new Set(getters.visibleProjectIds)
    return allProjects.filter(project => visible.has(String(project.project_id)))
  },

  /**
   * Projects *defined* by the context: the direct links shown in the Projects
   * section. With a project context loaded it is the server-filtered list of the
   * project's own scope, in the shape the company screens already render.
   */
  linkedProjects: (state, getters) => {
    if (scopedByProject()) {
      return ($storex.workspace.projects || []).map(project => ({
        ...project,
        project_id: String(project.project_id),
        project_name: project.project_name || project.name || String(project.project_id),
        name: project.name || project.project_name,
        available: true
      }))
    }
    const snapshotProjects = state.snapshot?.projects
    if (Array.isArray(snapshotProjects)) {
      const seen = new Set()
      return snapshotProjects
        .filter(project => {
          const id = String(project?.project_id || '')
          if (!id || seen.has(id)) return false
          seen.add(id)
          return true
        })
        .map(project => ({
          ...project,
          project_id: String(project.project_id),
          project_name: project.name || project.discovered_name || String(project.project_id)
        }))
    }
    const allProjects = $storex.projects?.allProjects || []
    const company = state.companies.find(item => item.id === state.activeId) ||
      state.companies.find(item => item.is_default) ||
      state.companies[0]
    if (company?.all_projects) return allProjects
    const linked = new Set((company?.project_ids || []).map(String))
    return allProjects.filter(project => linked.has(String(project.project_id)))
  },

  linkedProjectIds: (state, getters) =>
    (getters.linkedProjects || []).map(project => String(project.project_id)),

  hasProject: (state, getters) => (projectId) =>
    getters.visibleProjectIds.includes(String(projectId || ''))
})

export const mutations = mutationTree(state, {
  setCompanies(state, companies) {
    state.companies = Array.isArray(companies) ? companies : []
  },
  setActiveId(state, companyId) {
    state.activeId = companyId || ''
  },
  setSnapshot(state, snapshot) {
    state.snapshot = snapshot || null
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

export const actions = actionTree(
  { state, getters, mutations },
  {
    async init() {
      // Companies are loaded after the user is known (see ensureLoaded).
    },

    async ensureLoaded({ state }) {
      if (state.loaded) return state.companies
      // The project is the root: when a project context exists, the screens edit
      // the PROJECT's own document and the installation catalogue is never read.
      if ($storex.workspace?.projectId || $storex.projects?.activeProject?.project_id) {
        await $storex.company.bindToProject().catch(() => null)
        if (state.loaded) return state.companies
      }
      if (!loadPromise) {
        loadPromise = $storex.company.loadCompanies().finally(() => {
          loadPromise = null
        })
      }
      return loadPromise
    },

    /**
     * Point the company screens at the PROJECT's own document.
     *
     * The screens (teams, missions, portfolio, members) survive the cleanup,
     * but they are re-homed: what they render and edit is the content container
     * of the active project (`<project>/.codx/company`), never the
     * installation-wide catalogue. The catalog is not touched, so switching to
     * another project cannot leave its document behind.
     *
     * @param {Object} [payload] `{ projectId }`; defaults to the active project.
     * @returns {Promise<Object|null>} The project document snapshot.
     */
    async bindToProject({ state }, payload = {}) {
      const projectId = String(
        payload?.projectId ||
        $storex.workspace?.projectId ||
        $storex.projects?.activeProject?.project_id ||
        ''
      ).trim()
      if (projectId) {
        await $storex.workspace?.load?.({ projectId }).catch(() => null)
      }
      const companyId = String($storex.workspace?.companyId || '')
      if (!companyId) {
        // No project container (fresh install, no project): the screens have
        // nothing to render and must not fall back to the catalogue.
        mutations.setCompanies(state, [])
        mutations.setActiveId(state, '')
        mutations.setSnapshot(state, null)
        mutations.setLoaded(state, true)
        return null
      }
      if (state.activeId === companyId && state.loaded) return state.snapshot
      const context = $storex.workspace?.context || {}
      const project = context.project || {}
      mutations.setCompanies(state, [
        {
          id: companyId,
          name: project.project_name || projectId || companyId,
          slug: String(project.project_name || companyId),
          is_default: false,
          all_projects: false,
          project_id: String(context.context_project_id || projectId || ''),
          project_ids: (context.scope_project_ids || []).map(String)
        }
      ])
      mutations.setLoaded(state, true)
      return $storex.company.select({ companyId, skipList: true })
    },

    async loadCompanies({ state }) {
      if (!$storex.api.user) return []
      // PROJECT ISOLATION: inside a project there is exactly ONE document to
      // show — the project's own. Reading the catalogue is what used to
      // enumerate the containers of the whole installation.
      if ($storex.workspace?.projectId) {
        await $storex.company.bindToProject().catch(() => null)
        mutations.setLoaded(state, true)
        return state.companies
      }
      mutations.setLoading(state, true)
      mutations.setError(state, null)
      try {
        const companies = await API.companies.list()
        mutations.setCompanies(state, companies)
        const remembered = (() => {
          try { return localStorage.getItem(STORAGE_KEY) || '' } catch { return '' }
        })()
        const candidate =
          companies.find(company => company.id === state.activeId) ||
          companies.find(company => company.slug === remembered) ||
          companies.find(company => company.is_default) ||
          companies[0]
        if (candidate && candidate.id !== state.activeId) {
          await $storex.company.select({ companyId: candidate.id, skipList: true })
        }
        mutations.setLoaded(state, true)
        return companies
      } catch (error) {
        mutations.setError(state, error?.message || String(error))
        return state.companies
      } finally {
        mutations.setLoading(state, false)
      }
    },

    async select({ state }, payload) {
      const companyId = typeof payload === 'string' ? payload : payload?.companyId
      const skipList = typeof payload === 'object' && payload !== null
        ? Boolean(payload.skipList)
        : false
      if (!companyId) return null
      if (!skipList && !$storex.workspace?.projectId) {
        const companies = await API.companies.list()
        mutations.setCompanies(state, companies)
      }
      mutations.setActiveId(state, companyId)
      const company = state.companies.find(item => item.id === companyId)
      if (company?.slug) {
        try { localStorage.setItem(STORAGE_KEY, company.slug) } catch { /* noop */ }
      }
      // PROJECT ISOLATION: the payload of the project's document travels with
      // the project context, already scoped server-side. Only a request without
      // a project context (login / bootstrap) asks the snapshot route.
      const scopedSnapshot = contextSnapshot(companyId)
      if (scopedSnapshot) {
        mutations.setSnapshot(state, scopedSnapshot)
        $storex.planning?.reset?.()
        return scopedSnapshot
      }
      try {
        const snapshot = await API.companies.snapshot(companyId)
        mutations.setSnapshot(state, snapshot)
        // A company switch must not leak the previous company's Follow-up data.
        $storex.planning?.reset?.()
        return snapshot
      } catch (error) {
        mutations.setError(state, error?.message || String(error))
        return null
      }
    },

    async selectBySlug({ state }, payload) {
      const slug = typeof payload === 'string' ? payload : payload?.slug
      const skipList = typeof payload === 'object' && payload !== null
        ? Boolean(payload.skipList)
        : false
      if (!slug) return null
      if (!state.loaded || skipList) {
        const companies = await API.companies.list()
        mutations.setCompanies(state, companies)
      }
      const company = state.companies.find(item => item.slug === slug)
      if (!company) return null
      return $storex.company.select({ companyId: company.id, skipList: true })
    },

    async refresh({ state }) {
      if ($storex.workspace?.projectId) {
        // The document belongs to the project: reload it through the project
        // context and re-bind, instead of re-reading the catalogue.
        await $storex.workspace.refresh().catch(() => null)
        return $storex.company.bindToProject().catch(() => null)
      }
      if (!state.activeId) return
      // A company-level edit (name, slug, logo…) changes the summary list, not
      // only the snapshot: reload it too or the switcher, the sidebar header and
      // the remembered slug keep showing the previous company name until a full
      // page reload.
      const companies = await API.companies.list().catch(() => state.companies)
      if (Array.isArray(companies)) mutations.setCompanies(state, companies)
      await $storex.company.select({ companyId: state.activeId, skipList: true })
    },

    async setAllProjects({ state }, value) {
      if (!state.activeId) return null
      await API.companies.update(state.activeId, { all_projects: !!value })
      await $storex.company.refresh()
      return state.snapshot
    },

    reset({ state }) {
      mutations.setActiveId(state, '')
      mutations.setSnapshot(state, null)
      mutations.setLoaded(state, false)
    }
  }
)
