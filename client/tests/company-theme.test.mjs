import test from 'node:test'
import assert from 'node:assert/strict'
import { readdir, readFile, stat } from 'node:fs/promises'
import { DEFAULT_THEME, normalizeTheme } from '../src/utils/theme.js'
import { THEMES, THEME_NAMES, isDarkTheme } from '../src/config/themes.js'

/**
 * Company theme contract.
 *
 * The company workspace used to ship its own stylesheet (assets/company.css)
 * with a private `.company-shell` palette and `cp-*` component classes. That
 * made the company view drift from the project workspace. Company styling now
 * comes from the same daisyUI/Tailwind themes as the rest of the app; these
 * assertions keep it that way.
 */

const read = path => readFile(new URL(path, import.meta.url), 'utf8')
const companyDir = new URL('../src/components/company/', import.meta.url)

const companyView = await read('../src/views/CompanyView.vue')
const baseCss = await read('../src/assets/base.css')
const mainCss = await read('../src/assets/main.css')
const uiStore = await read('../src/store/ui.js')
const themeSelector = await read('../src/components/ThemeSelector.vue')
const themeDark = await read('../src/assets/themes/codx-junior-dark.css')
const themeLight = await read('../src/assets/themes/codx-junior-light.css')
const brandLock = await read('../src/assets/themes/brand-lock.css')
const companyComponents = await Promise.all(
  (await readdir(companyDir))
    .filter(name => name.endsWith('.vue'))
    .map(name => readFile(new URL(name, companyDir), 'utf8'))
)

test('the company workspace has no private stylesheet', async () => {
  await assert.rejects(stat(new URL('../src/assets/company.css', import.meta.url)))
  assert.doesNotMatch(companyView, /assets\/company\.css/)
  assert.doesNotMatch(companyView, /data-company-theme/)
  assert.doesNotMatch(companyView, /\bcp-[a-z]/)
})

test('company components use the shared Tailwind/daisyUI theme', () => {
  for (const source of companyComponents) {
    assert.doesNotMatch(source, /\bvar\(--cp-/, 'no private company CSS variables')
    assert.doesNotMatch(source, /\bcp-[a-z]/, 'no private company component classes')
  }
})

test('the company shell uses semantic theme utilities', () => {
  assert.match(companyView, /class="[^"]*\bbg-base-100\b/)
  assert.match(companyView, /class="[^"]*\btext-base-content\b/)
  assert.match(companyView, /\$storex\.ui\.theme/, 'the quick theme toggle reads the app theme')
  assert.match(companyView, /\$storex\.ui\.setTheme/, 'the quick theme toggle writes the app theme')
})

