/**
 * Frontend automation executor — targeting, scoping and dispatch.
 *
 *   node --test tests/uiAutomation.test.mjs
 *
 * The `ui_action` tool publishes an intent and this module applies it in the
 * browser that shows the conversation. These tests pin the three things that
 * make it safe and useful without a real DOM:
 *   • a target resolves through data-ui → CSS selector → visible text,
 *   • an action meant for another chat/project is ignored,
 *   • navigation is delegated to $navigation (route or desktop panel).
 */
import assert from 'node:assert/strict'
import test from 'node:test'

import {
  UI_ACTION_EVENT,
  applyUiAction,
  describeUiAction,
  handleUiActionEvent,
  looksLikeSelector,
  scopeMatches,
  selectTarget
} from '../src/utils/uiAutomation.js'

/** Minimal element double: only what the executor touches. */
function fakeElement({ text = '', visible = true, value = '' } = {}) {
  const el = {
    textContent: text,
    value,
    clicks: 0,
    style: {},
    click() {
      this.clicks += 1
    },
    getClientRects() {
      return visible ? [{}] : []
    },
    getBoundingClientRect() {
      return { left: 10, top: 20, width: 30, height: 30 }
    },
    scrollIntoView() {
      this.scrolled = true
    },
    focus() {
      this.focused = true
    },
    dispatchEvent(event) {
      this.lastEvent = event?.type
    },
    appendChild() {},
    setAttribute() {}
  }
  return el
}

/** Document double: answers the three selectors the resolver uses. */
function fakeDocument({ anchors = {}, selectorMatches = [], clickables = [] } = {}) {
  return {
    body: { appendChild() {} },
    getElementById() {
      return null
    },
    createElement() {
      return fakeElement()
    },
    defaultView: { Event: class { constructor(type) { this.type = type } }, setTimeout() {} },
    querySelectorAll(selector) {
      const anchored = selector.match(/^\[data-ui="(.*)"\]$/)
      if (anchored) return anchors[anchored[1]] || []
      // A real selector (`.row > button`) is answered from `selectorMatches`;
      // the executor's own clickable crawl starts with `button`.
      if (selector.startsWith('.') || selector.startsWith('#')) return selectorMatches
      if (selector.includes('button')) return clickables
      return selectorMatches
    }
  }
}

test('the event name matches the one the API publishes', () => {
  // api/codx/junior/tools/ui_tools.py -> UI_ACTION_EVENT
  assert.equal(UI_ACTION_EVENT, 'codx-junior-ui-action')
})

test('looksLikeSelector separates anchors from CSS selectors', () => {
  assert.equal(looksLikeSelector('project-folder-icon'), false)
  assert.equal(looksLikeSelector('Save'), false)
  assert.equal(looksLikeSelector('.file-row > button'), true)
  assert.equal(looksLikeSelector('#save'), true)
  assert.equal(looksLikeSelector('input[type="file"]'), true)
})

test('a data-ui anchor wins over text and selectors', () => {
  const icon = fakeElement()
  const doc = fakeDocument({
    anchors: { 'project-folder-icon': [icon] },
    selectorMatches: [fakeElement({ text: 'other' })],
    clickables: [fakeElement({ text: 'project-folder-icon' })]
  })
  assert.equal(selectTarget(doc, 'project-folder-icon'), icon)
})

test('hidden elements are skipped while a visible one exists', () => {
  const hidden = fakeElement({ visible: false })
  const shown = fakeElement()
  const doc = fakeDocument({ anchors: { anchor: [hidden, shown] } })
  assert.equal(selectTarget(doc, 'anchor'), shown)
})

test('an unknown anchor falls back to the visible text of a button', () => {
  const save = fakeElement({ text: 'Save' })
  const doc = fakeDocument({ clickables: [fakeElement({ text: 'Cancel' }), save] })
  assert.equal(selectTarget(doc, 'Save'), save)
})

test('a CSS selector is used when the target looks like one', () => {
  const button = fakeElement()
  const doc = fakeDocument({ selectorMatches: [button] })
  assert.equal(selectTarget(doc, '.file-row > button'), button)
})

test('an action for another chat or project never runs', () => {
  const scope = { chatId: 'chat-1', codxPath: '/proj/.codx' }
  assert.equal(scopeMatches({ chat_id: 'chat-1', codx_path: '/proj/.codx' }, scope), true)
  assert.equal(scopeMatches({ chat_id: 'chat-2' }, scope), false)
  assert.equal(scopeMatches({ codx_path: '/other/.codx' }, scope), false)
  // An action with no scope (older client / manual test) still applies.
  assert.equal(scopeMatches({ action: 'highlight' }, scope), true)
})

