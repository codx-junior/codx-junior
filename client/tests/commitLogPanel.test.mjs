/**
 * Regression test: the commit log panel must render inside the Git panel.
 *
 * The reported failure was "Repository could not be displayed —
 * Cannot read properties of undefined (reading 'commitLog')" whenever the Git
 * panel opened (single and desktop mode alike). The panel read the store as
 * `$storex.state.commitLog.loading`, but `useAccessor()` from typed-vuex only
 * creates a `state` property from the **root** state fields, and the root state
 * of `src/store/index.js` is `{}`: `$storex.state` is `undefined` and the very
 * first computed evaluation of the panel threw, taking the whole Git view down
 * through the `errorCaptured` boundary of `AppRouteView.vue`.
 *
 * The module accessor already exposes its own state (`$storex.commitLog.loading`)
 * and its getters, so the fix is to read it there. This test mounts the REAL
 * SFC against a REAL vuex store built like `src/store/index.js` (typed-vuex
 * accessor included), so a regression fails here instead of in the browser.
 *
 * Run with: node --test tests/*.test.mjs
 */
import { readFileSync, writeFileSync, mkdirSync, readdirSync, statSync } from 'fs'
import { join } from 'path'
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { JSDOM } from 'jsdom'
import { parse } from '@vue/compiler-sfc'
import { compile } from '@vue/compiler-dom'

const SFC = 'src/components/repo/CommitLogPanel.vue'
const BUILD_DIR = 'node_modules/.cache/codx-junior'
const MODULE = `${BUILD_DIR}/commitlogpanel.mjs`

function buildModule() {
  const { descriptor } = parse(readFileSync(SFC, 'utf8'), { filename: 'CommitLogPanel.vue' })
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
      // The real accessor, injected by the test before this module is imported
      // (the SFC imports `$storex` from the app store, which needs the browser).
      'const $storex = globalThis.__CODX_STOREX__',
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
  return dom
}

/** Store built exactly like `src/store/index.js` (empty root state). */
async function createAccessor() {
  const { createStore } = await import('vuex')
  const { useAccessor } = await import('typed-vuex')
  const commitLog = await import('../src/store/commitLog.js')
  const pattern = {
    state() {
      return {}
    },
    modules: { commitLog }
  }
  const store = createStore(pattern)
  return { store, accessor: useAccessor(store, pattern) }
}

async function mountPanel({ api, accessor }) {
  const { createApp, nextTick } = await import('vue')
  globalThis.__CODX_STOREX__ = accessor
  buildModule()
  const Panel = (await import(`../${MODULE}`)).default
  const errors = []
  const app = createApp(Panel, { api })
  app.config.errorHandler = (error) => errors.push(error)
  app.config.warnHandler = (message) => errors.push(new Error(message))
  const host = document.getElementById('app')
  host.innerHTML = ''
  const vm = app.mount(host)
  await nextTick()
  await new Promise((resolve) => setTimeout(resolve, 0))
  return { app, vm, errors, nextTick, html: () => host.innerHTML }
}

test('the accessor has no root state: reading $storex.state throws (the old bug)', async () => {
  installDom()
  const { accessor } = await createAccessor()
  // Documents WHY the panel must not read `$storex.state`: the accessor only
  // mirrors the (empty) root state, and the crash message is the one reported.
  assert.equal(accessor.state, undefined)
  assert.throws(() => accessor.state.commitLog?.loading, {
    message: "Cannot read properties of undefined (reading 'commitLog')"
  })
  // The module accessor exposes its state fields and getters instead.
  assert.equal(accessor.commitLog.loading, false)
  assert.deepEqual(accessor.commitLog.entries, [])
  assert.equal(accessor.commitLog.runningCount, 0)
})

