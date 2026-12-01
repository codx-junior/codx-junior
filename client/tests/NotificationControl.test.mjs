/**
 * `components/NotificationControl.vue`: a notification carrying a `chat_id` is a
 * deep link.
 *
 * The coworking gallery delegates an image build to a codx-junior task and
 * attaches the created task id to the notification, so the bell must open that
 * task when the entry is clicked instead of only dismissing it (the text alone
 * never tells the user where the build is happening).
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')

test('clicking a notification opens the chat it points at', () => {
  const control = read('src/components/NotificationControl.vue')

  assert.match(control, /@click="openNotification\(notification\)"/)
  assert.match(
    control,
    /openNotification\(notification\) \{[\s\S]{0,220}?notification\?\.chat_id/
  )
  assert.match(control, /this\.\$storex\.ui\.openChat\(\{ id: chatId/)
  assert.match(control, /this\.closePanel\(\)/)
})

test('a notification without a chat id is only dismissed', () => {
  const control = read('src/components/NotificationControl.vue')

  assert.match(
    control,
    /openNotification\(notification\) \{[\s\S]{0,400}?this\.removeNotification\(notification\)/
  )
  // The deep link is advertised on the entry itself, so the user knows it opens.
  assert.match(control, /v-if="notification\.chat_id"/)
})