test('navigate is delegated to $navigation with the app key', () => {
  const opened = []
  const result = applyUiAction(
    { action: 'navigate', kind: 'app', target: 'file-explorer' },
    { storex: { $navigation: { openApp: (key) => opened.push(key) } } }
  )
  assert.equal(result.ok, true)
  assert.deepEqual(opened, ['file-explorer'])
})

test('a path target pushes the router instead of an app', () => {
  const paths = []
  const result = applyUiAction(
    { action: 'navigate', kind: 'path', target: '/proj/files' },
    { storex: { $navigation: { openPath: (path) => paths.push(path) } } }
  )
  assert.equal(result.ok, true)
  assert.deepEqual(paths, ['/proj/files'])
})

test('highlight rings the anchor and paints the reason', () => {
  const icon = fakeElement()
  const doc = fakeDocument({ anchors: { 'project-folder-icon': [icon] } })
  const result = applyUiAction(
    { action: 'highlight', target: 'project-folder-icon', reason: 'cubes icon' },
    { storex: {}, doc }
  )
  assert.equal(result.ok, true)
  assert.equal(icon.scrolled, true, 'the element is brought into view')
})

test('click presses the element', () => {
  const button = fakeElement({ text: 'Save' })
  const doc = fakeDocument({ clickables: [button] })
  const result = applyUiAction({ action: 'click', target: 'Save' }, { storex: {}, doc })
  assert.equal(result.ok, true)
  assert.equal(button.clicks, 1)
})

test('fill writes the value and fires input + change', () => {
  const input = fakeElement()
  const doc = fakeDocument({ anchors: { search: [input] } })
  const result = applyUiAction(
    { action: 'fill', target: 'search', value: 'hello' },
    { storex: {}, doc }
  )
  assert.equal(result.ok, true)
  assert.equal(input.value, 'hello')
  assert.equal(input.lastEvent, 'change')
})

test('a missing target is reported, never silently ignored', async () => {
  const doc = fakeDocument()
  const result = await handleUiActionEvent(
    { action: 'highlight', target: 'ghost' },
    { storex: {}, doc, waitMs: 0 }
  )
  assert.equal(result.ok, false)
  assert.match(result.message, /could not find "ghost"/)
})

test('an event for another chat is skipped without touching the UI', async () => {
  const button = fakeElement({ text: 'Save' })
  const doc = fakeDocument({ clickables: [button] })
  const result = await handleUiActionEvent(
    { action: 'click', target: 'Save', chat_id: 'other-chat' },
    { storex: { $navigation: { getChatId: () => 'chat-1' } }, doc }
  )
  assert.equal(result.skipped, true)
  assert.equal(button.clicks, 0)
})

test('describeUiAction explains every action for the notification', () => {
  assert.equal(describeUiAction({ action: 'navigate', target: 'file-explorer' }), 'Opening file-explorer')
  assert.equal(describeUiAction({ action: 'highlight', target: 'cubes' }), 'Showing cubes')
  assert.equal(describeUiAction({ action: 'click', target: 'Save' }), 'Clicking Save')
  assert.equal(
    describeUiAction({ action: 'open_project', project_name: 'Payments', target: 'p1' }),
    'Opening project Payments'
  )
})

test('open_project switches the project and opens its tasks', async () => {
  const project = { project_id: 'p1', project_name: 'Payments', codx_path: '/tmp/p1' }
  const opened = []
  const switched = []
  const storex = {
    $voice: { session: null },
    projects: {
      allProjects: [project],
      activeProject: { project_id: 'p0' },
      activeProjectChanged: async value => switched.push(value)
    },
    $navigation: { openApp: app => opened.push(app) }
  }

  const result = await applyUiAction(
    { action: 'open_project', target: 'p1' },
    { storex, doc: fakeDocument() }
  )

  assert.equal(result.ok, true)
  assert.deepEqual(switched, [project])
  assert.deepEqual(opened, ['tasks'])
})

test('open_project is refused while a voice call is active', async () => {
  const project = { project_id: 'p1', project_name: 'Payments' }
  const storex = {
    $voice: { session: { status: 'active' } },
    projects: { allProjects: [project], activeProject: project },
    $navigation: { openApp() { throw new Error('must not navigate') } }
  }

  const result = await applyUiAction(
    { action: 'open_project', target: 'Payments' },
    { storex, doc: fakeDocument() }
  )

  assert.equal(result.ok, false)
  assert.match(result.message, /cannot switch projects/i)
})

