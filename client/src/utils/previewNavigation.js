/**
 * Navigation helpers for the HTML preview of `FileViewer`.
 *
 * The preview renders the file with `<iframe srcdoc>`, so the document has no
 * base URL of its own: a relative reference (`10-alerts/01-mockup/index.html`,
 * `../resources/logo.png`) resolves against the *application* URL. That made a
 * click inside the preview load the whole codx-junior SPA inside the frame and
 * left every relative image or stylesheet broken.
 *
 * These helpers keep the preview a self-contained static site:
 *
 *  - `resolvePreviewPath` maps a link of the document to a project file path
 *    (the caller then re-renders it in the same frame).
 *  - `rewritePreviewReferences` rewrites the document's *resource* references
 *    (img/script/link/source/poster and CSS `url()`) to the files API so they
 *    load from disk. `<a href>` is deliberately left untouched: links are
 *    handled by the click interception, never by the browser.
 *
 * Both are pure (the URL builder is injected) so they can be unit tested
 * without a DOM: see `client/tests/previewNavigation.test.mjs`.
 */

/** Reference starting with `scheme:` (http:, mailto:, data:, javascript:, ...) */
const SCHEME = /^[a-z][a-z0-9+.-]*:/i

/** Tags whose src/href point to another file of the document */
const RESOURCE_TAG = /<(img|script|link|source|video|audio|embed|object|track)\b[^>]*>/gi

/** URL-bearing attributes of a resource tag */
const URL_ATTRIBUTE = /\b(src|href|poster|data)\s*=\s*("([^"]*)"|'([^']*)'|([^\s>]+))/gi

/** `url(...)` inside inline styles and <style> blocks */
const CSS_URL = /url\(\s*(['"]?)([^'")]+)\1\s*\)/gi

/**
 * Normalise a slash separated path: collapses `.`, `..` and duplicated
 * separators without touching the filesystem (the browser has no `path`).
 *
 * @param {string} value - Path to normalise.
 * @returns {string} Normalised path, keeping its leading `/`.
 */
export function normalizePreviewPath(value) {
  const input = String(value || '')
  const absolute = input.startsWith('/')
  const parts = []
  for (const segment of input.split('/')) {
    if (!segment || segment === '.') continue
    if (segment === '..') {
      if (parts.length && parts[parts.length - 1] !== '..') parts.pop()
      else if (!absolute) parts.push('..')
      continue
    }
    parts.push(segment)
  }
  return `${absolute ? '/' : ''}${parts.join('/')}`
}

/**
 * True when a reference points to another project file instead of an external
 * site, a mail client or an in-page anchor.
 *
 * @param {string} href - Raw `href` of the anchor.
 * @returns {boolean}
 */
export function isLocalReference(href) {
  const value = String(href || '').trim()
  if (!value || value.startsWith('#')) return false
  if (value.startsWith('//')) return false
  if (SCHEME.test(value)) return false
  // Already rewritten to the files API: never resolve it twice.
  if (value.startsWith('/api/')) return false
  return true
}

/**
 * Resolve a reference of `docPath` into the project file path it points to.
 *
 * `#fragment` and `?query` are dropped (a static file is all this preview can
 * show), percent escapes are decoded and `..` is applied. A reference starting
 * with `/` is resolved against `root` (the project root), like the document
 * root of a static site.
 *
 * @param {string} docPath - Path of the document being previewed.
 * @param {string} href - Raw reference taken from the document.
 * @param {string} [root] - Project root used for root-relative references.
 * @returns {?string} Project file path, or `null` when it is not local.
 */
export function resolvePreviewPath(docPath, href, root = '') {
  if (!isLocalReference(href)) return null
  const clean = String(href).trim().split('#')[0].split('?')[0]
  if (!clean) return null
  let reference = clean
  try {
    reference = decodeURIComponent(clean)
  } catch (ex) {
    // Keep the raw value: a stray `%` must not break the navigation
    reference = clean
  }
  if (reference.startsWith('/')) {
    return normalizePreviewPath(`${root || ''}${reference}`)
  }
  const base = String(docPath || '').replace(/[^/]*$/, '')
  return normalizePreviewPath(`${base}${reference}`)
}

/**
 * Rewrite the resource references of an HTML document so they load from disk.
 *
 * @param {string} html - HTML source of the previewed file.
 * @param {string} docPath - Path of that file (the resolution base).
 * @param {function(string): string} toUrl - Builds the URL of a project file.
 * @param {string} [root] - Project root for root-relative references.
 * @returns {string} HTML with local resource references made absolute.
 */
export function rewritePreviewReferences(html, docPath, toUrl, root = '') {
  if (!html || typeof toUrl !== 'function') return html || ''
  const rewrite = (value) => {
    const target = resolvePreviewPath(docPath, value, root)
    if (!target) return null
    const url = toUrl(target)
    return url || null
  }
  const rewrittenTags = String(html).replace(RESOURCE_TAG, (tag) =>
    tag.replace(URL_ATTRIBUTE, (match, attribute, quoted, doubleQuoted, singleQuoted, bare) => {
      const value = doubleQuoted ?? singleQuoted ?? bare ?? ''
      if (!value) return match
      const url = rewrite(value)
      return url ? `${attribute}="${url}"` : match
    })
  )
  return rewrittenTags.replace(CSS_URL, (match, quote, value) => {
    const url = rewrite(value)
    // Keep the document's own quoting: adding double quotes here would break a
    // `style="... url(...)"` attribute written with double quotes.
    return url ? `url(${quote || ''}${url}${quote || ''})` : match
  })
}
