/**
 * THE PHONE: the messenger home (no channel selected) used to be an empty
 * invitation — the only way to reach a conversation was the channel drawer
 * (the left bar). It now lists EVERY channel of the project, the most recent
 * activity first, inside a scrollable list under a sticky header, so a
 * conversation is one tap away and the drawer is a shortcut, not a requirement.
 *
 * The pure rules live in `src/utils/channelPreview.js` (unit-tested in
 * `channelPreview.test.mjs`); here we pin the wiring of the view, which the
 * node suite cannot render.
 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

const messengerView = await read('../src/views/MessengerView.vue')

test('the messenger home lists every channel by recency on mobile', () => {
  assert.match(
    messengerView,
    /import \{[\s\S]{0,160}?channelsByRecency[\s\S]{0,80}?\} from '@\/utils\/channelPreview'/,
    'the home reuses the shared channel preview helpers'
  )
  assert.match(
    messengerView,
    /mobileHomeChannels\(\) \{[\s\S]{0,400}?channelsByRecency\(this\.channels\)/,
    'the list is the full channel list, ordered by recency'
  )
  assert.doesNotMatch(
    messengerView,
    /MOBILE_HOME_CHANNEL_LIMIT/,
    'no cap: the home shows every channel instead of a teaser'
  )
  assert.doesNotMatch(messengerView, /See all/, 'nothing to expand, the full list is already here')
  assert.match(messengerView, /snippet: channelSnippet\(chat/, 'every row carries its last message')
  assert.match(messengerView, /unread: counts\[chat\.id\] \|\| 0/, 'and its unread badge')
  // Rendered only on the phone: the desktop sidebar already shows the list.
  assert.match(
    messengerView,
    /v-if="isMobile && mobileHomeChannels\.length"[\s\S]{0,900}?v-for="item in mobileHomeChannels"/,
    'the home renders the list on mobile, and only when there is something to show'
  )
  assert.match(messengerView, /@click="openChat\(item\.chat\)"/, 'a tap opens the channel')
  assert.match(messengerView, /Channels/, 'the section names itself')
})

test('the full channel list scrolls under a sticky header', () => {
  assert.match(
    messengerView,
    /v-if="isMobile && mobileHomeChannels\.length"\s+class="[^"]*overflow-y-auto[^"]*"/,
    'the list container is the scroll box'
  )
  assert.match(messengerView, /overscroll-contain/, 'scrolling the list does not bounce the page')
  assert.match(
    messengerView,
    /class="sticky top-0[^"]*"/,
    'the header sticks to the top of the scroll box'
  )
  assert.match(
    messengerView,
    /\{\{ mobileHomeChannels\.length \}\} · recent first/,
    'the header states how many channels there are, and the order'
  )
})

test('the drawer stays one tap away and the empty state survives', () => {
  assert.match(
    messengerView,
    /aria-label="Channels" @click="showMobileChannels = true"/,
    'the header still opens the channel drawer'
  )
  assert.match(
    messengerView,
    /<div v-else class="relative z-10 flex-1 flex flex-col items-center justify-center gap-6">/,
    'without any channel the invitation is still the home'
  )
  assert.match(messengerView, /Select a channel to start chatting/)
})
