// ─────────────────────────────────────────────────────────────────────────────
// Project ordering for the project pickers
//
// The pickers (Select Project modal, the Home/top-bar `ProjectDetailt` switcher)
// list every project the user can see. Two personal signals decide what is easy
// to find, and both are per user, not per server:
//
//   • FAVORITES — the projects the user starred. They are stored as
//     `ui.pinnedProjects` (the sidebar quick switcher came first; it is ONE
//     list, starring in a picker is the same action as pinning in the sidebar).
//   • RECENT — the projects the user visited, most recent first. Recorded by the
//     canonical switch (`activeProjectChanged`) and persisted with the UI state,
//     so a reload keeps the same order.
//
// Everything else keeps the server order (`last_access_time` desc, then name),
// so a picker with no signals behaves exactly as before.
// ─────────────────────────────────────────────────────────────────────────────

export const FAVORITE_RANK = 0
export const RECENT_RANK = 1
export const OTHER_RANK = 2

export function projectId(project) {
  const id = project?.project_id
  return id === undefined || id === null ? '' : String(id)
}

export function normalizeIds(ids) {
  return (Array.isArray(ids) ? ids : [])
    .filter(id => id !== undefined && id !== null && String(id) !== '')
    .map(String)
}

// Priority of one project inside any list: 0 = favorite, 1 = recently visited,
// 2 = the rest.
export function projectRank(project, { favoriteIds = [], recentIds = [] } = {}) {
  const id = projectId(project)
  if (!id) return OTHER_RANK
  if (normalizeIds(favoriteIds).includes(id)) return FAVORITE_RANK
  if (normalizeIds(recentIds).includes(id)) return RECENT_RANK
  return OTHER_RANK
}

function byLastAccessThenName(a, b) {
  const timeA = new Date(a?.last_access_time || 0).getTime() || 0
  const timeB = new Date(b?.last_access_time || 0).getTime() || 0
  if (timeA !== timeB) return timeB - timeA
  return String(a?.project_name || '').localeCompare(String(b?.project_name || ''))
}

function indexById(projects) {
  const index = new Map()
  ;(projects || []).forEach(project => {
    const id = projectId(project)
    if (id && !index.has(id)) index.set(id, project)
  })
  return index
}

// Favorites in the user's own order, then recently visited (most recent first),
// then the rest in server order. Ids that no longer resolve to a project (a
// deleted project, another company) are skipped, never rendered as holes.
export function orderProjects(projects, { favoriteIds = [], recentIds = [] } = {}) {
  const index = indexById(projects)
  const used = new Set()
  const ordered = []
  const take = id => {
    const project = index.get(id)
    if (!project || used.has(id)) return
    used.add(id)
    ordered.push(project)
  }
  normalizeIds(favoriteIds).forEach(take)
  normalizeIds(recentIds).forEach(take)
  ;(projects || [])
    .filter(project => !used.has(projectId(project)))
    .sort(byLastAccessThenName)
    .forEach(project => {
      const id = projectId(project)
      if (used.has(id)) return
      used.add(id)
      ordered.push(project)
    })
  return ordered
}

// The starred projects only, in the user's own order.
export function favoriteProjects(projects, favoriteIds = []) {
  return orderProjects(projects, { favoriteIds })
    .filter(project => projectRank(project, { favoriteIds }) === FAVORITE_RANK)
}

// The visited projects that are not already a favorite, most recent first.
export function recentlyVisitedProjects(projects, { favoriteIds = [], recentIds = [] } = {}) {
  return orderProjects(projects, { favoriteIds, recentIds })
    .filter(project => projectRank(project, { favoriteIds, recentIds }) === RECENT_RANK)
}

// The same list SPLIT, so a picker can render each group with its own header.
export function splitProjects(projects, options = {}) {
  return {
    favorites: favoriteProjects(projects, options.favoriteIds),
    recent: recentlyVisitedProjects(projects, options),
    others: orderProjects(projects, options)
      .filter(project => projectRank(project, options) === OTHER_RANK)
  }
}

// Keep the caller's ranking (the name-match groups of the picker search) and let
// the user's own signals decide only INSIDE the same rank: a favorite that
// matches as well as another project is listed first, the match quality wins
// over the star.
export function prioritizeWithinRank(projects, options = {}) {
  return [...(projects || [])]
    .map((project, index) => ({ project, index, rank: projectRank(project, options) }))
    .sort((a, b) => (a.rank - b.rank) || (a.index - b.index))
    .map(entry => entry.project)
}
