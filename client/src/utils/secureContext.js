/**
 * `crypto.randomUUID` exists only in a SECURE CONTEXT (https, or localhost).
 *
 * Plain-HTTP deployments are first class here and are not secure contexts:
 * the single-container demo publishes `:19981`, a LAN install is opened as
 * `http://host:19981` and the co-working spaces are reached over the docker
 * network. In those origins the API is missing, so every store that builds an
 * id when its module is evaluated (`store/teams.js`, `store/media.js`) threw
 * on import — before Vue mounted — and the SPA rendered an empty `#app` with
 * no visible error.
 *
 * The fix belongs in one place: define the missing method once, before any
 * store is imported (see the first import of `src/main.ts`). The value keeps
 * the RFC 4122 v4 layout, so ids stay interchangeable with the native ones.
 */

const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/

/** Build a v4 UUID from a CSPRNG when the platform exposes one. */
export function uuidV4Fallback(source = globalThis.crypto) {
  const bytes = new Uint8Array(16)
  if (source && typeof source.getRandomValues === 'function') {
    source.getRandomValues(bytes)
  } else {
    // Last resort: no WebCrypto at all (very old browser, odd embedder).
    for (let i = 0; i < bytes.length; i++) bytes[i] = Math.floor(Math.random() * 256)
  }
  // version 4 + RFC 4122 variant
  bytes[6] = (bytes[6] & 0x0f) | 0x40
  bytes[8] = (bytes[8] & 0x3f) | 0x80
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
}

/**
 * Define `randomUUID` on `target` when it is missing.
 * Returns true when the method was installed.
 */
export function installRandomUuidFallback(target = globalThis.crypto) {
  if (!target || typeof target.randomUUID === 'function') return false
  const randomUUID = () => uuidV4Fallback(target)
  try {
    Object.defineProperty(target, 'randomUUID', {
      value: randomUUID,
      configurable: true,
      writable: true,
    })
  } catch {
    try {
      target.randomUUID = randomUUID
    } catch {
      return false
    }
  }
  return true
}

// Self-install on import: this module is imported before the stores.
installRandomUuidFallback()

export const isUuidV4 = (value) => UUID_V4.test(String(value || '').toLowerCase())
