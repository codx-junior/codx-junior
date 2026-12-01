/**
 * openAssistant.js → the one shared "open the voice assistant" behaviour.
 *
 * Both mobile entry points (the footer Assistant tab and the Assistant card in
 * the "Everything" sheet) call it, so they can never drift: a live call is
 * RESUMED (a second startCall would tear the running session down) and a fresh
 * open starts the conversation in the "codx-junior assistant" chat.
 */
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'

import { openVoiceAssistant } from '../src/utils/voice/openAssistant.js'

const here = dirname(fileURLToPath(import.meta.url))
const read = path => readFileSync(resolve(here, path), 'utf8')

const menu = read('../src/components/mobile/MobileMenu.vue')

test('it opens the assistant conversation when no call is running', async () => {
  const calls = []
  const storex = {
    voice: {
      session: null,
      openAssistant: async () => { calls.push('openAssistant') },
      restore: async () => { calls.push('restore') }
    }
  }
  assert.equal(await openVoiceAssistant(storex), 'opened')
  assert.deepEqual(calls, ['openAssistant'], 'no restore on a fresh open')
})

test('it resumes a live call instead of starting a second one', async () => {
  const calls = []
  const storex = {
    voice: {
      session: { status: 'active' },
      openAssistant: async () => { calls.push('openAssistant') },
      restore: async () => { calls.push('restore') }
    }
  }
  assert.equal(await openVoiceAssistant(storex), 'restored')
  assert.deepEqual(calls, ['restore'], 'a second call would kill the running session')
})

test('an ended call opens a fresh assistant conversation', async () => {
  const calls = []
  const storex = {
    voice: {
      session: { status: 'ended' },
      openAssistant: async () => { calls.push('openAssistant') },
      restore: async () => { calls.push('restore') }
    }
  }
  assert.equal(await openVoiceAssistant(storex), 'opened')
  assert.deepEqual(calls, ['openAssistant'])
})

test('without a voice store the entry degrades quietly', async () => {
  assert.equal(await openVoiceAssistant({}), 'unavailable')
  assert.equal(await openVoiceAssistant(null), 'unavailable')
})

test('the More sheet uses the same opener, so the two entries cannot drift', () => {
  assert.match(
    menu,
    /import \{ openVoiceAssistant as openVoiceAssistantEntry \} from '@\/utils\/voice\/openAssistant'/
  )
  assert.match(menu, /void openVoiceAssistantEntry\(\$storex\)/)
})
