/**
 * Regression test: the Git panel must render inside a desktop dockview tab.
 *
 * The panel is a large options-API component mounted by `defineAsyncComponent`
 * (`config/appComponentsMap.js`), so a throw inside its render or one of its
 * computeds does not fail any unit test: dockview simply leaves a blank tab and
 * the browser console shows "[Vue warn] Unhandled error during execution of
 * component update at <AsyncComponentWrapper>". This test compiles the real SFC
 * with @vue/compiler-sfc, mounts it in jsdom with the tab params dockview
 * passes, feeds it the payloads the git API returns and asserts that rendering
 * never throws.
 */
import { readFileSync, writeFileSync, mkdirSync } from 'fs'
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { JSDOM } from 'jsdom'
import { parse } from '@vue/compiler-sfc'
import { compile } from '@vue/compiler-dom'

const SFC = 'src/components/repo/GitView.vue'
const BUILD_DIR = 'node_modules/.cache/codx-junior'
const MODULE = `${BUILD_DIR}/gitview.mjs`

function buildModule() {
  const { descriptor } = parse(readFileSync(SFC, 'utf8'), { filename: 'GitView.vue' })
  // Every local component is stubbed, and the list is DERIVED from the SFC
  // imports: a new child panel (CommitLogPanel was one) used to break the whole
  // harness with "ReferenceError: X is not defined" instead of testing anything.
  const componentNames = [...descriptor.script.content.matchAll(/^import\s+(\w+)\s+from\s+['"]@\/components\/[^'"]+['"]/gm)].map(
    (match) => match[1]
  )
  const STUBS = [
    `const __stub = (name) => ({ name, props: ['params'], render() { return null } })`,
    ...componentNames.map((name) => `const ${name} = __stub('${name}')`),
    `const onFileEvent = () => () => {}`,
    ''
  ].join('\n')
  const mixin = readFileSync('src/mixins/contextMenu.js', 'utf8')
    .replace(/^import .*$/gm, '')
    .replace(/^export default .*$/gm, '')
    .replace(/export (const|function|class) /g, 'const ')

  const script = descriptor.script.content
    .replace(/^import .*$/gm, '')
    .replace('export default', 'const __component =')

  // `prefixIdentifiers` keeps the render function out of `with`, so it can live
  // in an ES module; the runtime helpers resolve from the Vue namespace.
  const template = compile(descriptor.template.content, {
    mode: 'function',
    prefixIdentifiers: true
  }).code

  mkdirSync(BUILD_DIR, { recursive: true })
  writeFileSync(
    MODULE,
    [
      "import * as Vue from 'vue'",
      STUBS,
      mixin,
      script,
      'const render = (() => {',
      template,
      '})()',
      '__component.render = render',
      'export default __component',
      ''
    ].join('\n')
  )
}

function installDom() {
  const dom = new JSDOM('<!doctype html><html><body><div id="app"></div></body></html>', {
    url: 'http://localhost/'
  })
  globalThis.window = dom.window
  globalThis.document = dom.window.document
  Object.defineProperty(globalThis, 'navigator', {
    value: dom.window.navigator,
    configurable: true
  })
  globalThis.HTMLElement = dom.window.HTMLElement
  globalThis.Element = dom.window.Element
  globalThis.Node = dom.window.Node
  globalThis.SVGElement = dom.window.SVGElement
  globalThis.getComputedStyle = dom.window.getComputedStyle
  globalThis.requestAnimationFrame = (cb) => setTimeout(() => cb(Date.now()), 0)
  globalThis.matchMedia = () => ({
    matches: false,
    addEventListener() {},
    removeEventListener() {}
  })
  return dom
}

const PROJECT = {
  project_name: 'demo',
  abs_project_path: '/tmp/demo',
  codx_path: '/tmp/demo'
}

// Payloads returned by `GET /api/git/repo/info|branches|worktrees|conflicts`.
const INFO = {
  active_branch: 'main',
  repo_path: '/tmp/demo',
  project_path: '/tmp/demo',
  locked: false,
  ahead: 1,
  behind: 0,
  staged: [{ path: 'a.js', status: 'M' }],
  unstaged: [{ path: 'b.js', status: 'M' }],
  changed_files: [' M b.js', 'M  a.js', '?? c.js'],
  conflict_state: null
}
const BRANCHES = ['main', 'dev', 'feature/x']
const WORKTREES = [
  { path: '/tmp/demo', branch: 'main', is_main: true, changes: { staged: [], unstaged: [] } },
  {
    path: '/tmp/demo-wt',
    branch: 'feature/x',
    is_main: false,
    changes: {
      staged: [{ path: 'w.js', status: 'M' }],
      unstaged: [{ path: 'w.js', status: 'M' }]
    }
  }
]