test('the commit log panel renders with a live store (no undefined read)', async () => {
  installDom()
  const { store, accessor } = await createAccessor()
  const calls = []
  const api = {
    repo: {
      commitLog: async (params) => {
        calls.push(params)
        return { attempts: [] }
      }
    }
  }
  const { app, vm, errors, nextTick, html } = await mountPanel({ api, accessor })

  assert.deepEqual(
    errors.map((error) => error.message),
    []
  )
  assert.match(html(), /Commit log/)
  // Collapsed with an empty log: no running badge and no in-progress notice
  assert.doesNotMatch(html(), /Commit in progress/)
  // The panel loads the backend log on mount (never rejects on a failed load)
  assert.equal(calls.length, 1)
  assert.equal(vm.loading, false)

  store.commit('commitLog/setLoading', true)
  await nextTick()
  assert.equal(vm.loading, true)
  assert.equal(vm.$el.querySelector('button.ml-auto').disabled, true)
  assert.match(html(), /fa-spin/)

  store.commit('commitLog/setLoading', false)
  store.commit('commitLog/setAttempts', [
    {
      id: 'a1',
      status: 'success',
      commit: 'abcdef1234567890',
      short_commit: 'abcdef12',
      branch: 'main',
      message: 'feat: something',
      file_count: 2,
      duration_ms: 1500,
      finished_at: new Date().toISOString()
    },
    { id: 'a2', status: 'failed', branch: 'main', message: 'wip', error: 'nothing to commit' }
  ])
  await nextTick()
  assert.equal(vm.entries.length, 2)
  assert.equal(vm.runningCount, 0)
  // Collapsed the header only shows the count; the rows render once expanded
  assert.match(html(), /badge-ghost">2</)

  store.commit('commitLog/setRunning', { id: 'r1', status: 'running', message: 'pending' })
  await nextTick()
  assert.equal(vm.runningCount, 1)
  assert.match(html(), /1 running/)
  assert.equal(vm.entries[0].id, 'r1')

  vm.$el.querySelector('button[aria-expanded]').click()
  await nextTick()
  assert.equal(vm.open, true)
  assert.match(html(), /Committed/)
  assert.match(html(), /abcdef12/)
  assert.match(html(), /Failed/)
  assert.match(html(), /nothing to commit/)
  assert.match(html(), /Running/)
  // Expanding reloads the history from the backend
  assert.equal(calls.length, 2)

  app.unmount()
})

/** Source files of the app (no build output, no dependencies). */
function sourceFiles(dir = 'src') {
  const files = []
  for (const entry of readdirSync(dir)) {
    const path = join(dir, entry)
    if (statSync(path).isDirectory()) {
      files.push(...sourceFiles(path))
    } else if (/\.(vue|js|mjs|ts)$/.test(entry)) {
      files.push(path)
    }
  }
  return files
}

/** Drop comments so documentation about the bug does not match the guard. */
function stripComments(code) {
  return code.replace(/\/\*[\s\S]*?\*\//g, '').replace(/<!--[\s\S]*?-->/g, '').replace(/^\s*\/\/.*$/gm, '')
}

test('no source file reads the root state of the typed-vuex accessor', () => {
  const offenders = []
  for (const file of sourceFiles()) {
    const code = stripComments(readFileSync(file, 'utf8'))
    const match = code.match(/\$storex\.(state|getters|rootState)\b/)
    if (match) offenders.push(`${file}: ${match[0]}`)
  }
  assert.deepEqual(
    offenders,
    [],
    'Use the module accessor ($storex.commitLog.loading); $storex.state does not exist'
  )
})

test('the module accessor exposes every method the Git view calls', async () => {
  installDom()
  const { accessor } = await createAccessor()
  // GitView.vue calls setRepoVisible on mount/unmount and commit() from the
  // composer: they must live on the module accessor, not on a root `state`.
  assert.equal(typeof accessor.commitLog.setRepoVisible, 'function')
  assert.equal(typeof accessor.commitLog.load, 'function')
  assert.equal(typeof accessor.commitLog.commit, 'function')
  assert.equal(accessor.commitLog.repoVisible, false)
})

/**
 * Store built like `src/store/index.js` but WITHOUT the commitLog module.
 *
 * The reported failure was a panel taking the whole repository view down, so the
 * panel must render (and stay harmless) even when the store module it reads is
 * absent: a Git panel that loses its history is acceptable, a Git panel that
 * cannot be opened is not.
 */
async function createAccessorWithoutCommitLog() {
  const { createStore } = await import('vuex')
  const { useAccessor } = await import('typed-vuex')
  const pattern = {
    state() {
      return {}
    },
    modules: {}
  }
  const store = createStore(pattern)
  return useAccessor(store, pattern)
}

test('the panel renders when the commitLog module is missing (no crash)', async () => {
  installDom()
  const accessor = await createAccessorWithoutCommitLog()
  const { app, errors, html } = await mountPanel({ api: null, accessor })
  assert.deepEqual(
    errors.map((error) => error.message),
    []
  )
  assert.match(html(), /Commit log/)
  assert.match(html(), /No commit attempts recorded yet|Commit log/)
  app.unmount()
})
