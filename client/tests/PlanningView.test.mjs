/**
 * Planning contract: ONE planning entry point with a real roadmap, a pace
 * prediction and early alarms, scoped to the CURRENT project.
 *
 * The old behaviour that broke was: the Tasks view preselected every project of
 * the company (one request read the whole installation, so it failed once there
 * were many tasks) and "Planning" was an alias of the board panel asking for a
 * `view: 'planning'` the board never implemented, so it opened the task table.
 *
 * Run with: node --test tests/*.test.mjs
 */
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

const source = path => readFile(new URL(path, import.meta.url), 'utf8')

const apps = await source('../src/config/apps.js')
const componentsMap = await source('../src/config/appComponentsMap.js')
const router = await source('../src/router/index.ts')
const planningView = await source('../src/components/kanban/board/PlanningView.vue')
const globalTasks = await source('../src/views/GlobalTasksView.vue')
const planningStore = await source('../src/store/planning.js')
const appsSection = await source('../src/components/layout/AppsSection.vue')
const mainMenu = await source('../src/components/main-menu/MainMenuItems.vue')
const windowsMenu = await source('../src/components/main-menu/WindowsMenuItems.vue')
const mobile = await source('../src/config/mobile.js')
const tasksApi = await source('../src/api/modules/tasks.js')

// ── The task table no longer reads the whole installation ────────────────────

test('the Tasks table preselects the current project, not every company project', () => {
  assert.match(globalTasks, /function defaultProjectIds\(\) \{/)
  // Company scope survives ONLY for the company Activity embed (showDateFilter).
  assert.match(globalTasks, /if \(props\.showDateFilter && \$storex\.company\?\.loaded\)/)
  const body = globalTasks.slice(globalTasks.indexOf('function defaultProjectIds()'))
  const scoped = body.slice(0, body.indexOf('const scopeProjectIds'))
  assert.doesNotMatch(scoped, /\$storex\.company\?\.loaded\) return/)
  assert.match(scoped, /if \(activeProject\.value\?\.project_id\) ids\.push/)
})

test('the planning store is scoped to the active project', () => {
  assert.doesNotMatch(planningStore, /companyProjects/)
  assert.match(
    planningStore,
    /const activeProjectId = \$storex\.projects\.activeProject\?\.project_id/
  )
  assert.match(planningStore, /const projectIds = activeProjectId \? \[activeProjectId\] : null/)
})

// ── Planning is its own screen ───────────────────────────────────────────────

test('Planning is a real app backed by PlanningView, not a board alias', () => {
  assert.match(
    apps,
    /id: 'planning', title: 'Planning', component: 'planning'/
  )
  assert.match(apps, /route: \(\) => \(\{ name: 'planning' \}\)/)
  assert.doesNotMatch(apps, /component: 'tasks', icon: 'fa-solid fa-diagram-project'/)
  assert.match(
    componentsMap,
    /'planning': lazy\(\(\) => import\('\.\.\/components\/kanban\/board\/PlanningView\.vue'\)\)/
  )
  assert.match(router, /path: '\/planning',[\s\S]{0,120}name: 'planning'/)
})

// ── Real time roadmap, predictions and early alarms ──────────────────────────

