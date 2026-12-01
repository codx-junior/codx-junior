/**
 * AI provider form (no DOM).
 *
 * The provider API key is a SECRET: it must never be persisted in the settings
 * file. Three behaviours are easy to lose and all are user-visible:
 *
 * 1. Saving the form hands the raw key to `/api/secrets/provider-key` and keeps
 *    the handle `{{secret:<ProviderName>Key}}` in `provider.api_key`, so
 *    `ai_providers.json` only ever holds the handle.
 * 2. A value that already IS a handle is left alone, so re-saving a provider
 *    never rewrites the vault entry.
 * 3. The form names the secret it uses (`<ProviderName>Key`, the same rule as
 *    `codx.junior.provider_secrets.provider_secret_name`), so the operator can
 *    find and rotate it in Settings > Secrets.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')

const form = read('src/components/ai_settings/AIProviderSettings.vue')

test('the key is stored in the Secrets vault, not in the provider settings', () => {
  assert.match(
    form,
    /\$storex\.api\.put\('\/api\/secrets\/provider-key'/,
    'the form hands the key to the secrets endpoint'
  )
  assert.match(form, /provider: provider\.name/, 'the secret is keyed by the provider name')
  assert.match(form, /api_key: value/, 'the raw value goes to the vault only')
  // The handle returned by the endpoint is what the settings keep.
  assert.match(
    form,
    /api_key: saved\?\.handle \|\| `\{\{secret:\$\{saved\?\.name \|\| this\.secretName\}\}\}`/,
    'the provider keeps the handle returned by the endpoint'
  )
})

test('saving the form awaits the vault write before emitting the provider', () => {
  const onSave = form.match(/async onSave\(\) \{[\s\S]*?\n    \},/)
  assert.ok(onSave, 'onSave exists')
  assert.match(onSave[0], /await this\.storeApiKeyInSecrets\(/, 'the key is stored before the save')
  assert.match(onSave[0], /this\.\$emit\('save', toSave\)/, 'the emitted provider carries the handle')
})

test('a handle already in place is never re-stored nor overwritten', () => {
  const store = form.match(/async storeApiKeyInSecrets\(provider\) \{[\s\S]*?\n    \},/)
  assert.ok(store, 'storeApiKeyInSecrets exists')
  assert.match(store[0], /if \(!value \|\| this\.keyStoredInSecrets\) \{/, 'empty value and handle are no-ops')
  assert.match(store[0], /return provider\b/, 'the provider is returned untouched')
  // The stored value is matched against {{secret:...}} in the component source.
  assert.match(form, /secret\\s\*:\/\.test/, 'the handle format is detected')
})

test('the form names the secret so it can be rotated in Settings > Secrets', () => {
  assert.match(form, /secretName\(\) \{/, 'the secret name is computed')
  assert.match(form, /return `\$\{safe\}Key`/, 'the name is <ProviderName>Key')
  assert.match(form, /return `\{\{secret:\$\{this\.secretName\}\}\}`/, 'the handle matches the name')
  assert.match(form, /Secrets: \{\{ secretName \}\}/, 'the field shows which secret holds the key')
  assert.match(form, /kept in Settings > Secrets/, 'the operator knows where the key lives')
  assert.match(form, /keyError/, 'a failed vault write is reported, never silent')
})
