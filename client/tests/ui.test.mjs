/**
 * `store/ui.js` — module-named contract test for the FileViewer entry points.
 *
 * `openFileViewer` / `closeFileViewer` are MUTATIONS (`mutationTree(state, {…})`),
 * so their first argument is the state itself. Writing them with the vuex
 * *action* signature crashed the app:
 *
 *   Uncaught TypeError: Cannot set properties of undefined (setting 'filePreview')
 *
 * The tests extract the two mutations from the mutations block and RUN them
 * against a fake state, so a wrong signature fails here and not in the browser.
 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import vm from 'node:vm'
import { fileURLToPath } from 'node:url'

const root = path.dirname(fileURLToPath(import.meta.url))
const source = fs.readFileSync(path.join(root, '..', 'src', 'store', 'ui.js'), 'utf8')

function mutationsBlock() {
  const start = source.indexOf('export const mutations = mutationTree(state, {')
  assert.notEqual(start, -1, 'the mutations block must exist')
  const end = source.indexOf('export const actions', start)
  assert.notEqual(end, -1, 'the actions block must follow the mutations')
  return source.slice(start, end)
}

function mutation(name, storex) {
  const block = mutationsBlock()
  const head = new RegExp(`\\n {2}${name}\\(([^)]*)\\) \\{`)
  const match = head.exec(block)
  assert.ok(match, `mutation ${name} not found in the mutations block`)
  const open = block.indexOf('{', match.index + match[0].length - 1)
  let depth = 0
  let close = open
  for (let i = open; i < block.length; i += 1) {
    if (block[i] === '{') depth += 1
    else if (block[i] === '}') {
      depth -= 1
      if (depth === 0) {
        close = i
        break
      }
    }
  }
  const fnSource = `(function ${name}(${match[1]}) ${block.slice(open, close + 1)})`
  return vm.runInNewContext(fnSource, { $storex: storex })
}

function storex({ desktop }) {
  const opened = []
  return {
    opened,
    ui: {
      isDesktopMode: desktop,
      openFileInViewer: (filePath) => opened.push(filePath)
    }
  }
}

test('the FileViewer entry points are mutations taking the state first', () => {
  const block = mutationsBlock()
  assert.match(block, /\n {2}openFileViewer\(state, filePath\) \{/)
  assert.match(block, /\n {2}closeFileViewer\(state\) \{/)
  assert.doesNotMatch(block, /\{\s*state\s*\}/)
})

test('desktop mode clears the dialog and opens a dockview panel', () => {
  const s = storex({ desktop: true })
  const state = { filePreview: { filePath: 'stale.js' } }
  mutation('openFileViewer', s)(state, 'src/app.py')
  assert.equal(state.filePreview, null)
  assert.deepEqual([...s.opened], ['src/app.py'])
})

test('single mode opens the global dialog', () => {
  const s = storex({ desktop: false })
  const state = { filePreview: null }
  mutation('openFileViewer', s)(state, 'src/app.py')
  assert.equal(state.filePreview.filePath, 'src/app.py')
  assert.deepEqual([...s.opened], [])
})

test('closeFileViewer clears the dialog', () => {
  const state = { filePreview: { filePath: 'src/app.py' } }
  mutation('closeFileViewer', storex({ desktop: false }))(state)
  assert.equal(state.filePreview, null)
})

test('openWorkOverview is the entry point of the work area', () => {
  // The work area opens on the recap of the last X days (Work overview) and
  // Planning is opened FROM it, never instead of it. Both actions pass ONE
  // payload — a bare app key — to the unified opener.
  assert.match(
    source,
    /openWorkOverview\(\) \{\n      \$storex\.ui\.openApp\('work-overview'\)\n    \}/
  )
  assert.match(
    source,
    /openPlanning\(\) \{\n      \$storex\.ui\.openApp\('planning'\)\n    \}/
  )
})
