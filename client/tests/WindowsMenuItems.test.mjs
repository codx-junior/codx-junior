import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// ─────────────────────────────────────────────────────────────────────────────
// SIDEBAR / WINDOWS MENU → WindowsMenuItems.vue
//
// The Git entry is displayed as "Repository" here too (same display text as the
// avatar menu). Only the label changed: the action stays `git-view`, and the
// entry keeps its install feature gate.
// ─────────────────────────────────────────────────────────────────────────────

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

const windowsMenu = await read('../src/components/main-menu/WindowsMenuItems.vue')

test('the sidebar menu labels the git entry as Repository', () => {
  assert.match(
    windowsMenu,
    /\{ label: 'Repository', icon: 'fa-solid fa-code-branch', action: 'git-view', feature: 'git-review' \}/
  )
  assert.doesNotMatch(windowsMenu, /label: 'Git'/, 'no Git link text left')
  // The action and the feature gate are untouched.
  assert.match(windowsMenu, /'git-view': \(\) => this\.\$ui\.openApp\('git-view'\)/)
})

test('the sidebar menu keeps the gated Infrastructure entry', () => {
  assert.match(windowsMenu, /\{ label: 'Infrastructure'.*action: 'infra', feature: 'infra' \}/)
  assert.match(windowsMenu, /infra: \(\) => this\.\$ui\.openInfra\(\)/)
})