// The params dockview actually passes to a panel created by
// `store/views.js → addPanelToDesktop`: the app registry params plus the app
// snapshot, the tab title and the first params. Mounting with the legacy
// `{ params }` shape only would miss a crash caused by the current one.
const DESKTOP_PARAMS = {
  ...{ project: PROJECT },
  app: {
    id: 'git-view',
    key: 'git-view',
    name: 'Repository',
    component: 'git-view',
    params: { project_id: 'demo' },
    initialParams: { project_id: 'demo' }
  },
  tabName: 'Repository',
  initialParams: { project_id: 'demo' }
}

async function mountWith(data) {
  const dom = installDom()
  const Vue = await import('vue')
  Object.assign(globalThis, Vue)
  const GitView = (await import(`../${MODULE}`)).default

  const storex = {
    projects: { activeProject: PROJECT, allProjects: [PROJECT], projectPermissions: {} },
    ui: { currentView: 'desktop', isMobile: false },
    views: {},
    session: { connected: false, users: [], events: [] },
    commitLog: { setRepoVisible() {} }
  }
  const errors = []
  const app = Vue.createApp(GitView, {
    params: data.desktopParams === false
      ? {
          params: { project: PROJECT },
          api: { onDidActiveGroupChange: () => ({ dispose() {} }) },
          containerApi: { onDidLayoutChange: () => ({ dispose() {} }) }
        }
      : { ...DESKTOP_PARAMS, ...(data.desktopParams || {}) }
  })
  // The SFC imports the store singleton (`$storex`) directly, and the module
  // build strips its import: expose it globally, the way the app does.
  globalThis.$storex = storex
  app.config.globalProperties.$storex = storex
  app.config.globalProperties.$api = {}
  app.config.globalProperties.$ui = { currentView: 'desktop' }
  app.config.errorHandler = (err) => errors.push(err)

  app.mount(dom.window.document.querySelector('#app'))
  const vm = app._instance.proxy

  for (const [key, value] of Object.entries(data)) {
    if (key === 'desktopParams') continue
    vm[key] = value
  }
  await Vue.nextTick()
  await new Promise((resolve) => setTimeout(resolve, 50))

  return { errors, html: dom.window.document.querySelector('#app').innerHTML, vm }
}

test('the Git panel renders inside a desktop tab without throwing', async () => {
  buildModule()
  const { errors, html } = await mountWith({})
  assert.deepEqual(
    errors.map((e) => e.message),
    []
  )
  assert.match(html, /git-view/)
})

test('a panel receives the real dockview params and still renders', async () => {
  const { errors, html } = await mountWith({})
  assert.deepEqual(
    errors.map((e) => e.message),
    []
  )
  assert.match(html, /git-view/)
})

test('an external review request applies to an already-open panel', async () => {
  const { errors, vm } = await mountWith({
    desktopParams: { tab: 'review', compareBranch: 'feature/x', compareTo: 'main' },
    info: INFO,
    branches: BRANCHES,
    worktrees: WORKTREES
  })
  assert.deepEqual(
    errors.map((e) => e.message),
    []
  )
  assert.equal(vm.activeTab, 'review')
})

test('loaded repository data re-renders the panel without throwing', async () => {
  const { errors, html } = await mountWith({
    info: INFO,
    branches: BRANCHES,
    worktrees: WORKTREES,
    loading: false
  })
  assert.deepEqual(
    errors.map((e) => e.message),
    []
  )
  assert.match(html, /main/)
})

// ── CISO status of the staged files ─────────────────────────────────────────
// The commit composer must say whether the gate is needed, whether there are
// issues in the staged files, or whether this exact content is already stamped.

const CISO_FINDINGS = {
  success: true,
  state: 'findings',
  staged: true,
  blocking: 1,
  findings: 2,
  paths: ['docs/card.json'],
  rules: ['aws-access-key'],
  details: [{ path: 'docs/card.json', rule_id: 'aws-access-key', severity: 'high', line: 3 }],
  approval: null,
  approval_applies: false,
  message: 'CISO: 1 blocking finding(s) in the staged files (docs/card.json).'
}

const CISO_STAMPED = {
  ...CISO_FINDINGS,
  state: 'approved',
  approval_applies: true,
  approval: { paths: ['docs/card.json'], rules: ['aws-access-key'], findings: 1, remaining: 900 },
  message: 'CISO: this exact staged content was approved for one commit.'
}

