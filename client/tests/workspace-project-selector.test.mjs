import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// ─────────────────────────────────────────────────────────────────────────────
// SIDEBAR = LAUNCHER, HOME = PROJECT PICKER
//
// The left bar used to carry a project selector on top of the launcher. It was
// removed: the sidebar launches work, and switching project happens in the Home
// view, which renders the same shared `ProjectDetailt` picker.
//
// Picking a project (Home view, pinned quick switcher, top bar, mobile menu)
// must switch the ACTIVE project — the same store-driven switch — instead of
// navigating to a standalone project URL.
//
// The suite runs without a browser, so it reads the sources and pins the wiring.
// ─────────────────────────────────────────────────────────────────────────────

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

const appsSection = await read('../src/components/layout/AppsSection.vue')
const desktopSidebar = await read('../src/components/layout/DesktopSidebar.vue')
const homeView = await read('../src/views/HomeView.vue')

test('the left bar no longer renders a project selector', () => {
  assert.doesNotMatch(
    appsSection,
    /import ProjectDetailt from/,
    'the apps section does not import the picker any more'
  )
  assert.doesNotMatch(
    appsSection,
    /<ProjectDetailt/,
    'no project picker is rendered in the sidebar'
  )
  assert.doesNotMatch(
    appsSection,
    /canShowProjectSelector/,
    'the visibility flag of the removed selector is gone'
  )
  assert.doesNotMatch(
    desktopSidebar,
    /:in-workspace-mode=/,
    'the sidebar no longer passes the workspace-mode flag to the apps section'
  )
  assert.doesNotMatch(
    desktopSidebar,
    /isWorkspaceMode/,
    'the workspace-mode computed existed only for the sidebar selector'
  )
})

test('the Home view owns the project picker', () => {
  assert.match(homeView, /import ProjectDetailt from '@\/components\/ProjectDetailt\.vue'/)
  assert.match(
    homeView,
    /<ProjectDetailt[\s\S]{0,200}?@select="switchProject"/,
    'the Home view renders the shared picker and handles the selection'
  )
  // Switching stays store-driven: no standalone project URL, no full reload.
  const sw = homeView.slice(
    homeView.indexOf('async function switchProject('),
    homeView.indexOf('</script>')
  )
  assert.match(sw, /activeProjectChanged\(nextProject\)/, 'the canonical store switch is used')
  assert.doesNotMatch(sw, /window\.location/, 'the switch never reloads the document')
  // …and Home also offers the catalogue, so a new project can be added from it.
  assert.match(homeView, /key: 'projects'/, 'Home links to the projects catalogue')
  assert.match(homeView, /function newProject\(\)/, 'Home can create a project')
})

test('the pinned quick switcher keeps the canonical project switch', () => {
  // The pinned list is a fast jump to a favourite, not a picker: it stays in the
  // sidebar and must keep using the store-driven switch.
  assert.match(appsSection, /<PinnedProjectsSwitcher[\s\S]{0,80}?@select="onProjectSelected"/)
  const method = appsSection.slice(
    appsSection.indexOf('async onProjectSelected('),
    appsSection.indexOf('// Single entry point for opening an app')
  )
  assert.match(method, /activeProjectChanged\(project\)/, 'the canonical store switch is used')
  assert.doesNotMatch(
    method,
    /window\.location/,
    'the switcher never replaces the document with a standalone project URL'
  )
  assert.match(
    method,
    /isOpenInNewTabEvent/,
    'the ctrl/cmd+click "open in a new tab" gesture is preserved'
  )
})
