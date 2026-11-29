// ─────────────────────────────────────────────────────────────────────────────
// Single source of truth for the daisyUI themes the product offers.
//
// The two codx-junior themes carry the brand pair directly. Every other theme
// is a stock daisyUI surface palette; assets/themes/brand-lock.css re-points
// its primary/secondary at the brand tokens, so adding a theme here can never
// introduce a second brand colour.
//
// `dark` mirrors the theme's `color-scheme` in daisyUI. It drives the
// light/dark toggle in CompanyView; App.vue reads the effective color-scheme
// for `meta[name=theme-color]`. Keep it in sync when a theme is added or
// upgraded.
// ─────────────────────────────────────────────────────────────────────────────

export const BRAND_THEMES = [
  { name: 'codx-junior-dark', dark: true },
  { name: 'codx-junior-light', dark: false },
]

// Order follows the picker. Stock `light`/`dark` are deliberately absent:
// LEGACY_THEME_ALIASES maps them to the first-party pair instead.
export const STOCK_THEMES = [
  { name: 'cupcake', dark: false },
  { name: 'bumblebee', dark: false },
  { name: 'emerald', dark: false },
  { name: 'corporate', dark: false },
  { name: 'synthwave', dark: true },
  { name: 'retro', dark: false },
  { name: 'cyberpunk', dark: false },
  { name: 'valentine', dark: false },
  { name: 'halloween', dark: true },
  { name: 'garden', dark: false },
  { name: 'forest', dark: true },
  { name: 'aqua', dark: true },
  { name: 'lofi', dark: false },
  { name: 'pastel', dark: false },
  { name: 'fantasy', dark: false },
  { name: 'wireframe', dark: false },
  { name: 'black', dark: true },
  { name: 'luxury', dark: true },
  { name: 'dracula', dark: true },
  { name: 'cmyk', dark: false },
  { name: 'autumn', dark: false },
  { name: 'business', dark: true },
  { name: 'acid', dark: false },
  { name: 'lemonade', dark: false },
  { name: 'night', dark: true },
  { name: 'coffee', dark: true },
  { name: 'winter', dark: false },
  { name: 'dim', dark: true },
  { name: 'nord', dark: false },
  { name: 'sunset', dark: true },
  { name: 'caramellatte', dark: false },
  { name: 'abyss', dark: true },
  { name: 'silk', dark: false },
]

export const THEMES = [...BRAND_THEMES, ...STOCK_THEMES]

export const DEFAULT_THEME = 'codx-junior-dark'

// Persisted UI state and user profiles may still contain the stock names.
export const LEGACY_THEME_ALIASES = Object.freeze({
  dark: 'codx-junior-dark',
  light: 'codx-junior-light',
})

const DARK_BY_NAME = new Map(THEMES.map(theme => [theme.name, theme.dark]))

export const THEME_NAMES = new Set(DARK_BY_NAME.keys())

export function isDarkTheme(theme) {
  const value = String(theme || '').trim()
  const name = Object.hasOwn(LEGACY_THEME_ALIASES, value) ? LEGACY_THEME_ALIASES[value] : value
  return DARK_BY_NAME.get(name) === true
}
