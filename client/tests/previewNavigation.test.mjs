/**
 * FileViewer HTML preview — static navigation helpers
 * (src/utils/previewNavigation.js).
 *
 *   node --test tests/previewNavigation.test.mjs
 *
 * Regression of the reported bug: the preview renders the file with
 * `<iframe srcdoc>`, so every relative reference resolved against the
 * application URL. A click inside the preview navigated the frame — or a
 * popup — to codx-junior itself, and relative images/stylesheets 404'd.
 * These assertions pin the two behaviours that fix it: a link is resolved to a
 * project file path (rendered again in the same frame) and the document's
 * resource references are rewritten to the files API.
 */
import assert from 'node:assert/strict'
import test from 'node:test'
import {
  isLocalReference,
  normalizePreviewPath,
  resolvePreviewPath,
  rewritePreviewReferences
} from '../src/utils/previewNavigation.js'

const toUrl = (path) =>
  `/api/files/download?path=${encodeURIComponent(path)}&inline=true`

test('a design index link resolves against the document folder', () => {
  assert.equal(
    resolvePreviewPath('/p/design/index.html', '10-alerts/01-mockup/index.html'),
    '/p/design/10-alerts/01-mockup/index.html'
  )
  assert.equal(
    resolvePreviewPath('/p/design/index.html', './README.md'),
    '/p/design/README.md'
  )
  assert.equal(
    resolvePreviewPath('/p/design/index.html', '../tokens/design-tokens.json'),
    '/p/tokens/design-tokens.json'
  )
})

test('root relative references resolve against the project root', () => {
  assert.equal(
    resolvePreviewPath('/p/design/index.html', '/assets/app.css', '/p'),
    '/p/assets/app.css'
  )
})

test('query strings, fragments and escapes are normalised', () => {
  assert.equal(
    resolvePreviewPath('/p/design/index.html', 'index.html?x=1#top'),
    '/p/design/index.html'
  )
  assert.equal(
    resolvePreviewPath('/p/design/index.html', 'play%20book/index.html'),
    '/p/design/play book/index.html'
  )
  // A document with no folder is resolved against the current root
  assert.equal(resolvePreviewPath('index.html', 'a/b.html'), 'a/b.html')
})

test('external, in-page and API references are never resolved', () => {
  for (const href of [
    '#compare',
    'mailto:team@codx-junior.ai',
    'https://example.dev/page.html',
    '//cdn.example.dev/lib.js',
    'data:text/html,<b>x</b>',
    '/api/files/download?path=design/index.html'
  ]) {
    assert.equal(isLocalReference(href), false, href)
    assert.equal(resolvePreviewPath('/p/design/index.html', href), null, href)
  }
})

test('normalizePreviewPath collapses dot segments and keeps the root', () => {
  assert.equal(normalizePreviewPath('/p/a/../q/./x'), '/p/q/x')
  assert.equal(normalizePreviewPath('../a/b'), '../a/b')
  assert.equal(normalizePreviewPath('/p//a///b'), '/p/a/b')
})

test('resource references are rewritten to the files API', () => {
  const html = [
    '<link rel="stylesheet" href="../resources/site.css">',
    '<img src="../resources/logo.png" alt="logo">',
    '<script src="app.js"></script>',
    `<div style="background: url('../resources/bg.png')"></div>`
  ].join('\n')
  const out = rewritePreviewReferences(html, '/p/design/index.html', toUrl, '/p')
  // `../` from /p/design/ is the project root
  assert.ok(out.includes(`href="${toUrl('/p/resources/site.css')}"`), out)
  assert.ok(out.includes(`src="${toUrl('/p/resources/logo.png')}"`), out)
  assert.ok(out.includes(`src="${toUrl('/p/design/app.js')}"`), out)
  // The CSS keeps the quoting used by the document: adding double quotes would
  // break the surrounding `style="..."` attribute.
  assert.ok(out.includes(`url('${toUrl('/p/resources/bg.png')}')`), out)
})

test('anchors and external resources are left untouched', () => {
  const html = [
    '<a href="10-alerts/01-mockup/index.html">mockup</a>',
    '<a href="https://example.dev">site</a>',
    '<img src="https://cdn.example.dev/a.png">',
    '<img src="/api/files/download?path=design%2Flogo.png&inline=true">',
    '<img src="data:image/png;base64,AAAA">'
  ].join('\n')
  assert.equal(
    rewritePreviewReferences(html, '/p/design/index.html', toUrl, '/p'),
    html
  )
})

test('a document with nothing to rewrite is returned unchanged', () => {
  assert.equal(rewritePreviewReferences('', '/p/a.html', toUrl), '')
  assert.equal(
    rewritePreviewReferences('<p>plain</p>', '/p/a.html', toUrl),
    '<p>plain</p>'
  )
})
