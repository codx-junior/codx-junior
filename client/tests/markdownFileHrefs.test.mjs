/**
 * Markdown LINKS that point at a file of the project.
 *
 * A model writes the same file reference both ways: bare (`src/App.vue`, turned
 * into a `.file-link` by utils/markdownFileLinks.js) and as a markdown link
 * (`[App](src/App.vue)`). The second one used to reach the browser as a relative
 * URL — resolved against the current app route, so it always ended in a 404
 * instead of opening the FileViewer.
 *
 *   node --test tests/markdownFileHrefs.test.mjs
 */
import test from 'node:test'
import assert from 'node:assert/strict'

import {
  filePathFromHref,
  looksLikeFileReference
} from '../src/utils/markdownFileLinks.js'

test('a relative link to a file is a file reference', () => {
  assert.equal(filePathFromHref('./install.sh'), 'install.sh')
  assert.equal(filePathFromHref('src/App.vue'), 'src/App.vue')
  assert.equal(filePathFromHref('../lib/x.py'), '../lib/x.py')
})

test('the line/column suffix is dropped, like the bare references', () => {
  assert.equal(filePathFromHref('src/app.py:12'), 'src/app.py')
  assert.equal(filePathFromHref('src/app.py:12:4'), 'src/app.py')
})

test('a bare file name with a known extension is a file reference', () => {
  assert.equal(filePathFromHref('README.md'), 'README.md')
  assert.equal(looksLikeFileReference('install.sh'), true)
})

test('external URLs, anchors and app routes are not files', () => {
  assert.equal(filePathFromHref('https://example.com/a.md'), '')
  assert.equal(filePathFromHref('mailto:me@example.com'), '')
  assert.equal(filePathFromHref('#section'), '')
  assert.equal(filePathFromHref('//cdn.example.com/x.js'), '')
  assert.equal(filePathFromHref('/tasks/42'), '')
  assert.equal(filePathFromHref('/harness-mode?session=abc'), '')
  assert.equal(filePathFromHref(''), '')
  assert.equal(filePathFromHref(null), '')
})

test('a rooted file path is still a file (the FileViewer takes it as is)', () => {
  assert.match(filePathFromHref('/home/user/project/src/App.vue'), /project\/src\/App\.vue$/)
  assert.match(filePathFromHref('file:///home/user/project/src/App.vue'), /project\/src\/App\.vue$/)
})
