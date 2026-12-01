/**
 * Harness sidebar footer contract (no DOM).
 *
 * The harness view has its OWN sidebar (`HarnessModeSidebar.vue`), so cleaning
 * the shell's left bar was not enough: the footer kept offering "Settings" and
 * "Workspace mode". Only diagnostics belongs there — settings and the return to
 * the workspace are reachable from the apps menu and the app chrome.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')

test('the harness sidebar footer only offers diagnostics', () => {
  const sidebar = read('src/components/harness/mode/HarnessModeSidebar.vue')

  assert.match(sidebar, /emit\('diagnostics'\)/, 'diagnostics stays')
  assert.doesNotMatch(sidebar, />Settings</, 'no Settings entry in the harness sidebar')
  assert.doesNotMatch(
    sidebar,
    />Workspace mode</,
    'no Workspace mode entry in the harness sidebar'
  )
  assert.doesNotMatch(sidebar, /emit\('settings'\)/, 'the settings emit is gone')
  assert.doesNotMatch(sidebar, /exitHarness/, 'the exit handler went with its entry')
})

test('the harness view no longer wires the removed footer actions', () => {
  const view = read('src/views/HarnessModeView.vue')

  assert.doesNotMatch(view, /@settings="openSettings"/, 'no settings handler binding')
  assert.match(view, /@diagnostics="openDiagnostics"/, 'diagnostics stays wired')
})
