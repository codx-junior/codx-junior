/**
 * Effort tiers of harness mode (the only place the tier/profile mapping lives).
 *
 * A harness session is executed by a normal codx-junior profile. "Effort" is
 * therefore the profile tier that runs the turn, and it must be selectable both
 * when the ticket is written and while the session is being continued: the
 * same `codx-junior`/`codx-junior-max` pair owns the budget, reasoning effort
 * and continuation policy.
 *
 * @typedef {{id: string, label: string, shortLabel: string, hint: string, icon: string}} HarnessTier
 */

/** Built-in harness tiers, in display order. */
export const HARNESS_TIERS = Object.freeze([
  {
    id: 'standard',
    label: 'Standard mode',
    shortLabel: 'Standard',
    hint: 'codx-junior · high effort · one turn',
    icon: 'fa-solid fa-bolt'
  },
  {
    id: 'deep',
    label: 'Deep work',
    shortLabel: 'Deep',
    hint: 'codx-junior-max · max effort · long tasks',
    icon: 'fa-solid fa-mountain-sun'
  }
])

/** Profile that executes each tier. `codx-junior-max` inherits `codx-junior`. */
export const HARNESS_TIER_PROFILES = Object.freeze({
  standard: 'codx-junior',
  deep: 'codx-junior-max'
})

/**
 * Where a harness chat runs.
 *
 * @typedef {{id: string, label: string, hint: string, icon: string}} HarnessWorkspace
 */

/**
 * Built-in workspace modes, in display order (the default comes first).
 *
 * `label` of a built-in is only the FALLBACK: the composer has no branch
 * selector, so the `current` workspace is painted with the real name of the
 * branch the ticket runs on (see `workspaceLabel`).
 */
export const HARNESS_WORKSPACES = Object.freeze([
  {
    id: 'current',
    label: 'Current branch',
    hint: 'Runs in the project checkout · the branch is checked out and changes stay uncommitted',
    icon: 'fa-solid fa-code-branch'
  },
  {
    id: 'worktree',
    label: 'Worktree',
    hint: 'Isolated task worktree cut from the branch · the current checkout is untouched',
    icon: 'fa-solid fa-code-fork'
  }
])

/**
 * Workspace used when the composer has no explicit selection.
 *
 * `current`: a new chat runs in the project checkout, which is what a user
 * expects by default; the isolated `worktree` stays one click away.
 */
export const DEFAULT_HARNESS_WORKSPACE = HARNESS_WORKSPACES[0].id

/**
 * Normalise a workspace mode coming from the UI, a stored preference or the
 * API, so an unknown/legacy value can never reach the backend (which rejects
 * an unknown mode) nor leave the toggle without a pressed button.
 *
 * @param {*} value Raw value (`'current'`, `' Worktree '`, `undefined`…).
 * @param {string} [fallback] Mode used when the value is not known; an empty
 *   fallback makes the unknown value detectable (`''`).
 * @returns {string} `current`, `worktree` or *fallback*.
 */
export function normalizeWorkspace(value, fallback = DEFAULT_HARNESS_WORKSPACE) {
  const name = String(value ?? '').trim().toLowerCase()
  return name === 'current' || name === 'worktree' ? name : fallback
}

const HARNESS_PROFILES = new Set(Object.values(HARNESS_TIER_PROFILES))

/**
 * Profile name of a tier.
 *
 * @param {string} mode Tier id (`standard`/`deep`).
 * @returns {string} `codx-junior` or `codx-junior-max`.
 */
export function tierProfileName(mode) {
  return HARNESS_TIER_PROFILES[mode] || HARNESS_TIER_PROFILES.standard
}

/**
 * Resolve the tier of a persisted session from its profile list.
 *
 * @param {string[]} profiles `session.profiles`.
 * @returns {'standard'|'deep'} Tier id.
 */
export function modeForProfiles(profiles) {
  return (Array.isArray(profiles) ? profiles : []).includes(HARNESS_TIER_PROFILES.deep)
    ? 'deep'
    : 'standard'
}

/**
 * Profiles to send with a follow-up turn.
 *
 * The selected tier leads (a max tier already inherits the base profile); the
 * session's other profiles stay linked. Any previous harness tier is replaced,
 * so switching Standard → Deep (or back) never composes both tiers.
 *
 * @param {string[]} profiles Profiles currently stored on the session.
 * @param {string} mode Selected tier id.
 * @returns {string[]} Profiles for the next user message.
 */
export function followUpProfiles(profiles, mode) {
  const tier = tierProfileName(mode)
  const rest = (Array.isArray(profiles) ? profiles : [])
    .map(profile => String(profile || '').trim())
    .filter(profile => profile && !HARNESS_PROFILES.has(profile) && profile !== tier)
  return [tier, ...rest.filter((profile, index) => rest.indexOf(profile) === index)]
}

/**
 * Human hint of a tier (the profile/effort summary shown next to the control).
 *
 * @param {string} mode Tier id.
 * @returns {string} One-line hint.
 */
export function tierHint(mode) {
  return HARNESS_TIERS.find(tier => tier.id === mode)?.hint || HARNESS_TIERS[0].hint
}

/**
 * Icon of a tier.
 *
 * @param {string} mode Tier id.
 * @returns {string} Font Awesome class.
 */
export function tierIcon(mode) {
  return HARNESS_TIERS.find(tier => tier.id === mode)?.icon || HARNESS_TIERS[0].icon
}

/**
 * Human hint of a workspace mode (shown next to the control).
 *
 * With the branch selector removed the hint is where the branch of the ticket
 * is named, so `branch` is appended to the built-in text.
 *
 * @param {string} workspace Workspace id (`worktree`/`current`).
 * @param {string} [branch] Branch the ticket runs on (the worktree base).
 * @returns {string} One-line hint.
 */
export function workspaceHint(workspace, branch = '') {
  const found = HARNESS_WORKSPACES.find(item => item.id === workspace)
  const name = String(branch || '').trim()
  if (found?.id === 'current' && name) {
    return `Runs in the project checkout on ${name} · changes stay uncommitted`
  }
  if (found?.id === 'worktree' && name) {
    return `Isolated task worktree cut from ${name} · the current checkout is untouched`
  }
  return found?.hint || HARNESS_WORKSPACES[0].hint
}

/**
 * Label of a workspace mode, for the composer toggle and the session header.
 *
 * The `current` workspace shows the REAL name of the branch the ticket runs on
 * (`branch`), never the generic "Current branch": the composer has no branch
 * selector, so the control itself must say which branch is used. Without a
 * known branch name the built-in label is the fallback.
 *
 * @param {string} workspace Workspace id (`worktree`/`current`).
 * @param {string} [branch] Branch the ticket runs on.
 * @returns {string} `Worktree` or the branch name (`main`, `feature/x`…).
 */
export function workspaceLabel(workspace, branch = '') {
  const found = HARNESS_WORKSPACES.find(item => item.id === workspace)
  const name = String(branch || '').trim()
  if (found?.id === 'current' && name) return name
  return found?.label || HARNESS_WORKSPACES[0].label
}
