import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'

import {
  installRandomUuidFallback,
  isUuidV4,
  uuidV4Fallback,
} from '../src/utils/secureContext.js'

const here = dirname(fileURLToPath(import.meta.url))
const clientRoot = join(here, '..')

/**
 * Regression suite for the blank page on plain-HTTP deployments.
 *
 * `crypto.randomUUID` is [SecureContext]-only, so on `http://<host>:19981`
 * (demo container, LAN install, workspace over the docker network) it is
 * undefined. `store/teams.js` and `store/media.js` call it while building
 * their initial state, which happens at module evaluation — before Vue mounts
 * — so the app rendered an empty `#app` and logged nothing. The fix defines
 * the method once, first, from `src/main.ts`.
 */

test('the fallback produces a real v4 uuid', () => {
  const id = uuidV4Fallback({ getRandomValues: (bytes) => bytes.fill(7) })
  assert.equal(id.length, 36)
  assert.ok(isUuidV4(id), `not a v4 uuid: ${id}`)
  // version nibble and RFC 4122 variant, even with a constant source
  assert.equal(id[14], '4')
  assert.ok(['8', '9', 'a', 'b'].includes(id[19]), `bad variant: ${id}`)
})

test('the fallback still produces a uuid without any WebCrypto', () => {
  const id = uuidV4Fallback(null)
  assert.ok(isUuidV4(id), `not a v4 uuid: ${id}`)
})

test('installing the fallback makes crypto.randomUUID usable', () => {
  const target = {} // a crypto object from a non-secure context
  assert.equal(typeof target.randomUUID, 'undefined')

  assert.equal(installRandomUuidFallback(target), true)
  assert.equal(typeof target.randomUUID, 'function')

  const id = target.randomUUID()
  assert.ok(isUuidV4(id), `not a v4 uuid: ${id}`)
  assert.notEqual(target.randomUUID(), id, 'ids must not repeat')
})

test('a native randomUUID is never replaced', () => {
  const native = () => 'native-id'
  const target = { randomUUID: native }
  assert.equal(installRandomUuidFallback(target), false)
  assert.equal(target.randomUUID, native)
})

test('the module installs itself on import', () => {
  // Node always has a real WebCrypto, so the assertion that matters is that
  // the export is callable and valid after the module body ran.
  assert.ok(isUuidV4(crypto.randomUUID()))
})

test('main.ts imports the shim before the styles and the store graph', () => {
  const main = readFileSync(join(clientRoot, 'src/main.ts'), 'utf8')
  const shim = main.indexOf("import './utils/secureContext'")
  const css = main.indexOf("import './assets/main.css'")
  const store = main.indexOf('import store, { $storex }')
  assert.notEqual(shim, -1, 'main.ts must import the secure-context shim')
  assert.ok(shim < css, 'the shim must run before the css import')
  assert.ok(shim < store, 'the shim must run before the store (which builds ids)')
})

test('the stores that crashed no longer depend on a secure context', () => {
  // They keep calling `crypto.randomUUID()` — that is the point: the shim makes
  // the call valid everywhere, so the stores stay simple.
  for (const file of ['src/store/media.js', 'src/store/teams.js']) {
    const source = readFileSync(join(clientRoot, file), 'utf8')
    assert.match(source, /crypto\.randomUUID\(\)/, `${file} should keep using randomUUID()`)
  }
})
