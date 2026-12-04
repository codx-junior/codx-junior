/**
 * Project icon resolution.
 *
 * `project_icon` (the value stored in `.codx/project.json`) holds either a
 * remote URL (`https://…`) or the path of a file inside the project
 * (`assets/logo.png`, `/abs/project/assets/logo.png`).
 *
 * Only a URL can be used directly as `<img src>`: a plain file path would be
 * requested from the web server as a route and answer 404. Every project object
 * handed to the UI therefore carries two fields:
 *
 *  - `project_icon`      → what renders (a file path is turned into the URL of
 *                          the project file endpoint),
 *  - `project_icon_path` → the stored value, which is what the settings form
 *                          edits and what is written back on save.
 *
 * @example
 * withProjectIcon({ project_icon: 'assets/logo.png', abs_project_path: '/p', codx_path: '/p/.codx' })
 * // { project_icon: '/api/files/download?path=%2Fp%2Fassets%2Flogo.png&inline=true&codx_path=…',
 * //   project_icon_path: 'assets/logo.png' }
 */

/** Values a browser can load as-is: a URL scheme, a protocol-relative URL or an API route. */
const RENDERABLE_ICON = /^(?:[a-z][a-z0-9+.-]*:|\/\/|\/api\/)/i

/**
 * Whether an icon value is already something a browser can fetch.
 *
 * @param {string} value - Stored `project_icon` value.
 * @returns {boolean} True for `http(s):`, `data:`, `blob:`, `//host/…` and `/api/…`.
 */
export function isRenderableIcon(value) {
  const icon = String(value || '').trim()
  return Boolean(icon) && RENDERABLE_ICON.test(icon)
}

/**
 * Build the URL that serves a project file inside an `<img>` tag.
 *
 * The `codx_path` of the project travels in the query string so the request is
 * resolved against THAT project and not against the active one: the project
 * list renders the icon of every project at once.
 *
 * @param {Object} project - Project (or settings) carrying `abs_project_path` and `codx_path`.
 * @param {string} value - Stored icon value (a path of a file inside the project).
 * @returns {string} Relative URL of the file endpoint, empty when there is no value.
 */
export function projectIconFileUrl(project, value) {
  const icon = String(value || '').trim()
  if (!icon) return ''
  const root = String(project?.abs_project_path || '').replace(/\/+$/, '')
  const absolute = icon.startsWith('/') || !root ? icon : `${root}/${icon}`
  const params = new URLSearchParams({ path: absolute, inline: 'true' })
  const codxPath = project?.codx_path
  if (codxPath) {
    params.set('codx_path', codxPath)
  }
  return `/api/files/download?${params.toString()}`
}

/**
 * Resolve the stored icon value into something an `<img src>` can load.
 *
 * @param {Object} project - Project (or settings) the icon belongs to.
 * @param {string} [value] - Stored value; defaults to the one of the project.
 * @returns {string} Renderable URL, empty when the project has no icon.
 */
export function projectIconUrl(project, value = project?.project_icon) {
  const icon = String(value || '').trim()
  if (!icon) return ''
  return isRenderableIcon(icon) ? icon : projectIconFileUrl(project, icon)
}

/**
 * Attach `project_icon` (renderable) and `project_icon_path` (stored) to a
 * project object. Applied by the API layer to every project it returns, so all
 * the views keep rendering `project.project_icon` and only the settings form
 * reads `project.project_icon_path`.
 *
 * @param {Object} project - Project, settings or any object carrying `project_icon`.
 * @returns {Object} The same object, mutated for rendering.
 */
export function withProjectIcon(project) {
  if (!project || typeof project !== 'object') return project
  const stored = project.project_icon_path ?? project.project_icon ?? ''
  project.project_icon_path = stored
  project.project_icon = projectIconUrl(project, stored)
  return project
}
