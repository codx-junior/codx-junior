/**
 * The computers API module exposes the folder → image pipeline.
 *
 * Both routes back the gallery's "From folder" form: the build+run one-shot
 * (`custom/from-folder`) and the rebuild of an existing definition
 * (`custom/{id}/build`).
 */
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const source = readFileSync(resolve(here, '..', 'src/api/modules/computers.js'), 'utf8')

test('createCoworkingImageFromFolder posts the folder payload', () => {
  assert.match(
    source,
    /async createCoworkingImageFromFolder\(payload\) \{\s*return API\.post\('\/api\/computers\/library\/custom\/from-folder', payload\)/
  )
})

test('buildCoworkingImage rebuilds one definition by id', () => {
  assert.match(
    source,
    /async buildCoworkingImage\(imageId, options = \{\}\) \{[\s\S]{0,160}?return API\.post\(`\/api\/computers\/library\/custom\/\$\{imageId\}\/build\$\{query\}`/,
    'the rebuild posts to the {image_id}/build route'
  )
  assert.match(
    source,
    /const query = options\.as_task \? '\?as_task=true' : ''/,
    'as_task delegates the rebuild instead of blocking the card'
  )
})

test('the image library routes stay untouched next to them', () => {
  assert.match(source, /API\.post\('\/api\/computers\/library\/custom', payload\)/)
  assert.match(source, /API\.post\('\/api\/computers\/library\/custom\/import', payload\)/)
})
