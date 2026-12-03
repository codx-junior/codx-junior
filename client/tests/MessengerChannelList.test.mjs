/**
 * `components/messenger/MessengerChannelList.vue` — the channel drawer.
 *
 * The drawer and the mobile channel home of `MessengerView.vue` must describe a
 * channel the same way (same "last message", same truncation, same timestamp
 * scale). The rule lives in `src/utils/channelPreview.js` (unit-tested in
 * `channelPreview.test.mjs`) and this surface has to consume it instead of
 * keeping its own copy.
 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

const channelList = await readFile(
  new URL('../src/components/messenger/MessengerChannelList.vue', import.meta.url),
  'utf8'
)

test('the drawer describes a channel with the shared preview helpers', () => {
  assert.match(
    channelList,
    /import \{[\s\S]{0,200}?channelSnippet[\s\S]{0,200}?\} from '@\/utils\/channelPreview'/,
    'the drawer imports the shared rule'
  )
  assert.match(channelList, /formatChannelTime\(channelActivityTime\(chat\)\)/)
  assert.match(channelList, /channelSnippet\(chat\)/)
  assert.doesNotMatch(channelList, /'No messages'/, 'the snippet rule is not duplicated')
})
