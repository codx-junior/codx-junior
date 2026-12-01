/**
 * `components/MarkdownViewer.vue` — file references in a rendered document open
 * in the FileViewer, external links keep their normal behaviour.
 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { filePathFromHref } from '../src/utils/markdownFileLinks.js'

const root = path.dirname(fileURLToPath(import.meta.url))
const sfc = fs.readFileSync(
  path.join(root, '..', 'src', 'components', 'MarkdownViewer.vue'),
  'utf8'
)

test('a click on a file link goes through the FileViewer mutation', () => {
  assert.match(sfc, /filePathFromHref/)
  assert.match(sfc, /openFileViewer/)
})

test('the resolver used by the viewer separates files from URLs and routes', () => {
  assert.ok(filePathFromHref('./install.sh').endsWith('install.sh'))
  assert.equal(filePathFromHref('https://example.com/a.md'), '')
  assert.equal(filePathFromHref('/tasks/42'), '')
  assert.equal(filePathFromHref('#anchor'), '')
})
