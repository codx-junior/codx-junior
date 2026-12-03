/**
 * Channels API module
 *
 * A channel is a Messenger conversation (a chat with `mode='channel'`). Next
 * to its messages it shows ONE section with what the channel is about (the
 * summary) and the resources pinned to it (files, URLs, co-working sessions,
 * calendar events, meetings, other chats). The section can also start a
 * meeting from the channel.
 *
 * Backend: `codx/junior/api/channels.py` → `codx/junior/channels`.
 */

export const channelsModule = (API) => ({
  /** Summary + pinned resources of a channel. */
  get(chatId) {
    return API.get(`/api/channels/${encodeURIComponent(chatId)}`)
  },

  /**
   * Pin a resource to the channel.
   * @param {string} chatId Channel (chat) id.
   * @param {{kind: string, target: string, title?: string, description?: string}} resource
   */
  link(chatId, resource = {}) {
    return API.post(`/api/channels/${encodeURIComponent(chatId)}/resources`, {
      kind: resource.kind,
      target: resource.target,
      title: resource.title || '',
      description: resource.description || ''
    })
  },

  /** Unlink a resource (its id or its target). */
  unlink(chatId, resourceId) {
    return API.delete(
      `/api/channels/${encodeURIComponent(chatId)}/resources/${encodeURIComponent(resourceId)}`
    )
  },

  /** Write the summary of the channel (a person wrote it). */
  setSummary(chatId, text) {
    return API.post(`/api/channels/${encodeURIComponent(chatId)}/summary`, {
      action: 'set',
      text
    })
  },

  /**
   * Regenerate the automatic summary.
   * @param {boolean} force Replace a summary written by the assistant/user too.
   */
  refreshSummary(chatId, force = false) {
    return API.post(`/api/channels/${encodeURIComponent(chatId)}/summary`, {
      action: 'refresh',
      force: !!force
    })
  },

  /**
   * Start a meeting from the channel: it inherits the channel and invites its
   * members (humans + AI profiles).
   */
  startMeeting(chatId, payload = {}) {
    return API.post(`/api/channels/${encodeURIComponent(chatId)}/meet`, {
      name: payload.name || '',
      agenda: payload.agenda || '',
      profiles: payload.profiles,
      users: payload.users,
      create_chat: payload.createChat !== false
    })
  }
})
