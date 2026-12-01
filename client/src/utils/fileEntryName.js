/**
 * Name colours of the file browser entries.
 *
 * The explorer used to explain two things with badges: the "project" pill of a
 * folder that already is a codx-junior project and the git letter ("M" for a
 * modified file). Both badges are gone and the entry name carries the meaning:
 *
 * - a folder that already is a codx-junior project is named with the main
 *   (primary) colour of the theme and is preceded by the cubes icon, so the
 *   tile still says "this folder is a project" at a glance;
 * - a file changed in the working tree is named with the colour of its git
 *   status, so a modified file is named with the warning colour.
 *
 * Directories never get a status colour: the status of a folder is the
 * aggregate of its contents (see `buildGitStatusMap` in FileExplorer), so
 * painting a folder "modified" says nothing about the folder itself. Only
 * files show their status, and they show it as a colour, never as a badge.
 */

// Main colour of the theme, used to name the folders that are projects
export const PROJECT_NAME_CLASS = 'text-primary'

// Icon rendered before the name of a folder that already is a project. It
// replaces the removed "project" pill: the icon says it once, the colour says
// it again.
export const PROJECT_ICON_CLASS = 'fa-solid fa-cubes'

/**
 * Class applied to the name of an entry.
 *
 * @param {object|null} entry   explorer entry (`is_dir`, `is_codx_project`...)
 * @param {object|null} status  git status meta of the entry (`{code, label, color}`)
 * @returns {string} the text colour class, empty when the name keeps its own
 */
export function entryNameClass(entry, status) {
  if (!entry) return ''
  if (entry.is_codx_project) return PROJECT_NAME_CLASS
  if (entry.is_dir) return ''
  return status?.color || ''
}

/**
 * Icon rendered before the name of an entry.
 *
 * @param {object|null} entry explorer entry
 * @returns {string} the cubes icon class when the folder is a project, else ''
 */
export function entryProjectIcon(entry) {
  return entry?.is_codx_project ? PROJECT_ICON_CLASS : ''
}

/**
 * Tooltip of an entry: it keeps the meaning of the removed badges (the folder
 * is a codx-junior project, the file is added / modified / deleted...) without
 * adding visual noise to the tile.
 *
 * @param {object|null} entry   explorer entry
 * @param {object|null} status  git status meta of the entry
 * @returns {string} the tooltip, the entry name when there is nothing to add
 */
export function entryNameTitle(entry, status) {
  const name = entry?.name || ''
  const details = []
  if (entry?.is_codx_project) details.push('codx-junior project')
  if (!entry?.is_dir && status?.label) details.push(status.label)
  return details.length ? `${name} · ${details.join(' · ')}` : name
}
