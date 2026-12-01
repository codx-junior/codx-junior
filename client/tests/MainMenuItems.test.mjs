import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// ─────────────────────────────────────────────────────────────────────────────
// MAIN MENU (avatar menu) → MainMenuItems.vue
//
//   • Infrastructure is a real launcher for the Docker (infra) view.
//   • The admin "Logs" submenu is composed in (LogsMenu.vue) instead of a flat
//     Analytics entry.
//   • The Git entry is DISPLAYED as "Repository"; the app key, the route and
//     the components keep their Git names.
// ─────────────────────────────────────────────────────────────────────────────

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

const mainMenu = await read('../src/components/main-menu/MainMenuItems.vue')
const windowsMenu = await read('../src/components/main-menu/WindowsMenuItems.vue')
const appsSection = await read('../src/components/layout/AppsSection.vue')
const appsConfig = await read('../src/config/apps.js')
const appMap = await read('../src/config/appComponentsMap.js')

test('the main menu launches the infrastructure view for admins', () => {
  assert.match(
    mainMenu,
    /v-if="\$users\.isAdmin && appEnabled\('infra'\)"[\s\S]{0,200}?@click="\$ui\.openInfra\(\)"/,
    'Infrastructure opens the infra app through the unified opener'
  )
  assert.match(mainMenu, /fa-solid fa-server[\s\S]{0,80}?Infrastructure/)
})

test('the main menu composes the admin Logs submenu', () => {
  assert.match(mainMenu, /import LogsMenu from '\.\/LogsMenu\.vue'/)
  assert.match(mainMenu, /<LogsMenu v-if="\$users\.isAdmin" \/>/, 'rendered for admins only')
  // One entry point: Analytics moved into the Logs submenu.
  assert.doesNotMatch(mainMenu, /\$ui\.setActiveTab\('analytics'\)/)
})

test('the Git links are displayed as "Repository" and keep their names', () => {
  assert.match(mainMenu, /fa-solid fa-code-branch"><\/i> Repository/)
  assert.match(windowsMenu, /\{ label: 'Repository'.*action: 'git-view'/)
  assert.doesNotMatch(windowsMenu, /label: 'Git'/)
  assert.match(appsSection, /label="Repository"[\s\S]{0,200}?handleNavigateToGitView/)
  assert.doesNotMatch(appsSection, /label="Git"/)
  // Only the display text changed: app key, route and component keep the name.
  assert.match(appsConfig, /id: 'git-view', title: 'Repository', component: 'git-view'/)
  assert.match(appMap, /'git-view': lazy\(\(\) => import\('\.\.\/components\/repo\/GitView\.vue'\)\)/)
})
