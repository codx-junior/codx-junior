/**
 * Harness WORKING projects.
 *
 * Harness mode used to switch the ACTIVE project when the composer selector
 * picked another one, which repainted the whole app around the new workspace.
 * A working project is the opposite: the active project keeps running the app
 * and the chosen project (a child project, typically) only becomes the project
 * the NEXT ticket runs in, and a node of the left bar.
 *
 * The list is stored per ACTIVE project (`codx-junior:harness-working-projects:
 * <activeProjectId>`), because working projects belong to a workspace, not to
 * the page: switching the active project must not carry them over.
 *
 * Dependency free on purpose: the rules below are unit tested
 * (`cd client && node --test tests/harnessProjects.test.mjs`).
 */

/** Prefix of the localStorage key holding the working projects of a project. */
export const WORKING_PROJECTS_KEY = 'codx-junior:harness-working-projects'

/**
 * Id of a project, accepting the project object or the bare id.
 *
 * @param {object|string} project - Project object or id.
 * @returns {string} The id, or '' when there is none.
 */
export function projectIdOf(project) {
  if (!project) return ''
  if (typeof project === 'string') return project.trim()
  return String(project.project_id || project.id || '').trim()
}

/**
 * Clean a list of working projects: ids only, no duplicates, active excluded.
 *
 * The active project is always the root of the harness tree, so keeping it in
 * the working list would render the same project twice.
 *
 * @param {Array<object|string>} [projectIds] - Selected projects/ids.
 * @param {string} [activeProjectId] - Project that is already the root.
 * @returns {string[]} The normalised list, in insertion order.
 */
export function normalizeWorkingProjects(projectIds = [], activeProjectId = '') {
  const active = String(activeProjectId || '').trim()
  const seen = new Set()
  const out = []
  for (const value of projectIds || []) {
    const id = projectIdOf(value)
    if (!id || id === active || seen.has(id)) continue
    seen.add(id)
    out.push(id)
  }
  return out
}

/**
 * Add one project to the working list (idempotent).
 *
 * @param {Array<object|string>} [projectIds] - Current list.
 * @param {object|string} projectId - Project to add.
 * @param {string} [activeProjectId] - The active project.
 * @returns {string[]} A new list.
 */
export function addWorkingProject(projectIds = [], projectId, activeProjectId = '') {
  return normalizeWorkingProjects([...(projectIds || []), projectId], activeProjectId)
}

/**
 * Remove one project from the working list.
 *
 * @param {Array<object|string>} [projectIds] - Current list.
 * @param {object|string} projectId - Project to drop.
 * @returns {string[]} A new list.
 */
export function removeWorkingProject(projectIds = [], projectId) {
  const id = projectIdOf(projectId)
  return normalizeWorkingProjects(projectIds).filter(item => item !== id)
}

/**
 * Storage key of the working projects of one active project.
 *
 * @param {string} [activeProjectId] - The active project.
 * @returns {string} The localStorage key.
 */
export function workingProjectsStorageKey(activeProjectId = '') {
  return `${WORKING_PROJECTS_KEY}:${String(activeProjectId || 'default')}`
}

/**
 * Read the stored working projects of an active project.
 *
 * @param {Storage|null} storage - `window.localStorage` (or a stub).
 * @param {string} [activeProjectId] - The active project.
 * @returns {string[]} The stored ids, never throwing.
 */
export function readWorkingProjects(storage, activeProjectId = '') {
  try {
    const raw = storage?.getItem?.(workingProjectsStorageKey(activeProjectId))
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return normalizeWorkingProjects(Array.isArray(parsed) ? parsed : [], activeProjectId)
  } catch (error) {
    // Storage disabled (private mode) or corrupted value: the feature still
    // works for the session, it just does not survive a reload.
    return []
  }
}

/**
 * Persist the working projects of an active project.
 *
 * @param {Storage|null} storage - `window.localStorage` (or a stub).
 * @param {string} [activeProjectId] - The active project.
 * @param {Array<object|string>} [projectIds] - Projects to store.
 * @returns {string[]} The normalised list that was stored.
 */
export function writeWorkingProjects(storage, activeProjectId = '', projectIds = []) {
  const value = normalizeWorkingProjects(projectIds, activeProjectId)
  try {
    if (!value.length) storage?.removeItem?.(workingProjectsStorageKey(activeProjectId))
    else storage?.setItem?.(workingProjectsStorageKey(activeProjectId), JSON.stringify(value))
  } catch (error) {
    // Same as above: a storage failure never breaks the harness view.
  }
  return value
}

/**
 * Project a session belongs to.
 *
 * Sessions of the active project carry no `project_id` (it is the default); the
 * store tags the ones coming from a working project.
 *
 * @param {object} session - Session summary.
 * @param {string} [activeProjectId] - The active project.
 * @returns {string} The project id ('' when unknown).
 */
export function sessionProjectId(session, activeProjectId = '') {
  return projectIdOf(session?.project_id) || String(activeProjectId || '').trim()
}

/**
 * Sessions belonging to one project node of the tree.
 *
 * @param {Array<object>} [sessions] - Every loaded session.
 * @param {string} projectId - Project of the node.
 * @param {string} [activeProjectId] - The active project.
 * @returns {Array<object>} The sessions of that project.
 */
export function sessionsOfProject(sessions = [], projectId, activeProjectId = '') {
  const id = String(projectId || '').trim()
  if (!id) return []
  return (sessions || []).filter(
    session => sessionProjectId(session, activeProjectId) === id
  )
}
