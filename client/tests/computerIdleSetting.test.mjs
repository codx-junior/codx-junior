/**
 * The coworking inactivity timeout is an installation setting with two sides
 * that must not drift apart: the Global Settings → Computers field and the
 * background sweeper that reads it. The third test is the VSCodium fix: a web
 * IDE must be promoted on the paths the computer screen actually polls.
 */

import assert from 'node:assert/strict'
import test from 'node:test'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const root = path.resolve(here, '..', '..')
const read = relative => fs.readFileSync(path.join(root, relative), 'utf8')

test('the settings screen exposes the coworking inactivity timeout', () => {
  const view = read('client/src/views/GlobalSettings.vue')

  assert.match(view, /id: 'computers'/, 'there is a Computers tab')
  assert.match(
    view,
    /v-model\.number="settings\.computer\.idle_timeout_minutes"/,
    'the timeout is bound to the computer settings section'
  )
  assert.match(view, /0 disables the timeout/i, 'the meaning of 0 is explained')
  assert.match(
    view,
    /data\.computer = \{ idle_timeout_minutes: 0 \}/,
    'a settings file written before the section existed still binds'
  )
})

test('the backend owns both the setting and the sweeper that enforces it', () => {
  const model = read('api/codx/junior/model/model.py')
  assert.match(model, /class ComputerSettings/, 'the section is a settings model')
  assert.match(model, /idle_timeout_minutes: int = Field/)
  assert.match(
    model,
    /computer: ComputerSettings = Field\(default_factory=ComputerSettings\)/,
    'GlobalSettings carries the section'
  )

  const sweeper = read('api/codx/junior/computer/idle.py')
  assert.match(sweeper, /def should_sleep\(/)
  assert.match(sweeper, /def sleep_idle_sessions\(/)
  assert.match(sweeper, /def run_cycle\(/)
  assert.match(
    sweeper,
    /Start it again to continue where you left it/,
    'a slept space explains itself on the card'
  )

  const background = read('api/codx/junior/background.py')
  assert.match(background, /start_computer_idle_worker/, 'the worker is wired')
  assert.match(background, /stop_computer_idle_worker/, 'and stopped with the rest')
})

test('a web IDE is promoted on the paths the computer screen polls', () => {
  const manager = read('api/codx/junior/browser/browser_manager.py')
  assert.match(manager, /def refresh_web_app_sessions\(/)

  const browser = read('api/codx/junior/api/browser.py')
  assert.match(
    browser,
    /to_thread\(browser_manager\.refresh_web_app_sessions\)/,
    'the session list promotes web IDEs'
  )

  const computer = read('api/codx/junior/api/computer.py')
  assert.match(
    computer,
    /refresh_web_app_sessions, \[browser_session\]/,
    'the presence heartbeat promotes web IDEs'
  )
})
