/**
 * Voice conversation API.
 *
 * The conversation itself uses the normal chat endpoints. This module only
 * covers call lifecycle, chat switching and the optional server speech
 * backends (`/api/voice/*`, see `codx/junior/api/voice.py`).
 */

export const voiceModule = (API) => ({
  /** Server speech capabilities (transcription / synthesis). */
  capabilities() {
    return API.get('/api/voice/capabilities')
  },

  /**
   * Measured turn latency of the last voice turns (p50/p95 per stage).
   *
   * Aggregates the server records and the ones the browser reports with
   * `reportLatency`, so one call answers "how fast is the voice turn".
   * @param {number} [limit] How many turns to look at (default 200).
   */
  metrics(limit = 200) {
    return API.get(`/api/voice/metrics?limit=${Number(limit) || 200}`)
  },

  /**
   * Report what only the browser can measure: the instant the first audio frame
   * was heard (see `utils/voice/turnTiming.js`).
   * @param {string} sessionId
   * @param {{message_id?: string, e2e_ms?: number, tts_ttfa_ms?: number,
   *          playback_ms?: number, interrupted?: boolean}} payload
   */
  reportLatency(sessionId, payload) {
    return API.post(
      `/api/voice/sessions/${encodeURIComponent(sessionId)}/latency`,
      payload
    )
  },

  /** Recent calls, newest first. */
  listSessions({ status, chatId, limit = 20 } = {}) {
    const params = new URLSearchParams()
    if (status) params.append('status', status)
    if (chatId) params.append('chat_id', chatId)
    if (limit) params.append('limit', limit)
    const qs = params.toString()
    return API.get(`/api/voice/sessions${qs ? `?${qs}` : ''}`)
  },

  /** Start, continue or resume a call on `chat_id`. */
  createSession(payload) {
    return API.post('/api/voice/sessions', payload)
  },

  getSession(sessionId) {
    return API.get(`/api/voice/sessions/${encodeURIComponent(sessionId)}`)
  },

  /** Move an active call to another chat (backend adds the notices). */
  switchSession(sessionId, payload) {
    return API.post(
      `/api/voice/sessions/${encodeURIComponent(sessionId)}/switch`,
      payload
    )
  },

  /** Change the speech language of a running call. */
  setLanguage(sessionId, language) {
    return API.post(
      `/api/voice/sessions/${encodeURIComponent(sessionId)}/language`,
      { language }
    )
  },

  endSession(sessionId, payload = {}) {
    return API.post(
      `/api/voice/sessions/${encodeURIComponent(sessionId)}/end`,
      payload
    )
  },

  /** Record which chat messages belong to a completed speech turn. */
  recordTurn(sessionId, payload) {
    return API.post(
      `/api/voice/sessions/${encodeURIComponent(sessionId)}/turns`,
      payload
    )
  },

  /**
   * Generate one fluent, spoken turn.
   *
   * The answer is streamed through the normal `message-event` socket event and
   * persisted as a chat message; this request only resolves with the final
   * message. Call it without awaiting it before the answer starts playing.
   */
  reply(sessionId, payload) {
    return API.post(
      `/api/voice/sessions/${encodeURIComponent(sessionId)}/reply`,
      payload
    )
  },

  /**
   * Stop the answer and mark it as interrupted (barge-in).
   * @param {string} sessionId
   * @param {{message_id?: string, spoken_chars?: number, spoken_text?: string, reason?: string}} payload
   */
  interrupt(sessionId, payload = {}) {
    return API.post(
      `/api/voice/sessions/${encodeURIComponent(sessionId)}/interrupt`,
      payload
    )
  },

  /**
   * Upload one recorded utterance to the optional local transcription backend.
   * @param {Blob} blob
   * @param {string} language
   * @returns {Promise<{text: string}>}
   */
  transcribe(blob, language = 'en-US') {
    const form = new FormData()
    const type = String(blob.type || 'audio/webm').split(';')[0]
    const extension = type.includes('ogg')
      ? 'ogg'
      : type.includes('mp4')
        ? 'm4a'
        : type.includes('wav')
          ? 'wav'
          : 'webm'
    form.append('file', blob, `utterance.${extension}`)
    form.append('language', language)
    return API.post('/api/voice/transcribe', form)
  },

  /**
   * Synthesize text with the configured server TTS provider.
   * @returns {Promise<Blob>}
   */
  speech({ text, provider = '', voiceId = '', language = null, speed = 1 }) {
    return API.connection.postBlob('/api/voice/speech', {
      text,
      provider,
      voice_id: voiceId,
      language,
      speed
    })
  },

  /**
   * Feedback the assistant still owes the user, grouped by task chat.
   *
   * A task created during a call runs in the background; its result is queued
   * until the user reads the announcement (`Message.read_by` is the receipt).
   * The tasks screen renders the "feedback pending" chip from this list.
   * @param {{limit?: number}} [params]
   */
  pendingFeedback({ limit = 50 } = {}) {
    const qs = limit ? `?limit=${limit}` : ''
    return API.get(`/api/voice/notifications/pending${qs}`)
  },

  /**
   * Tell the pending feedback inside an open call. The announcement is stored as
   * an assistant message, so its `read_by` later closes the queue.
   */
  announceNotifications(sessionId) {
    return API.post(
      `/api/voice/sessions/${encodeURIComponent(sessionId)}/notifications`
    )
  }
})

export default voiceModule
