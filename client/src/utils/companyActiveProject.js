/**
 * @deprecated Use `@/utils/activeProject`.
 *
 * The company is no longer the root of the product: the project owns its linked
 * projects, so the active-project memory is keyed by the workspace (one project
 * context) instead of by a company id. This module is kept only so the company
 * screens that are still being migrated keep importing a stable name; the
 * implementation lives in `activeProject.js` (one rule, one place).
 */

import { activeProjectKey, resolveActiveProject } from './activeProject.js'

/**
 * localStorage key of the last active project.
 *
 * The company id is accepted for backwards compatibility and ignored: there is
 * one workspace memory now, because the scope itself comes from the project.
 *
 * @param {String} [_companyId] Ignored legacy argument.
 * @returns {String} The workspace project key.
 */
export function companyActiveProjectKey(_companyId) {
  return activeProjectKey()
}

/**
 * Company-era adapter over :func:`resolveActiveProject`.
 *
 * @param {Array} projects Every discovered project.
 * @param {Object} options Company-era options (`visibleProjectIds`,
 *   `linkedProjectIds`) or the project-era ones (`scopeProjectIds`,
 *   `rootProjectId`).
 * @returns {{project: Object|null, changed: Boolean, valid: Boolean}}
 */
export function resolveCompanyActiveProject(projects, options = {}) {
  return resolveActiveProject(projects, {
    ...options,
    scopeProjectIds: options.scopeProjectIds || options.visibleProjectIds,
    rootProjectId: options.rootProjectId || (options.linkedProjectIds || [])[0] || ''
  })
}
