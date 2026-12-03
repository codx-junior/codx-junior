/**
 * Desktop panels — only the ACTIVE tab of a group mounts its content.
 *
 * Reloading the desktop restores every saved tab of every group. Dockview
 * creates the content component of a panel as soon as the panel exists and
 * `store/views.js` adds panels with `renderer: 'always'`, so before this change
 * every restored tab ran its `onMounted` (fetches, sockets, timers) even though
 * the user only looks at the active tab. This test pins the gate:
 *
 *   • a panel without a dockview api (VibeDesktop) always renders;
 *   • a hidden tab renders nothing and mounts only when it becomes active;
 *   • once activated it stays mounted, so state survives tab switching;
 *   • the desktop registers the deferred map, not the eager one.
 *
 * Run with: node --test tests/*.test.mjs
 */
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'

const here = dirname(fileURLToPath(import.meta.url))
const source = path => readFile(resolve(here, path), 'utf8')

const {
  isPanelActive,
  watchPanelActivation,
  deferUntilActive,
  panelApiFrom
} = await import('../src/config/panelActivation.js')

/** Minimal dockview panel api: `isActive` plus a fake event emitter. */
function fakePanelApi(isActive) {
  const listeners = []
  return {
    isActive,
    disposed: 0,
    onDidActiveChange(fn) {
      listeners.push(fn)
      return {
        dispose: () => {
          const index = listeners.indexOf(fn)
          if (index >= 0) listeners.splice(index, 1)
        }
      }
    },
    emitActiveChange(active) {
      this.isActive = active
      for (const fn of [...listeners]) fn({ isActive: active })
    },
    get listenerCount() {
      return listeners.length
    }
  }
}

test('a component rendered outside a panel is not deferred', () => {
  assert.equal(panelApiFrom(undefined), null)
  assert.equal(isPanelActive(undefined), true)
  assert.equal(isPanelActive({}), true)
  // VibeDesktop passes plain app params, without any panel api.
  assert.equal(isPanelActive({ params: { app: { name: 'Tasks' } } }), true)
})

test('only the active panel of a group may mount its content', () => {
  assert.equal(isPanelActive({ api: { isActive: true } }), true)
  assert.equal(isPanelActive({ api: { isActive: false } }), false)
  // dockview-vue forwards the api inside `params`.
  assert.equal(isPanelActive({ params: { api: { isActive: false } } }), false)
})

test('a hidden tab mounts when it becomes active and then stays mounted', () => {
  const api = fakePanelApi(false)
  const activations = []
  const dispose = watchPanelActivation({ api }, () => activations.push('active'))

  assert.deepEqual(activations, [], 'nothing fires before the tab is opened')

  // Dockview reports deactivation too: it must not activate the panel.
  api.emitActiveChange(false)
  assert.deepEqual(activations, [])

  api.emitActiveChange(true)
  api.emitActiveChange(false)
  api.emitActiveChange(true)
  assert.deepEqual(
    activations,
    ['active', 'active'],
    'every activation is reported so the wrapper can stay mounted'
  )

  dispose()
  assert.equal(api.listenerCount, 0, 'the listener is released on unmount')
})

test('watchPanelActivation is a safe no-op without a dockview api', () => {
  assert.equal(typeof watchPanelActivation(undefined, () => {}), 'function')
  assert.equal(typeof watchPanelActivation({}, () => {}), 'function')
  watchPanelActivation(undefined, () => {})()
})

test('deferUntilActive returns a component that forwards params untouched', () => {
  const inner = { name: 'TasksScreen' }
  const wrapped = deferUntilActive(inner)
  assert.equal(wrapped.name, 'ActivePanelContent')
  assert.ok(wrapped.props.params, 'the dockview `params` prop is declared')
  assert.equal(typeof wrapped.setup, 'function')
})

test('the desktop registers the deferred map, not the eager one', async () => {
  const componentsMap = await source('../src/config/appComponentsMap.js')
  const desktop = await source('../src/components/desktop/Desktop.vue')

  assert.match(
    componentsMap,
    /export const DESKTOP_PANEL_COMPONENTS = \{[\s\S]*?deferUntilActive\(/,
    'the deferred map wraps the app components'
  )
  assert.match(
    componentsMap,
    /\.\.\.ADDITIONAL_COMPONENTS\s*\n\}/,
    'tab / header components stay eager'
  )
  assert.match(desktop, /DESKTOP_PANEL_COMPONENTS/)
  assert.doesNotMatch(
    desktop,
    /\.\.\.ALL_COMPONENTS,/,
    'registering the eager map would mount every restored tab again'
  )
})

test('panels still stay mounted so the desktop keeps its state', async () => {
  const views = await source('../src/store/views.js')
  assert.match(views, /const renderer = 'always'/)
})
