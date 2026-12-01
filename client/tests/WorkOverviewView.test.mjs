/**
 * Work overview contract: the work area STARTS at the recap of the last X days
 * (filter, default 3) and **Planning** — the roadmap, the pace prediction and
 * the early alarms — is the hand-over from it, which is in turn the door to the
 * boards and the sprints.
 *
 * The old behaviour this replaces: the entry was called "Planning" and opened a
 * forward-looking screen with no recap of what the team had actually done, so a
 * manager had no answer to "what did we ship in the last days?" without
 * filtering the task table by hand.
 *
 * Run with: node --test tests/*.test.mjs
 */
import test from 'node:test'
import assert from 'node:assert/strict'
import { readdir, readFile } from 'node:fs/promises'

const source = path => readFile(new URL(path, import.meta.url), 'utf8')

const apps = await source('../src/config/apps.js')
const componentsMap = await source('../src/config/appComponentsMap.js')
const router = await source('../src/router/index.ts')
const overviewView = await source('../src/components/kanban/board/WorkOverviewView.vue')
const planningView = await source('../src/components/kanban/board/PlanningView.vue')
const appsSection = await source('../src/components/layout/AppsSection.vue')
const mainMenu = await source('../src/components/main-menu/MainMenuItems.vue')
const windowsMenu = await source('../src/components/main-menu/WindowsMenuItems.vue')
const mobile = await source('../src/config/mobile.js')
const tasksApi = await source('../src/api/modules/tasks.js')
const uiStore = await source('../src/store/ui.js')

// ── The screen exists and is its own app ─────────────────────────────────────

