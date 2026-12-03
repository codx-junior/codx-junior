/**
 * Channel previews — the rule the channel drawer and the mobile channel home
 * share.
 *
 * The mobile home of the messenger lists the latest channels WITH messages, so
 * the phone user never has to open the channel drawer to find a conversation.
 * That list must agree with the drawer: same "last message" (hidden messages and
 * empty placeholders skipped), same truncation, same timestamp scale.
 *
 * These helpers are pure and unit-tested here; `messengerMobileHome.test.mjs`
 * pins the wiring of both surfaces.
 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  channelActivityTime,
  channelLastMessage,
  channelSnippet,
  channelsByRecency,
  formatChannelTime,
  isPreviewableMessage,
  messageTimestamp,
  sortChannelsByActivity
} from '../src/utils/channelPreview.js'

const at = value => new Date(value).toISOString()

test('the last message skips hidden and empty entries', () => {
  const chat = {
    messages: [
      { content: 'first', user: 'ana', created_at: at('2026-03-10T09:00:00Z') },
      { content: 'internal note', hide: true, created_at: at('2026-03-10T10:00:00Z') },
      { content: '', created_at: at('2026-03-10T11:00:00Z') },
      { content: 'last one', user: 'bea', created_at: at('2026-03-10T12:00:00Z') }
    ]
  }
  assert.equal(channelLastMessage(chat).content, 'last one')
})

test('a hidden message is never a preview', () => {
  assert.equal(isPreviewableMessage({ content: 'x', hide: true }), false)
  assert.equal(isPreviewableMessage({ content: '' }), false)
  assert.equal(isPreviewableMessage({ content: 'x' }), true)
  assert.equal(isPreviewableMessage(null), false)
})

test('the snippet names the author and truncates the body', () => {
  const chat = {
    messages: [{ content: 'hola equipo', user: 'ana', created_at: at('2026-03-10T09:00:00Z') }]
  }
  assert.equal(channelSnippet(chat), 'ana: hola equipo')

  const long = {
    messages: [{ content: 'x'.repeat(80), user: 'bea', timestamp: at('2026-03-10T09:00:00Z') }]
  }
  assert.equal(channelSnippet(long).length, 'bea: '.length + 51)
  assert.match(channelSnippet(long), /…$/, 'the cut is visible')
  assert.equal(channelSnippet(long, { maxLength: 5 }), 'bea: xxxxx…')
})

test('a channel without messages says so instead of showing nothing', () => {
  assert.equal(channelSnippet({ messages: [] }), 'No messages')
  assert.equal(channelSnippet({}), 'No messages')
})

test('the activity time comes from the last message, with a chat fallback', () => {
  const withMessages = {
    messages: [{ content: 'hi', created_at: at('2026-03-10T12:00:00Z') }],
    updated_at: at('2026-03-01T00:00:00Z')
  }
  assert.equal(channelActivityTime(withMessages), new Date('2026-03-10T12:00:00Z').getTime())

  // Messages not loaded: the chat bookkeeping decides, so the channel does not
  // jump to the top of the list.
  const withoutMessages = { updated_at: at('2026-03-02T00:00:00Z') }
  assert.equal(channelActivityTime(withoutMessages), new Date('2026-03-02T00:00:00Z').getTime())
  assert.equal(channelActivityTime({}), 0)
})

test('channels are sorted by their most recent message', () => {
  const old = { id: 'old', messages: [{ content: 'a', created_at: at('2026-03-01T00:00:00Z') }] }
  const fresh = { id: 'fresh', messages: [{ content: 'b', created_at: at('2026-03-10T00:00:00Z') }] }
  const middle = { id: 'middle', messages: [{ content: 'c', created_at: at('2026-03-05T00:00:00Z') }] }
  assert.deepEqual(
    sortChannelsByActivity([old, fresh, middle]).map(chat => chat.id),
    ['fresh', 'middle', 'old']
  )
})

test('the channel home lists EVERY channel, most recent activity first', () => {
  const channels = [
    { id: 'empty', messages: [] },
    { id: 'old', messages: [{ content: 'a', created_at: at('2026-03-01T00:00:00Z') }] },
    { id: 'fresh', messages: [{ content: 'b', created_at: at('2026-03-10T00:00:00Z') }] },
    { id: 'hidden-only', messages: [{ content: 'x', hide: true, created_at: at('2026-03-11T00:00:00Z') }] }
  ]
  // Nothing is hidden: the conversation of the day leads, the channels that
  // never moved keep the end of the list, and a channel whose only messages are
  // hidden counts as never moved.
  assert.deepEqual(
    channelsByRecency(channels).map(chat => chat.id),
    ['fresh', 'old', 'empty', 'hidden-only']
  )
  assert.equal(channelsByRecency(channels).length, channels.length, 'the full list, no cap')
  assert.deepEqual(channelsByRecency(channels, { limit: 2 }).map(chat => chat.id), ['fresh', 'old'])
  assert.deepEqual(channelsByRecency([]), [])
  assert.deepEqual(channelsByRecency(null), [])
})

test('the timestamp follows the drawer scale', () => {
  const now = new Date(2026, 2, 10, 18, 0, 0)
  assert.equal(formatChannelTime(new Date(2026, 2, 10, 14, 5, 0), now), '14:05')
  assert.equal(formatChannelTime(new Date(2026, 2, 9, 9, 30, 0), now), 'Yesterday')
  assert.equal(formatChannelTime(new Date(2026, 2, 7, 9, 0, 0), now), 'Sat')
  assert.equal(formatChannelTime(new Date(2025, 11, 24, 10, 0, 0), now), '24/12/25')
  assert.equal(formatChannelTime(null, now), '')
  assert.equal(formatChannelTime('not a date', now), '')
})

test('a message timestamp prefers `timestamp` and falls back to `created_at`', () => {
  assert.equal(messageTimestamp({ timestamp: 'ts', created_at: 'created' }), 'ts')
  assert.equal(messageTimestamp({ created_at: 'created' }), 'created')
  assert.equal(messageTimestamp({}), null)
})