test('the planning view renders the roadmap, the prediction and the early alarms', () => {
  assert.match(tasksApi, /plan\(params = \{\}\) \{\n    return API\.get\(`\$\{BASE\}\/plan\$\{toQuery\(params\)\}`\)/)
  assert.match(planningView, /API\.tasks\.plan\(/)
  assert.match(planningView, /Roadmap/)
  assert.match(planningView, /Prediction/)
  assert.match(planningView, /Early alarms/)
  assert.match(planningView, /const prediction = computed\(\(\) => plan\.value\?\.prediction/)
  assert.match(planningView, /const buckets = computed\(\(\) => plan\.value\?\.buckets/)
  assert.match(planningView, /const alarms = computed\(\(\) => plan\.value\?\.alarms/)
  // Real time: poll + socket events.
  assert.match(planningView, /setInterval\(refresh, PLAN_REFRESH_MS\)/)
  assert.match(planningView, /'codx-junior-task'/)
  // Scope default of the view: the current project.
  assert.match(planningView, /projectId\.value = activeProject\.value\?\.project_id \|\| ''/)
})

// ── Boards and sprints: a manager navigates the hybrid team's flow ──────────

test('the planning view navigates to every board and sprint with its flow', () => {
  // The planning payload carries the boards, not only the tasks: the flow of
  // each board and who carries it (AI profiles vs humans).
  assert.match(planningView, /const boards = computed\(\(\) => plan\.value\?\.boards \|\| \[\]\)/)
  assert.match(planningView, /const hybrid = computed\(\(\) => \{/)
  assert.match(planningView, /ai_open/)
  assert.match(planningView, /human_open/)
  assert.match(planningView, /ai_share|hybrid\.aiShare/)
  // A board card opens the Kanban board (sprints are boards too).
  assert.match(planningView, /async function openBoard\(board\) \{/)
  assert.match(
    planningView,
    /\$storex\.ui\.openApp\(\{[\s\S]{0,120}appKey: 'tasks',[\s\S]{0,160}board: title,/
  )
  assert.match(planningView, /@click="openBoard\(board\)"/)
  // Flow and design: the columns of the board with their work in progress.
  assert.match(planningView, /v-for="board in filteredBoards"/)
  assert.match(planningView, /v-for="column in board\.columns"/)
  assert.match(planningView, /board\.is_sprint/)
  assert.match(planningView, /board\.parent_title/)
  assert.match(planningView, /board\.in_flight/)
  assert.match(planningView, /board\.blocked/)
  // The hybrid team behind the board: every carrier of the work, AI profile or
  // human, with its share of the board.
  assert.match(planningView, /v-for="person in board\.people/)
  assert.match(planningView, /person\.kind === 'profile'/)
  // Manager navigation: the whole scope, only boards, only sprints, or the
  // boards that need a decision.
  assert.match(planningView, /const FLOW_FILTERS = \[/)
  assert.match(planningView, /key: 'sprints'/)
  assert.match(planningView, /key: 'attention'/)
  // Reachable by UI automation.
  assert.match(planningView, /data-ui="planning-boards"/)
})

test('a board of another project opens in its own project, sprints on their timeline', () => {
  // The scope is a manager FILTER: a board of the list may belong to a project
  // that is not the active one. The canvas always renders the ACTIVE project's
  // boards, so the click must activate the board's project first — otherwise
  // the manager lands on a same-named board of the wrong project.
  assert.match(planningView, /async function activateProjectOf\(projectId\) \{/)
  assert.match(
    planningView,
    /if \(id === String\(activeProject\.value\?\.project_id \|\| ''\)\) return/
  )
  assert.match(planningView, /await \$storex\.projects\.activeProjectChanged\(target\)/)
  assert.match(planningView, /await activateProjectOf\(board\.project_id\)/)
  assert.match(planningView, /async function openTask\(task\) \{/)
  assert.match(planningView, /await activateProjectOf\(task\?\.project_id\)/)
  // A sprint is a board: it opens where its flow is visible in time.
  assert.match(planningView, /board\.is_sprint \? \{ view: 'gantt' \} : \{\}/)
  // The requested view travels through the app definition (dockview params and
  // the single-mode route query), never lost on the way to the board.
  assert.match(
    apps,
    /desktopParams: p => \(\{[\s\S]{0,240}\.\.\.\(p\.view \? \{ view: p\.view \} : \{\}\)/
  )
  assert.match(apps, /\.\.\.\(p\.view \? \{ query: \{ view: p\.view \} \} : \{\}\)/)
  // The navigation is addressable by UI automation (board and sprint cards).
  assert.match(planningView, /data-ui="planning-open-board"/)
})

// ── Menu: only Planning, grouped by category, Home alone at the top ──────────

test('the left bar has no Tasks entry and leads the work area with the overview', () => {
  assert.doesNotMatch(appsSection, /label="Tasks"/)
  assert.doesNotMatch(appsSection, /appEnabled\('task-list'\)/)
  // The work area STARTS at the Work overview; Planning is one click inside.
  assert.match(appsSection, /label="Work overview"/)
  assert.match(appsSection, /appEnabled\('work-overview'\)/)
  assert.doesNotMatch(appsSection, /label="Planning"/)
})

test('the left bar is grouped by category with Home alone at the top', () => {
  const home = appsSection.indexOf('label="Home"')
  const work = appsSection.indexOf('>\n        Work\n      </div>')
  const communication = appsSection.indexOf('>\n        Communication\n      </div>')
  const build = appsSection.indexOf('>\n        Build\n      </div>')

  assert.ok(home > -1, 'Home item is missing')
  assert.ok(work > home, 'the Work group must come after Home')
  assert.ok(communication > work, 'the Communication group must follow Work')
  assert.ok(build > communication, 'the Build group must follow Communication')
  // Home is alone: the first group label comes after it, never before.
  assert.equal(appsSection.slice(0, work).includes('Home'), true)
})

test('the Tasks entries are gone from the menus and the mobile shell', () => {
  assert.doesNotMatch(mainMenu, /menu-tasks/)
  assert.doesNotMatch(mainMenu, />\s*Tasks\s*</)
  assert.doesNotMatch(windowsMenu, /action: 'task-list'/)
  assert.doesNotMatch(windowsMenu, /label: 'Tasks'/)
  assert.doesNotMatch(mobile, /key: 'task-list'/)
  assert.match(
    mobile,
    /label: 'Work overview',[\s\S]{0,80}route: \{ name: 'work-overview' \}/
  )
  // The entry of the work area is the Work overview everywhere; Planning is
  // the hand-over inside it (Work overview → Planning → boards).
  assert.match(mainMenu, /openWorkOverview\(\)/)
  assert.match(mainMenu, /data-ui="menu-work-overview"/)
  assert.match(windowsMenu, /label: 'Work overview'/)
})

test('a board opens with its payload, and a sprint with the timeline view', () => {
  // The Vuex `openApp` action takes ONE payload: a second argument is dropped
  // by the action signature, so `openApp('tasks', { board })` opened the canvas
  // WITHOUT the board and without the requested view. Every board navigation
  // must carry the payload object.
  assert.doesNotMatch(planningView, /openApp\('tasks', \{/)
  assert.match(
    planningView,
    /appKey: 'tasks',[\s\S]{0,240}payload: \{[\s\S]{0,240}view: 'gantt'/
  )
  // The view still travels through the app definition in both modes.
  assert.match(apps, /desktopParams: p => \(\{[\s\S]{0,240}view: p\.view/)
  assert.match(apps, /query: \{ view: p\.view \}/)
})
