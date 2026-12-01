/**
 * The "preparing" card of a web IDE (no DOM).
 *
 * A web IDE (code-server, VSCodium Web) needs minutes on its first start, so the
 * card renders a spinner plus a status line while `live_ready` is false.  That
 * wait used to be explained TWICE: the backend `status_message` and a hardcoded
 * hint right below it ("the web IDE unpacks its own files on the first start; the
 * window opens as soon as it answers, no reload needed").  The two drifted — the
 * backend still asked for a retry while the hint promised the window opens by
 * itself — so the card told two stories at once.
 *
 * The backend is now the single source of truth
 * (`docker_browser_manager.WEB_IDE_PREPARING_MESSAGE`): it carries both the
 * reason (the image unpacks its own files) and the promise (it opens by itself,
 * no retry).  These tests keep the component from re-introducing its own copy.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')

const viewer = read('src/components/browsers/DesktopViewer.vue')
const backend = read('../api/codx/junior/browser/docker_browser_manager.py')

test('the card explains the wait only with the backend status message', () => {
  assert.doesNotMatch(
    viewer,
    /unpacks its own files/,
    'the client must not hardcode the "unpacks its own files" hint: the backend owns it'
  )
  assert.doesNotMatch(
    viewer,
    /no reload needed/,
    'the client must not hardcode the reload promise either'
  )
})

test('the backend message carries both the reason and the promise', () => {
  const block = backend.slice(
    backend.indexOf('WEB_IDE_PREPARING_MESSAGE = ('),
    backend.indexOf('MACHINE_PREPARING_MESSAGE = (')
  )
  assert.match(block, /unpacks its own files/, 'the message says WHY the IDE is slow')
  assert.match(block, /by itself/, 'the message says the window opens on its own')
  assert.doesNotMatch(block, /retry the start/, 'a web IDE is promoted, it is never retried')
})

test('the spinner renders the session status message, with a plain fallback', () => {
  // `preparingText` prefers what the backend reported ...
  const preparing =
    viewer.match(/preparingText\(\) \{[\s\S]*?\n    \},/)?.[0] || ''
  assert.match(
    preparing,
    /this\.activeSession\?\.status_message/,
    'the status line comes from the session'
  )
  // ... and still says something sensible when the backend reported nothing yet.
  assert.match(preparing, /\|\|[\s\S]*preparing its files/, 'there is a fallback string')

  // The spinner block must render that one text, not a second hardcoded span.
  const block =
    viewer.match(/v-else-if="isWebApp && !isWebAppReady"[\s\S]*?<\/div>/)?.[0] || ''
  assert.match(block, /\{\{ preparingText \}\}/, 'the spinner prints preparingText')
  const spans = block.match(/<span[^>]*>/g) || []
  assert.equal(spans.length, 2, 'spinner + one status line, nothing else')
})
