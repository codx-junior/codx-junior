/**
 * Persisted theme names → the themes this product actually offers.
 *
 * `state.theme`, `localStorage.uiState` and `API.user.theme` are all untrusted
 * inputs (old releases, hand-edited profiles, copied URLs). Anything that is
 * not in config/themes.js falls back to the product default instead of being
 * written to `data-theme`, where it would render an unstyled or unbranded
 * surface.
 */
import { DEFAULT_THEME, LEGACY_THEME_ALIASES, THEME_NAMES } from '../config/themes.js'

export { DEFAULT_THEME }

export function normalizeTheme(theme) {
  const value = String(theme || '').trim()
  if (!value) return DEFAULT_THEME
  const name = Object.hasOwn(LEGACY_THEME_ALIASES, value) ? LEGACY_THEME_ALIASES[value] : value
  return THEME_NAMES.has(name) ? name : DEFAULT_THEME
}
