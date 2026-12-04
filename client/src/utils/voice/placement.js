/**
 * Where the voice assistant lives on a desktop screen.
 *
 * The assistant is a workspace surface: it must be reachable from every view
 * without stealing it. On desktop it therefore has three surfaces, and the user
 * picks one (the choice is persisted in the uiState snapshot):
 *
 *   • `docked`   — embedded in the left bar (the DEFAULT). It renders as a
 *                  column of its own next to the rail, so the work area
 *                  SHRINKS instead of being covered. A collapsed rail (64px)
 *                  cannot host it, so opening the assistant expands the bar
 *                  first and collapsing the bar undocks it.
 *   • `floating` — undocked: a draggable window over the workspace. There is no
 *                  backdrop and no click-catcher, so the app behind stays
 *                  fully usable; only the window itself takes the pointer.
 *   • `tab`      — a desktop dockview tab/panel (`config/apps.js` → 'assistant').
 *
 * Phones are untouched: they keep the full-screen overlay they always had, so
 * `mobile` is not a placement the store ever stores.
 *
 * Everything here is pure (no store, no DOM) so the geometry and the
 * normalisation can be unit tested: see tests/voicePlacement.test.mjs.
 */

/** The placements a desktop user can choose. */
export const VOICE_PLACEMENTS = ['docked', 'floating', 'tab']

/** The assistant is embedded in the left bar unless the user says otherwise. */
export const DEFAULT_VOICE_PLACEMENT = 'docked'

/** Width of the docked column inside the left bar. */
export const VOICE_DOCK_WIDTH = 380

/** Default size of the undocked window (clamped to the viewport on use). */
export const VOICE_FLOATING_SIZE = { width: 420, height: 620 }

/** Gap kept between the undocked window and the edges of the workspace. */
export const VOICE_FLOATING_MARGIN = 16

/** localStorage key of the last undocked position. */
export const VOICE_FLOATING_STORAGE_KEY = 'voiceAssistantFloat'

/**
 * Coerce anything into a valid placement.
 *
 * A stored value comes from a previous release, a hand-edited localStorage or a
 * layout saved before this feature existed: an unknown value must fall back to
 * the default instead of rendering nothing.
 */
export function normalizeVoicePlacement(value) {
  return VOICE_PLACEMENTS.includes(value) ? value : DEFAULT_VOICE_PLACEMENT
}

/** Human label of a placement ("in the left bar", "floating", "in a tab"). */
export function voicePlacementLabel(value) {
  switch (normalizeVoicePlacement(value)) {
    case 'floating':
      return 'floating over the workspace'
    case 'tab':
      return 'open in a tab'
    default:
      return 'docked in the left bar'
  }
}

/** Viewport of a window-like object, safe on a missing `window`. */
export function viewportSize(win) {
  return {
    width: Math.max(0, Number(win?.innerWidth) || 0),
    height: Math.max(0, Number(win?.innerHeight) || 0)
  }
}

/**
 * Keep the undocked window inside the viewport (plus `margin`), so it can never
 * be dragged somewhere the user cannot reach it again.
 */
export function clampFloatingPosition({
  x = 0,
  y = 0,
  width = VOICE_FLOATING_SIZE.width,
  height = VOICE_FLOATING_SIZE.height,
  viewport = { width: 0, height: 0 },
  margin = VOICE_FLOATING_MARGIN
} = {}) {
  const safeWidth = Math.max(0, Number(width) || 0)
  const safeHeight = Math.max(0, Number(height) || 0)
  const maxX = Math.max(margin, (Number(viewport?.width) || 0) - safeWidth - margin)
  const maxY = Math.max(margin, (Number(viewport?.height) || 0) - safeHeight - margin)
  return {
    x: Math.min(Math.max(Number(x) || 0, margin), maxX),
    y: Math.min(Math.max(Number(y) || 0, margin), maxY)
  }
}

/**
 * Corner the undocked window opens at the first time: bottom-right, clear of
 * the left bar and of the bottom work area's main controls.
 */
export function defaultFloatingPosition({
  viewport = { width: 0, height: 0 },
  width = VOICE_FLOATING_SIZE.width,
  height = VOICE_FLOATING_SIZE.height,
  margin = VOICE_FLOATING_MARGIN
} = {}) {
  return clampFloatingPosition({
    x: (Number(viewport?.width) || 0) - width - margin,
    y: (Number(viewport?.height) || 0) - height - margin,
    width,
    height,
    viewport,
    margin
  })
}

/** Last undocked position, or `null` when there is none / it is unreadable. */
export function readFloatingPosition(storage) {
  try {
    const raw = storage?.getItem(VOICE_FLOATING_STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw)
    if (parsed === null || typeof parsed !== 'object') return null
    const x = Number(parsed.x)
    const y = Number(parsed.y)
    if (!Number.isFinite(x) || !Number.isFinite(y)) return null
    return { x, y }
  } catch (error) {
    return null
  }
}

/** Remember where the user left the undocked window. */
export function writeFloatingPosition(storage, position) {
  try {
    storage?.setItem(
      VOICE_FLOATING_STORAGE_KEY,
      JSON.stringify({ x: Number(position?.x) || 0, y: Number(position?.y) || 0 })
    )
  } catch (error) {
    // Private mode / quota: the position is a convenience, never a failure.
  }
}