test('open_chat loads and opens the target task', async () => {
  const project = { project_id: 'p1', project_name: 'Payments' }
  const loaded = []
  const opened = []
  const storex = {
    $voice: { session: null },
    projects: { allProjects: [project], activeProject: project },
    chats: {
      chats: {},
      allChats: [{ id: 't1', name: 'Fix login', owner_project_id: 'p1' }],
      loadChat: async payload => loaded.push(payload)
    },
    $navigation: { chats: { open: (id, name) => opened.push([id, name]) } }
  }

  const result = await applyUiAction(
    { action: 'open_chat', target: 't1', project_id: 'p1' },
    { storex, doc: fakeDocument() }
  )

  assert.equal(result.ok, true)
  assert.deepEqual(loaded, [{ id: 't1', owner_project_id: 'p1' }])
  assert.deepEqual(opened, [['t1', 'Fix login']])
})

// ── The answer: what the client reports back ────────────────────────────────
// Applying an action is followed by a report to the API (outcome, screen and
// the `[data-ui]` anchors of that screen). Imported here with the tests that
// use it so the block above keeps testing the executor alone.
import {
  UI_ACTION_RESULT_EVENT,
  buildUiActionResult,
  collectAnchors,
  reportUiActionResult
} from '../src/utils/uiAutomation.js'

/** Document double declaring `[data-ui]` anchors for the report. */
function anchorDocument(names, { path = '/proj/files', title = 'codx-junior' } = {}) {
  const elements = names.map((name) => ({
    tagName: 'BUTTON',
    textContent: name.replace(/-/g, ' '),
    getAttribute: (key) => (key === 'data-ui' ? name : null),
    getClientRects: () => [{}]
  }))
  return {
    location: { pathname: path },
    title,
    querySelectorAll: (selector) => (selector === '[data-ui]' ? elements : [])
  }
}

test('the result event name matches the one the API listens to', () => {
  // api/codx/junior/tools/ui_feedback.py -> UI_ACTION_RESULT_EVENT
  assert.equal(UI_ACTION_RESULT_EVENT, 'codx-junior-ui-action-result')
})

test('collectAnchors reports every data-ui name exactly once', () => {
  const doc = anchorDocument(['project-folder-icon', 'search', 'project-folder-icon'])
  const anchors = collectAnchors(doc)
  assert.deepEqual(anchors.map((anchor) => anchor.name), ['project-folder-icon', 'search'])
  assert.equal(anchors[0].label, 'project folder icon')
  assert.equal(anchors[0].tag, 'button')
})

test('the report carries the outcome, the screen and the anchors', () => {
  const report = buildUiActionResult(
    { action: 'highlight', target: 'project-folder-icon', chat_id: 'chat-1', codx_path: '/p/.codx' },
    { ok: false, missing: true, message: 'I could not find it' },
    { doc: anchorDocument(['project-folder-icon']), ts: 1700000000000 }
  )
  assert.equal(report.ok, false)
  assert.equal(report.missing, true)
  assert.equal(report.chat_id, 'chat-1')
  assert.equal(report.codx_path, '/p/.codx')
  assert.equal(report.screen.path, '/proj/files')
  assert.deepEqual(report.anchors.map((anchor) => anchor.name), ['project-folder-icon'])
  assert.equal(report.ts, 1700000000)
})

test('reportUiActionResult emits on the session socket', () => {
  const sent = []
  const storex = { session: { emit: ({ event, data }) => sent.push({ event, data }) } }
  reportUiActionResult(
    { action: 'click', target: 'Save', chat_id: 'chat-1' },
    { ok: true },
    { storex, doc: anchorDocument([]) }
  )
  assert.equal(sent.length, 1)
  assert.equal(sent[0].event, 'codx-junior-ui-action-result')
  assert.equal(sent[0].data.ok, true)
  assert.equal(sent[0].data.target, 'Save')
})

test('an applied action is reported, a skipped one is not', async () => {
  const sent = []
  const storex = {
    session: { emit: ({ event, data }) => sent.push({ event, data }) },
    $navigation: { getChatId: () => 'chat-1' }
  }
  const doc = fakeDocument({ anchors: { 'project-folder-icon': [fakeElement()] } })
  await handleUiActionEvent(
    { action: 'highlight', target: 'project-folder-icon', chat_id: 'chat-1' },
    { storex, doc }
  )
  assert.equal(sent.length, 1)
  assert.equal(sent[0].data.action, 'highlight')

  // Another chat: ignored, and the API is not told anything about this screen.
  await handleUiActionEvent(
    { action: 'click', target: 'Save', chat_id: 'other-chat' },
    { storex, doc }
  )
  assert.equal(sent.length, 1)
})
