/**
 * The channel section (`MessengerChannelResources.vue`) is the UI of the
 * channel summary + linked resources, and it is also where a meeting starts
 * from a channel.
 *
 * The ticket asked for: linked resources (files, URLs, codx-junior resources
 * like co-working links, calendar, meet, chat links) pinned to a channel, an
 * auto summary section rendering them together, and starting a meeting from a
 * channel. The component is checked at source level (the suite has no Vue
 * runtime): what matters is that the section asks the backend for the channel,
 * renders the summary and the resources in the SAME panel and wires the meet
 * action to the channel endpoint.
 */
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const read = path => readFileSync(resolve(here, '..', path), 'utf8')

const panel = read('src/components/messenger/MessengerChannelResources.vue')
const messenger = read('src/views/MessengerView.vue')
const module_ = read('src/api/modules/channels.js')

test('the channel section shows the summary and the linked resources together', () => {
  // One section, two blocks: the summary and the pinned resources.
  assert.match(panel, /data-ui="channel-resources"/)
  assert.match(panel, />Summary</)
  assert.match(panel, /v-for="resource in resources"/)
  // The provenance of the summary is visible (auto / assistant / edited).
  assert.match(panel, /summaryLabel\(\)/)
  assert.match(panel, /Generated automatically from the channel activity/)
  // A written summary that the channel moved past is flagged.
  assert.match(panel, /summary\.stale/)
})

test('the channel section pins every kind the API accepts', () => {
  assert.match(panel, /v-for="entry in kinds"/)
  // Files come from the project browser, URLs and the codx-junior resources
  // are typed with a kind-specific placeholder.
  assert.match(panel, /this\.api\.files\.list\(current\)/)
  assert.match(panel, /case 'meet': return 'Meet id'/)
  assert.match(panel, /this\.api\.channels\.link\(this\.chat\.id/)
  assert.match(panel, /this\.api\.channels\.unlink\(this\.chat\.id, resource\.id\)/)
})

test('a meeting starts from the channel and opens its Meet', () => {
  assert.match(panel, /this\.api\.channels\.startMeeting\(this\.chat\.id/)
  assert.match(panel, /this\.\$storex\?\.ui\?\.openMeet\?\.\(meetId\)/)
  assert.match(module_, /\/meet`, \{/)
})

test('the messenger renders the section above the conversation', () => {
  assert.match(messenger, /import MessengerChannelResources from '@\/components\/messenger\/MessengerChannelResources\.vue'/)
  assert.match(messenger, /<MessengerChannelResources :chat="activeChat" \/>/)
  // The section sits above ChatView, inside the active-chat branch.
  const section = messenger.indexOf('<MessengerChannelResources')
  const chatView = messenger.indexOf('<ChatView')
  assert.ok(section > 0 && section < chatView, 'the section must precede the conversation')
})

test('the channels API module covers the whole channel surface', () => {
  assert.match(module_, /export const channelsModule/)
  assert.match(module_, /API\.get\(`\/api\/channels\/\$\{encodeURIComponent\(chatId\)\}`\)/)
  assert.match(module_, /action: 'set'/)
  assert.match(module_, /action: 'refresh'/)
})