test('the brand logo colours are the Tailwind primary and secondary', () => {
  // The mark uses #CD0099 (medium violet red) and #8F008E (dark magenta).
  assert.match(baseCss, /--color-brand:\s*#CD0099/)
  assert.match(baseCss, /--color-brand-dark:\s*#8F008E/)
  for (const css of [themeDark, themeLight]) {
    assert.match(css, /--color-primary:\s*var\(--color-brand\)/)
    assert.match(css, /--color-secondary:\s*var\(--color-brand-dark\)/)
    assert.match(css, /--color-accent:\s*var\(--color-brand\)/)
    assert.match(css, /--color-primary-content:\s*#ffffff/)
    assert.match(css, /--color-secondary-content:\s*#ffffff/)
    assert.match(css, /--color-accent-content:\s*#ffffff/)
  }
  assert.match(themeLight, /--color-success-ink:\s*#1f7a34/)
  assert.match(themeDark, /--color-success-ink:\s*#6fd89a/)
})

test('third-party daisyUI themes keep the codx-junior primary and secondary', () => {
  // The lock is one generic rule, so it also covers themes added to daisyUI
  // later. Only the brand roles are overridden: surfaces and semantic colours
  // stay native to the selected theme.
  assert.match(baseCss, /@import "\.\/themes\/brand-lock\.css"/)
  assert.match(
    brandLock,
    /\[data-theme\]:not\(\[data-theme\^="codx-junior-"\]\)/,
    'the lock targets every theme except the first-party codx-junior-* pair'
  )
  assert.match(
    brandLock,
    /:root:not\(\[data-theme\]\)/,
    'the lock also covers the pre-mount / theme-controller state'
  )
  assert.match(brandLock, /--color-primary:\s*var\(--color-brand\)/)
  assert.match(brandLock, /--color-secondary:\s*var\(--color-brand-dark\)/)
  assert.match(brandLock, /--color-primary-content:\s*#ffffff/)
  assert.match(brandLock, /--color-secondary-content:\s*#ffffff/)
  // Surfaces must NOT be touched, or themes would lose their identity.
  assert.doesNotMatch(brandLock, /--color-base-(?:100|200|300|content)\s*:/)
  assert.doesNotMatch(brandLock, /--color-(?:info|success|warning|error)\s*:/)
})

test('brand utility aliases expose the whole Tailwind family', () => {
  // Declaring the aliases in @theme lets Tailwind generate the opacity and
  // variant forms used by existing components (bg-codx-primary/10,
  // border-codx-secondary/30, from-codx-primary/20, ...). Hand-written CSS
  // rules only ever covered the bare bg-/text- forms.
  assert.match(baseCss, /--color-codx-primary:\s*var\(--color-primary\)/)
  assert.match(baseCss, /--color-codx-secondary:\s*var\(--color-secondary\)/)
  assert.doesNotMatch(mainCss, /\.bg-codx-primary\s*\{/)
  assert.doesNotMatch(mainCss, /\.text-codx-primary\s*\{/)
})

test('legacy and unknown theme names resolve to an offered theme', () => {
  assert.equal(DEFAULT_THEME, 'codx-junior-dark')
  assert.equal(normalizeTheme('dark'), 'codx-junior-dark')
  assert.equal(normalizeTheme('light'), 'codx-junior-light')
  assert.equal(normalizeTheme('cupcake'), 'cupcake')
  assert.equal(normalizeTheme(''), 'codx-junior-dark')
  // A retired/hand-edited name must never reach data-theme as-is: it would
  // render an unstyled or unbranded surface.
  assert.equal(normalizeTheme('neon'), 'codx-junior-dark')
  assert.equal(THEME_NAMES.has('dark'), false)
  assert.equal(THEME_NAMES.has('light'), false)
  assert.equal(THEME_NAMES.has('cupcake'), true)
  assert.match(uiStore, /normalizeTheme\(state\.theme\)/)
  assert.match(uiStore, /normalizeTheme\(API\.user\.theme\)/)
  assert.doesNotMatch(themeSelector, /data-set-theme="dark"/)
  assert.doesNotMatch(themeSelector, /data-set-theme="light"/)
})

test('dark-mode detection comes from the theme manifest', () => {
  assert.equal(isDarkTheme('codx-junior-dark'), true)
  assert.equal(isDarkTheme('codx-junior-light'), false)
  assert.equal(isDarkTheme('dark'), true)
  assert.equal(isDarkTheme('abyss'), true)
  assert.equal(isDarkTheme('cupcake'), false)
  assert.doesNotMatch(companyView, /DARK_THEMES/)
  assert.match(companyView, /from '@\/config\/themes'/)
  assert.match(companyView, /themeIsDark/)
})

test('the theme manifest is the single list behind the picker', () => {
  assert.equal(THEMES.length, 35)
  assert.equal(THEME_NAMES.size, 35)
  assert.equal(THEMES[0].name, 'codx-junior-dark')
  assert.equal(THEMES[1].name, 'codx-junior-light')
  const names = THEMES.map(theme => theme.name)
  assert.equal(new Set(names).size, names.length, 'theme names must be unique')
  // The picker must be generated from the manifest, not a second hardcoded list.
  assert.match(themeSelector, /v-for="theme in brandThemes"/)
  assert.match(themeSelector, /v-for="theme in stockThemes"/)
  assert.match(themeSelector, /from '@\/config\/themes'/)
  // The old footer linked to a theme generator that no longer exists; it also
  // invited palettes outside the brand.
  assert.doesNotMatch(themeSelector, /theme-generator/)
})

test('semantic text tones come from theme ink tokens', () => {
  for (const tone of ['primary', 'secondary', 'accent', 'info', 'success', 'warning', 'error']) {
    assert.match(baseCss, new RegExp(`--color-${tone}-ink`))
  }
  assert.match(companyView, /text-accent-ink|text-primary-ink/)
})

test('the codx-junior daisyUI themes are registered', () => {
  assert.match(baseCss, /@import "\.\/themes\/codx-junior-light\.css"/)
  assert.match(baseCss, /@import "\.\/themes\/codx-junior-dark\.css"/)
  assert.equal(THEME_NAMES.has('codx-junior-dark'), true)
  assert.equal(THEME_NAMES.has('codx-junior-light'), true)
  assert.match(themeSelector, /BRAND_THEMES/)
  assert.match(uiStore, /theme: DEFAULT_THEME/)
})
