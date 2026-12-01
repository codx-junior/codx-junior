/**
 * `store/ui.js` — the FileViewer entry point must be a MUTATION, not an action.
 *
 * `openFileViewer` / `closeFileViewer` live inside `mutationTree(state, {…})`
 * (the block between `export const mutations` and `export const actions`), so
 * the first argument they receive is the state itself. Writing them with the
 * vuex *action* signature — `openFileViewer({ state }, filePath)` — destructured
 * `undefined` out of the state and crashed on the first assignment:
 *
 *   Uncaught TypeError: Cannot set properties of undefined (setting 'filePreview')
 *       at Store2.openFileViewer (src/store/ui.js:582:25)
 *
 * The tests below read the real source, rebuild the two mutations into callable
 * functions (same file, no copy of the logic) and RUN them against a fake state,
 * so the wrong signature fails here instead of in the browser.
 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import vm from 'node:vm'
import { fileURLToPath } from 'node:url'

const root = path.dirname(fileURLToPath(import.meta.url))
const source = fs.readFileSync(path.join(root, '..', 'src', 'store', 'ui.js'), 'utf8')

/** The `mutationTree(state, { … })` body (where the state is the 1st argument). */
function mutationsBlock() {
  const start = source.indexOf('export const mutations = mutationTree(state, {')
  assert.notEqual(start, -1, 'the mutations block must exist')
  const end = source.indexOf('export const actions', start)
  assert.notEqual(end, -1, 'the actions block must follow the mutations')
  return source.slice(start, end)
}

/** Extract `<name>(…) { … }` from the mutations block and compile it as a function. */
function mutation(name) {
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
  return (storex) => vm.runInNewContext(fnSource, { $storex: storex })
}

function fakeStorex({ desktop }) {
  const opened = []
  return {
    opened,
    ui: {
      isDesktopMode: desktop,
      openFileInViewer: (filePath) => opened.push(filePath)
    }
  }
}

test('no mutation is declared with the vuex action context', () => {
  assert.doesNotMatch(mutationsBlock(), /\{\s*state\s*\}/, 'a mutation cannot destructure the state')
})

test('openFileViewer/closeFileViewer take the state as first argument', () => {
  const block = mutationsBlock()
  assert.match(block, /\n {2}openFileViewer\(state, filePath\) \{/)
  assert.match(block, /\n {2}closeFileViewer\(state\) \{/)
})

test('desktop mode ports the reference to a dockview panel', () => {
  const storex = fakeStorex({ desktop: true })
  const state = { filePreview: { filePath: 'stale.js' } }
  mutation('openFileViewer')(storex)(state, 'src/app.py')
  // The dialog is cleared (the panel owns the file on desktop) and the panel opens.
  assert.equal(state.filePreview, null)
  assert.deepEqual([...storex.opened], ['src/app.py'])
})

test('single mode opens the global dialog instead of a panel', () => {
  const storex = fakeStorex({ desktop: false })
  const state = { filePreview: null }
  mutation('openFileViewer')(storex)(state, 'src/app.py')
  assert.equal(state.filePreview.filePath, 'src/app.py')
  assert.deepEqual([...storex.opened], [])
})

test('re-opening a file re-renders the dialog (a new object each time)', () => {
  const storex = fakeStorex({ desktop: false })
  const state = { filePreview: null }
  const open = mutation('openFileViewer')(storex)
  open(state, 'docs/install.md')
  const first = state.filePreview
  open(state, 'docs/install.md')
  assert.notEqual(state.filePreview, first)
})

test('an empty reference is ignored and never crashes', () => {
  const storex = fakeStorex({ desktop: true })
  const state = { filePreview: null }
  mutation('openFileViewer')(storex)(state, '   ')
  assert.equal(state.filePreview, null)
  assert.deepEqual([...storex.opened], [])
})

test('closeFileViewer clears the dialog', () => {
  const state = { filePreview: { filePath: 'src/app.py' } }
  mutation('closeFileViewer')(fakeStorex({ desktop: false }))(state)
  assert.equal(state.filePreview, null)
})
