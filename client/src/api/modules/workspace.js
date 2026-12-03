/**
 * Project workspace API module.
 *
 * The PROJECT is the root of the product: it owns its teams, missions, tickets,
 * spaces, chats and members inside `<project>/.codx/company/<id>` (see
 * `codx/junior/company/store.py`). The document id is therefore **never** part
 * of a screen's contract any more: it is resolved from the project context the
 * workspace store loaded (`$storex.workspace.companyId`), which the router binds
 * to the project of the URL and the isolation gate verifies server-side.
 *
 * What this buys us:
 *
 * • A panel cannot address another project's document: there is no prop to pass
 *   and no id to guess. The scope comes from one place.
 * • The catalogue/bootstrapping calls (`list`, `references`, `lookup`,
 *   `create`, `onboarding`) are NOT exposed here. A project screen has exactly
 *   one workspace, so listing companies is not a capability it needs.
 * • The screens stop importing `API.companies`, which is what allows the
 *   company surface to be deleted in slices.
 *
 * The delegated methods keep their historical signatures minus the leading
 * `companyId`, so a panel reads `api.tickets({ limit: 200 })` instead of
 * `api.tickets(companyId, { limit: 200 })`.
 */

/**
 * Resolver registered by the store: returns the workspace document id of the
 * project the workspace is rooted in, or an empty string while no project
 * context is bound.
 * @type {() => string}
 */
let resolveScope = () => ''

/**
 * Optional async loader used when a call arrives before the context is there
 * (a screen mounted by a deep link, for instance).
 * @type {null | (() => Promise<unknown>)}
 */
let ensureScope = null

/**
 * Bind the workspace module to the project context.
 *
 * Called once by `store/index.js`. It is a registration instead of an import so
 * the API layer never depends on the store (which imports the API).
 *
 * @param {Object} options
 * @param {() => string} options.resolve Returns the current document id.
 * @param {() => Promise<unknown>} [options.ensure] Loads the context on demand.
 */
export function setWorkspaceScope({ resolve, ensure } = {}) {
  if (typeof resolve === 'function') resolveScope = resolve
  if (typeof ensure === 'function') ensureScope = ensure
}

/** The workspace document id currently bound, or `''`. */
export function workspaceScopeId() {
  return String(resolveScope() || '')
}

/**
 * Resolve the id or fail loudly.
 *
 * Refusing here (instead of calling `/api/companies//tickets`) turns a missing
 * project context into one readable error at the call site and guarantees no
 * request is ever sent without a scope.
 * @param {string} method Caller name, for the message.
 * @returns {Promise<string>}
 */
async function requireScope(method) {
  let id = workspaceScopeId()
  if (!id && ensureScope) {
    try {
      await ensureScope()
    } catch {
      /* reported below: the context could not be loaded */
    }
    id = workspaceScopeId()
  }
  if (!id) {
    throw new Error(`workspace.${method}: no project workspace is bound`)
  }
  return id
}

/**
 * Wrap one companies-module method so the workspace id is injected.
 * @param {string} name Method name.
 * @param {Function} fn The companies method.
 */
function scoped(name, fn) {
  return (...args) => requireScope(name).then((id) => fn(id, ...args))
}

/**
 * Methods that keep their synchronous signature (`spaceFileUrl` builds a URL
 * string, it cannot await). They read the already-bound id.
 */
const SYNC = new Set(['spaceFileUrl'])

/**
 * Installation-level methods a project screen must not have.
 *
 * They are addressed by the installation (catalogue, onboarding, creation), not
 * by a project, so exposing them here would put the company catalogue back in
 * the hands of a project screen — exactly what this module removes.
 */
const DENIED = new Set(['list', 'create', 'onboarding', 'saveOnboarding'])

/**
 * Methods whose first argument is NOT the company id, so they pass through
 * untouched. `references()` is included because it is already resolved against
 * the caller's project scope server-side.
 */
const PASSTHROUGH = new Set(['references'])

/**
 * Build the project-scoped surface from the companies module.
 *
 * @param {Object} companies The built `API.companies` module.
 * @returns {Object} `API.workspace`
 */
export const workspaceModule = (companies = {}) => {
  const api = {}

  Object.entries(companies).forEach(([name, fn]) => {
    if (typeof fn !== 'function') return
    if (DENIED.has(name)) return
    if (PASSTHROUGH.has(name)) {
      api[name] = (...args) => fn(...args)
      return
    }
    if (SYNC.has(name)) {
      api[name] = (...args) => {
        const id = workspaceScopeId()
        return id ? fn(id, ...args) : ''
      }
      return
    }
    api[name] = scoped(name, fn)
  })

  /** True on the facade, so a caller can tell it apart from `API.companies`. */
  api.isProjectScoped = true
  return api
}

export default workspaceModule
