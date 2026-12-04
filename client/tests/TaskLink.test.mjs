/**
 * Task LINKS in the UI.
 *
 * The ticket asked for the tasks pinned to a channel to be real links: the user
 * opens the task by clicking it, and the link tells — live — how the task is
 * doing (status) and when it moved last ("last message 5m ago"). Three pieces
 * have to exist for that, and each one is checked here:
 *
 *   1. the pure rule that turns a resource payload into what the chip renders
 *      (`src/utils/taskLinkMeta.js`), including the "from now" label;
 *   2. the chip itself (`src/components/tasks/TaskLink.vue`): a button that
 *      emits `open` and re-computes the relative time on a clock;
 *   3. the channel section (`MessengerChannelResources.vue`) renders the chip
 *      for task resources and follows the task/board events so it never shows
 *      frozen state.
 */
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

import {
  TASK_LINK_KINDS,
  relativeFromNow,
  taskLinkMeta,
  taskStatusMeta
} from '../src/utils/taskLinkMeta.js'

const here = dirname(fileURLToPath(import.meta.url))
const read = path => readFileSync(resolve(here, '..', path), 'utf8')

const chip = read('src/components/tasks/TaskLink.vue')
const panel = read('src/components/messenger/MessengerChannelResources.vue')

// A fixed clock: every relative assertion is deterministic.
const NOW = new Date('2026-12-04T08:00:00Z').getTime()

function resource(overrides = {}) {
  return {
    id: 'res-1',
    kind: 'task',
    target: '6bde8a8c-b48e-4104-848a-1e3d55acc383',
    label: '6bde8a8c-b48e-4104-848a-1e3d55acc383',
    icon: 'fa-solid fa-list-check',
    task_name: 'Fix the login',
    task_status: 'doing',
    task_status_label: 'In progress',
    task_last_message_at: '2026-12-04T07:55:00',
    task_last_message_from: 'assistant',
    ...overrides
  }
}

test('a task link shows the task name, its status and the last message age', () => {
  const meta = taskLinkMeta(resource(), NOW)

  assert.equal(meta.isTask, true)
  assert.equal(meta.label, 'Fix the login')
  assert.equal(meta.status, 'doing')
  assert.equal(meta.statusLabel, 'In progress')
  assert.equal(meta.statusTone, 'badge-info')
  assert.equal(meta.lastMessageLabel, 'last message 5m ago')
  assert.equal(meta.missing, false)
})

test('the last-message label moves with the clock (from now)', () => {
  const item = resource({ task_last_message_at: '2026-12-04T07:30:00' })

  assert.equal(taskLinkMeta(item, NOW).lastMessageLabel, 'last message 30m ago')
  // Ten minutes later the same payload reads differently: nothing is frozen.
  assert.equal(taskLinkMeta(item, NOW + 10 * 60000).lastMessageLabel, 'last message 40m ago')
})

test('relative time covers the whole scale', () => {
  assert.equal(relativeFromNow('2026-12-04T07:59:40', NOW), 'just now')
  assert.equal(relativeFromNow('2026-12-04T07:59:00', NOW), '1m ago')
  assert.equal(relativeFromNow('2026-12-04T05:00:00', NOW), '3h ago')
  assert.equal(relativeFromNow('2026-12-01T08:00:00', NOW), '3d ago')
  // A missing/invalid stamp renders nothing instead of "NaN ago".
  assert.equal(relativeFromNow('', NOW), '')
  assert.equal(relativeFromNow('not a date', NOW), '')
})

test('a pin whose task disappeared says so instead of lying', () => {
  const meta = taskLinkMeta({ kind: 'task', target: 'gone', task_missing: true }, NOW)

  assert.equal(meta.missing, true)
  assert.equal(meta.lastMessageLabel, '')
  assert.equal(meta.label, 'gone')
})

test('only task and chat resources are task links', () => {
  assert.deepEqual(TASK_LINK_KINDS, ['task', 'chat'])
  assert.equal(taskLinkMeta({ kind: 'url', target: 'https://x.dev' }, NOW).isTask, false)
  assert.equal(taskLinkMeta({ kind: 'chat', target: 'c1', task_status: 'done' }, NOW).statusLabel, 'Done')
  // An unknown status still has a readable label.
  assert.equal(taskStatusMeta('weird').label, 'To do')
})

test('the chip is a button that opens the task and ticks its clock', () => {
  assert.match(chip, /data-ui="task-link"/)
  assert.match(chip, /defineEmits\(\['open'\]\)/)
  assert.match(chip, /@click="open"/)
  assert.match(chip, /:class="meta\.statusTone"/)
  assert.match(chip, /\{\{ meta\.lastMessageLabel \}\}/)
  // The relative label is recomputed on a clock, not computed once.
  assert.match(chip, /setInterval\(\(\) => \{ now\.value = Date\.now\(\) \}/)
  assert.match(chip, /taskLinkMeta\(props\.resource, now\.value\)/)
})

test('the channel section renders task resources as live links', () => {
  assert.match(panel, /import TaskLink from '@\/components\/tasks\/TaskLink\.vue'/)
  assert.match(panel, /components: \{ Document, TaskLink \}/)
  assert.match(panel, /<TaskLink[\s\S]{0,200}?@open="openResource\(resource\)"/)
  assert.match(panel, /isTaskResource\(resource\)/)
  // …and follows the task/board events instead of showing frozen state.
  assert.match(panel, /'codx-junior-task'/)
  assert.match(panel, /manager\.on\(event, this\.scheduleLiveReload\)/)
  assert.match(panel, /manager\.off\(event\)/)
  assert.match(panel, /async load\(\) \{[\s\S]*?this\.api\.channels\.get\(this\.chat\.id\)/)
})
