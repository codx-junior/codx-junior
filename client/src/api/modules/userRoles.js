/**
 * User role management API module.
 *
 * Thin client over `/api/user-roles` (see `codx/junior/api/user_roles.py`).
 * A role is the profile of an account: the product surfaces it may use, the
 * agent tools the assistant may call for it, the profiles it may talk to and
 * its limits (see `codx/junior/security/user_roles.py`).
 *
 * `GET /api/user-roles` is admin only; `GET /api/user-roles/me` is available to
 * every authenticated account and is what the shell reads to hide a section the
 * backend refuses.
 */

const BASE = '/api/user-roles'

export const userRolesModule = (API) => ({
  /**
   * Full catalogue plus the feature registry, for the management screen.
   *
   * @returns {Promise<{
   *   roles: Object[],
   *   builtin_ids: string[],
   *   default_role: string,
   *   active_features: string[],
   *   features: {area: string, features: Object[]}[],
   *   tools: {delegation: string[], autonomy: string[]}
   * }>}
   */
  catalog() {
    return API.get(BASE)
  },

  /**
   * The role of the signed-in account, already intersected with the
   * installation preset (so `features` is exactly what the API will accept).
   */
  mine() {
    return API.get(`${BASE}/me`)
  },

  /** One role of the catalogue. */
  get(roleId) {
    return API.get(`${BASE}/${encodeURIComponent(roleId)}`)
  },

  /**
   * Create a role.
   * @param {Object} payload - `{id, name, description, features, tools, chat, limits}`
   */
  create(payload) {
    return API.post(BASE, payload)
  },

  /** Replace a role (built-in roles included: the edit overrides the shipped one). */
  update(roleId, payload) {
    return API.put(`${BASE}/${encodeURIComponent(roleId)}`, payload)
  },

  /** Delete a custom role. A built-in role must be reset instead. */
  remove(roleId) {
    return API.delete(`${BASE}/${encodeURIComponent(roleId)}`)
  },

  /** Drop the stored override of a built-in role and return it as shipped. */
  reset(roleId) {
    return API.post(`${BASE}/${encodeURIComponent(roleId)}/reset`, {})
  },

  /**
   * Give a role to an account.
   * @param {string} roleId
   * @param {string} username
   */
  assign(roleId, username) {
    return API.post(`${BASE}/${encodeURIComponent(roleId)}/assign`, { username })
  }
})