test('the CISO status of the staged files drives the composer badge', async () => {
  const { errors, vm } = await mountWith({ cisoStatus: CISO_FINDINGS })
  assert.deepEqual(
    errors.map((e) => e.message),
    []
  )
  // The commit composer lives in a child panel (stubbed here), so the contract
  // verified is the state the badge is rendered from.
  assert.equal(vm.cisoState(), 'findings')
  assert.equal(vm.cisoLabel(), 'CISO: issues')
  assert.equal(vm.cisoNeedsStamp(), true)
  assert.equal(vm.cisoClass(), 'badge-error')
  // The tooltip names the file and the rule, never the credential.
  assert.match(vm.cisoTitle(), /docs\/card\.json/)
  assert.match(vm.cisoTitle(), /aws-access-key/)
})

test('a stamped staged content shows the stamp instead of the stamp action', async () => {
  const { errors, vm } = await mountWith({ cisoStatus: CISO_STAMPED })
  assert.deepEqual(
    errors.map((e) => e.message),
    []
  )
  assert.equal(vm.cisoState(), 'approved')
  assert.equal(vm.cisoApproved(), true)
  assert.equal(vm.cisoNeedsStamp(), false)
  assert.equal(vm.cisoLabel(), 'CISO: stamped')
})

test('a clean index needs no action at all', async () => {
  const { errors, vm } = await mountWith({
    cisoStatus: { ...CISO_FINDINGS, state: 'clean', blocking: 0, paths: [], rules: [], details: [], message: 'CISO: nothing blocking.' }
  })
  assert.deepEqual(
    errors.map((e) => e.message),
    []
  )
  assert.equal(vm.cisoState(), 'clean')
  assert.equal(vm.cisoNeedsStamp(), false)
  assert.equal(vm.cisoApproved(), false)
})

test('the composer renders the CISO badge and its two actions', () => {
  const sfc = readFileSync(SFC, 'utf8')
  assert.match(sfc, /data-ui="git-ciso-status"/)
  assert.match(sfc, /v-if="cisoNeedsStamp\(\)"/)
  assert.match(sfc, /@click="stampCiso"/)
  assert.match(sfc, /v-if="cisoApproved\(\)"/)
  assert.match(sfc, /@click="revokeCiso"/)
})

test('a repository with conflicts and a lock re-renders without throwing', async () => {
  const { errors } = await mountWith({
    info: { ...INFO, locked: true, lock_path: '.git/index.lock', conflict_state: { operation: 'merge', files: ['a.js'] } },
    branches: BRANCHES,
    worktrees: [],
    activeTab: 'repository'
  })
  assert.deepEqual(
    errors.map((e) => e.message),
    []
  )
})

// ── the live dockview instances that travel with the panel params ───────────
// `dockview-vue` mounts a panel with `{ params, api, containerApi }`: `api` and
// `containerApi` are LIVE dockview objects whose graph is huge and rebuilt on
// every property access. A `deep: true` watcher over that bag walks it until the
// stack dies:
//   RangeError: Maximum call stack size exceeded
//       at traverse (chunk-*.js:2303)
//       at traverse (chunk-*.js:2325)
// Dockview swallows the throw into a blank tab, which is exactly the reported
// desktop-mode failure. The fake below reproduces the mechanism: every access
// builds a NEW node, so a deep traverse can never deduplicate and recurses
// forever.
function liveDockviewApi(depth = 0) {
  const node = {
    onDidActiveGroupChange: () => ({ dispose() {} }),
    onDidLayoutChange: () => ({ dispose() {} })
  }
  Object.defineProperty(node, 'panel', {
    enumerable: true,
    get: () => (depth > 20000 ? {} : liveDockviewApi(depth + 1))
  })
  return node
}

test('the live dockview api objects are never deep-traversed', async () => {
  const { errors, html } = await mountWith({
    desktopParams: {
      api: liveDockviewApi(),
      containerApi: liveDockviewApi(),
      tabLocation: undefined
    }
  })
  assert.deepEqual(
    errors.map((e) => e.message),
    []
  )
  assert.match(html, /git-view/)
})

test('a review request arrives inside the dockview params bag', async () => {
  const { errors, vm } = await mountWith({
    desktopParams: {
      // The real desktop shape: the arguments are nested one level down.
      params: {
        project: { ...PROJECT, project_name: 'nested-demo' },
        tab: 'review',
        compareBranch: 'feature/x',
        compareTo: 'main'
      },
      api: liveDockviewApi(),
      containerApi: liveDockviewApi()
    },
    info: INFO,
    branches: BRANCHES,
    worktrees: WORKTREES
  })
  assert.deepEqual(
    errors.map((e) => e.message),
    []
  )
  assert.equal(vm.project.project_name, 'nested-demo')
  assert.equal(vm.activeTab, 'review')
  assert.equal(vm.reviewComparison.from, 'feature/x')
  assert.equal(vm.reviewComparison.to, 'main')
})
