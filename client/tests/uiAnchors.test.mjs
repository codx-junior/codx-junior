/**
 * UI anchors — the screens that frontend automation must reach declare a
 * `data-ui` name, so `ui_action` targets an anchor instead of a guess.
 *
 *   node --test tests/uiAnchors.test.mjs
 *
 * The backend renders nothing: `selectTarget` (utils/uiAutomation.js) resolves a
 * target through `[data-ui="<name>"]` FIRST and only falls back to a CSS
 * selector or to the visible text. Without anchors a `highlight` depends on the
 * label wording, and `ui_state` — which reports the anchors a screen declares
 * back to the model — has nothing to report.
 *
 * These assertions read the single file components themselves: a rename or a
 * refactor that drops an anchor breaks the offer silently at runtime, so it has
 * to break here first.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')

const anchorsOf = (source) =>
  Array.from(source.matchAll(/data-ui="([^"]+)"/g)).map((match) => match[1])

/** Every screen the assistant is expected to be able to point at. */
const SCREENS = {
  'src/components/filebrowser/FileExplorer.vue': [
    'file-explorer',
    'file-entry',
    'project-folder-icon'
  ],
  'src/components/chat/ChatInputBox.vue': ['chat-input'],
  'src/components/chat/ChatInputToolbar.vue': ['chat-send'],
  'src/components/kanban/KanbanContainer.vue': ['kanban-board'],
  'src/components/kanban/KanbanColumnView.vue': ['board-column'],
  'src/components/kanban/TaskCard.vue': ['task-card'],
  'src/components/repo/GitView.vue': ['git-view'],
  // Tasks has no menu entry any more: Planning is the single planning
  // surface, so the anchor moved from `menu-tasks` to `menu-work-overview`.
  'src/components/main-menu/MainMenuItems.vue': [
    'menu-home',
    'menu-new-chat',
    'menu-desktop',
    'menu-projects',
    'menu-work-overview'
  ],
  // "open global settings" is the most used automation of all: the screen
  // mounts a sidebar whose tabs are the only way to reach a section, so both
  // the container and each tab are addressable.
  'src/views/GlobalSettings.vue': [
    'global-settings',
    'global-settings-sidebar',
    'settings-title',
    'settings-content'
  ]
}

for (const [path, expected] of Object.entries(SCREENS)) {
  test(`${path} declares its automation anchors`, () => {
    const found = new Set(anchorsOf(read(path)))
    for (const name of expected) {
      assert.ok(
        found.has(name),
        `${path} must declare data-ui="${name}" (found: ${[...found].join(', ') || 'none'})`
      )
    }
  })
}

test('anchor names are unique per meaning and safe to query', () => {
  const all = Object.values(SCREENS).flat()
  assert.equal(new Set(all).size, all.length, 'no anchor name is reused across screens')
  for (const name of all) {
    // The name is interpolated in a CSS attribute selector (uiAutomation).
    assert.match(name, /^[a-z0-9-]+$/, `${name} must be a plain lower-case attribute name`)
  }
})

test('the file explorer anchors every rendering of an entry', () => {
  const explorer = read('src/components/filebrowser/FileExplorer.vue')
  // List, grid and thumbnail views each render their own entry element.
  const entryRows = explorer.match(/data-ui="file-entry"/g) || []
  assert.equal(entryRows.length, 3, 'list, grid and thumbnail entries are all targetable')
  // One cubes icon per rendering marks a folder that already is a project.
  const cubes = explorer.match(/data-ui="project-folder-icon"/g) || []
  assert.equal(cubes.length, 2, 'the cubes icon is anchored in list and grid views')
})

test('every global-settings tab is targetable by its id', () => {
  // The tab anchors are dynamic (`settings-tab-<id>`), so the static inventory
  // above cannot see them: `ui_action highlight settings-tab-ai` must resolve
  // for every section the sidebar lists, not only for the ones spelled here.
  const source = read('src/views/GlobalSettings.vue')
  assert.match(
    source,
    /:data-ui="`settings-tab-\$\{item\.id\}`"/,
    'nav buttons carry a settings-tab-<id> anchor'
  )
  const ids = Array.from(source.matchAll(/\{ id: '([a-z0-9-]+)', label:/g)).map((m) => m[1])
  assert.ok(ids.length >= 8, `the sidebar lists its sections (found: ${ids.join(', ')})`)
  for (const id of ids) {
    assert.match(`settings-tab-${id}`, /^[a-z0-9-]+$/, `${id} produces a queryable anchor`)
  }
})

test('selectTarget prefers the anchor over the visible text', () => {
  // The contract the anchors rely on: uiAutomation must query data-ui first.
  const automation = read('src/utils/uiAutomation.js')
  const selectorIndex = automation.indexOf('[data-ui="${escaped}"]')
  assert.ok(selectorIndex > 0, 'selectTarget queries the anchor attribute first')
  assert.ok(
    selectorIndex < automation.indexOf('textOf(', selectorIndex),
    'the anchor lookup happens before the visible-text fallback'
  )
})
