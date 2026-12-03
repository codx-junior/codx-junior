/**
 * Project-rooted active-project resolution.
 *
 * The PROJECT is the root of the product. It used to be a workspace-mode
 * concept owned by a company ("the last project of company X"), which meant the
 * company document had to be loaded before the app could decide where to land.
 * The scope now comes from the project itself
 * (`GET /api/projects/{id}/context`), so the memory is keyed by project.
 *
 * These helpers are pure so the rule can be tested without a browser. The
 * stores own the side effects (activating/clearing the project).
 */

/** localStorage key of the project the workspace was last rooted in. */
export function activeProjectKey() {
  return 'codx.workspace.project'
}

/** localStorage key of the installation-wide last active project. */
export function lastActiveProjectKey() {
  return 'lastActiveProject'
}

/**
 * Resolve which project should be active.
 *
 * Order:
 *  1. the current active project, when it is inside the scope;
 *  2. the project the workspace used last (project memory);
 *  3. the installation's last active project, when it is inside the scope;
 *  4. the `codx-junior` project, when the scope contains it;
 *  5. the scope root itself;
 *  6. the first project of the scope.
 *
 * @param {Array} projects Every discovered project (full project objects).
 * @param {Object} options
 * @param {String} options.activeProjectId Currently active project id.
 * @param {Array} options.scopeProjectIds Projects this context owns.
 * @param {String} options.rememberedProjectId Last project of the workspace.
 * @param {String} options.lastProjectId Installation-wide last project.
 * @param {String} options.rootProjectId Root of the context (the project the
 *   workspace was entered from).
 * @param {String} options.defaultProjectName Preferred default project name.
 * @returns {{project: Object|null, changed: Boolean, valid: Boolean}}
 */
export function resolveActiveProject(projects, options = {}) {
  const all = (projects || []).filter(project => project?.project_id)
  const byId = new Map(all.map(project => [String(project.project_id), project]))
  const scopeIds = [...new Set(
    (options.scopeProjectIds || [])
      .map(id => String(id || ''))
      .filter(Boolean)
  )]
  const scope = new Set(scopeIds)
  const currentId = String(options.activeProjectId || '')
  const rememberedId = String(options.rememberedProjectId || '')
  const lastProjectId = String(options.lastProjectId || '')
  const rootProjectId = String(options.rootProjectId || '')

  // A cold load (restore) prefers the remembered project over whatever project
  // the server happened to leave active.
  if (options.preferRemembered) {
    for (const id of [rememberedId, lastProjectId, rootProjectId]) {
      if (id && scope.has(id) && byId.has(id)) {
        return { project: byId.get(id), changed: id !== currentId, valid: true }
      }
    }
  }

  if (currentId && scope.has(currentId)) {
    const project = byId.get(currentId) || null
    if (project) return { project, changed: false, valid: true }
  }

  for (const id of [rememberedId, lastProjectId, rootProjectId]) {
    if (id && scope.has(id) && byId.has(id)) {
      return { project: byId.get(id), changed: true, valid: true }
    }
  }

  const defaultName = String(options.defaultProjectName || 'codx-junior')
  const defaultProject = all.find(project =>
    String(project.project_name || '') === defaultName
    && scope.has(String(project.project_id))
  )
  if (defaultProject) {
    return { project: defaultProject, changed: true, valid: true }
  }

  for (const id of scopeIds) {
    if (byId.has(id)) {
      return { project: byId.get(id), changed: true, valid: true }
    }
  }

  // The scope has no project, or none of its projects is discovered.
  return {
    project: null,
    changed: Boolean(currentId) || all.length > 0,
    valid: false
  }
}