test('Work overview is a real app backed by its own screen', () => {
  assert.match(
    apps,
    /'work-overview': \{\n    id: 'work-overview', title: 'Work overview', component: 'work-overview'/
  )
  assert.match(apps, /route: \(\) => \(\{ name: 'work-overview' \}\)/)
  assert.match(
    componentsMap,
    /'work-overview': lazy\(\(\) => import\('\.\.\/components\/kanban\/board\/WorkOverviewView\.vue'\)\)/
  )
  assert.match(router, /path: '\/work-overview',[\s\S]{0,140}name: 'work-overview'/)
  // Planning stays its own app: the overview looks BACK, Planning looks FORWARD.
  assert.match(apps, /id: 'planning', title: 'Planning', component: 'planning'/)
  assert.match(apps, /route: \(\) => \(\{ name: 'planning' \}\)/)
})

// ── The period is the filter of the view, default 3 days ─────────────────────

test('the period filter defaults to 3 days and drives the overview endpoint', () => {
  assert.match(
    tasksApi,
    /overview\(params = \{\}\) \{\n    return API\.get\(`\$\{BASE\}\/overview\$\{toQuery\(params\)\}`\)/
  )
  assert.match(overviewView, /const DEFAULT_DAYS = 3/)
  assert.match(overviewView, /\{ days: 3, label: '3 days' \}/)
  assert.match(overviewView, /const days = ref\(DEFAULT_DAYS\)/)
  assert.match(overviewView, /overview\.value = await API\.tasks\.overview\(\{/)
  assert.match(overviewView, /days: days\.value/)
  // The filter is visible and clickable, not a hidden constant.
  assert.match(overviewView, /data-ui="overview-period"/)
  assert.match(overviewView, /v-for="period in PERIODS"/)
  assert.match(overviewView, /@click="setPeriod\(period\.days\)"/)
})

// ── The recap itself ────────────────────────────────────────────────────────

test('the overview recaps the work done in the period', () => {
  assert.match(overviewView, /const totals = computed\(\(\) => overview\.value\?\.totals \|\| \{\}\)/)
  assert.match(overviewView, /const series = computed/)
  assert.match(overviewView, /const statuses = computed/)
  assert.match(overviewView, /const boards = computed/)
  assert.match(overviewView, /const tasks = computed/)
  // Day by day series, status distribution, boards that moved, recap rows.
  assert.match(overviewView, /data-ui="overview-series"/)
  assert.match(overviewView, /v-for="point in series"/)
  assert.match(overviewView, /v-for="status in statuses"/)
  assert.match(overviewView, /v-for="board in boards"/)
  assert.match(overviewView, /data-ui="overview-recap"/)
  assert.match(overviewView, /v-for="task in tasks"/)
  // The delta against the previous period is what makes the numbers readable.
  assert.match(overviewView, /totals\.value\.completed_previous/)
  assert.match(overviewView, /deltaLabel\(completedDelta\)/)
  // A recap row goes straight back to its board.
  assert.match(overviewView, /@click="openTaskBoard\(task\)"/)
})

// ── Overview → Planning → boards ────────────────────────────────────────────

test('the overview hands the manager over to Planning and then to the boards', () => {
  // Planning is the primary action of the screen.
  assert.match(overviewView, /data-ui="overview-open-planning"/)
  assert.match(
    overviewView,
    /function openPlanning\(\) \{\n  \$storex\.ui\.openApp\('planning'\)\n\}/
  )
  // From Planning back to the overview…
  assert.match(planningView, /data-ui="planning-back-overview"/)
  assert.match(planningView, /\$storex\.ui\.openWorkOverview\(\)/)
  assert.match(
    uiStore,
    /openWorkOverview\(\) \{\n      \$storex\.ui\.openApp\('work-overview'\)\n    \}/
  )
  // …and forward to the boards: the board's project is activated first, so the
  // click never lands on a same-named board of another project.
  assert.match(overviewView, /async function activateProjectOf\(projectId\) \{/)
  assert.match(overviewView, /await \$storex\.projects\.activeProjectChanged\(target\)/)
  assert.match(overviewView, /data-ui="overview-open-board"/)
  // Sprints open on their TIMELINE. `openApp` takes ONE payload object: a
  // second argument is dropped by the Vuex action, so the object form is the
  // only one that carries the board and the view.
  assert.match(
    overviewView,
    /appKey: 'tasks',[\s\S]{0,200}payload: \{[\s\S]{0,200}view: 'gantt'/
  )
  assert.doesNotMatch(overviewView, /openApp\('tasks', \{/)
})

// ── The screen resolves at build time ──────────────────────────────────────

test('the work area imports the API facade from its real module', async () => {
  // `@/api` is a DIRECTORY: Vite cannot resolve it and the dev server rejects
  // the whole screen with "Failed to resolve import \"@/api\"" (reported on
  // the Work overview). The facade lives in `@/api/api.js`.
  const files = []
  const walk = async (dir) => {
    for (const entry of await readdir(dir, { withFileTypes: true })) {
      const url = new URL(entry.name + (entry.isDirectory() ? '/' : ''), dir)
      if (entry.isDirectory()) await walk(url)
      else if (/\.(vue|js|ts|mjs)$/.test(entry.name)) files.push(url)
    }
  }
  await walk(new URL('../src/', import.meta.url))

  const offenders = []
  for (const url of files) {
    if (/from\s+['"]@\/api['"]/.test(await readFile(url, 'utf8'))) {
      offenders.push(url.pathname)
    }
  }
  assert.deepEqual(offenders, [], 'a directory import never resolves in Vite')

  // Both work-area screens import the facade from the file that defines it.
  assert.match(overviewView, /import \{ API \} from '@\/api\/api'/)
  assert.match(planningView, /import \{ API \} from '@\/api\/api'/)
})

// ── One entry point in every shell ──────────────────────────────────────────

test('the work area entry is the Work overview everywhere', () => {
  assert.match(appsSection, /label="Work overview"/)
  assert.match(appsSection, /appEnabled\('work-overview'\)/)
  assert.doesNotMatch(appsSection, /label="Planning"/)
  assert.match(mainMenu, /data-ui="menu-work-overview"/)
  assert.match(mainMenu, /openWorkOverview\(\)/)
  assert.match(windowsMenu, /label: 'Work overview'/)
  assert.match(
    mobile,
    /label: 'Work overview',[\s\S]{0,80}route: \{ name: 'work-overview' \}/
  )
  assert.match(mobile, /key: 'work-overview'/)
})
