/**
 * `components/layout/AssistantNavItem.vue` — the left-bar assistant launcher.
 *
 * It is the primary desktop entry point of the voice assistant, so the wiring
 * matters: it must go through the shared opener (dock + expand + resume) instead
 * of calling the voice store directly, which is what made it impossible to
 * change where the assistant opens without editing the button.
 */
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'

const here = dirname(fileURLToPath(import.meta.url))
const source = readFileSync(resolve(here, '../src/components/layout/AssistantNavItem.vue'), 'utf8')

test('the launcher uses the shared desktop opener', () => {
  assert.match(source, /import \{ openDesktopVoiceAssistant \} from '@\/utils\/voice\/openAssistant'/)
  assert.match(source, /function openAssistant\(\) \{\s*return openDesktopVoiceAssistant\(\$storex\)\s*\}/)
  assert.doesNotMatch(source, /\$storex\.voice\.openAssistant\(\)/)
})

test('the button keeps its accessible identity and live state', () => {
  assert.match(source, /data-ui="nav-assistant"/)
  assert.match(source, /:aria-label="label"/)
  assert.match(source, /const active = computed\(\(\) => \$storex\.voice\?\.session\?\.status === 'active'\)/)
})
