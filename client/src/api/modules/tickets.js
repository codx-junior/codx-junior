/**
 * Ticketing API module.
 *
 * A ticket is a REQUEST one project places on another (see
 * `codx/junior/api/tickets.py` and `codx/junior/ticketing/service.py`). The
 * requester keeps the queue: it declares the notification contract when it
 * places the ticket (`notify_mode` / `notify_chat`) and consumes the outcome
 * here, INSIDE its own project, so the target never touches this project's
 * tasks.
 *
 * The counter shown next to the `tickets` board reads `notifications()`: one
 * entry per ticket that was delivered, declined or withdrawn and was not
 * consumed yet.
 *
 * @example
 * const api = await $storex.api.project(project)
 * const pending = await api.tickets.notifications()
 */

const BASE = '/api/tickets'

/**
 * Build a query string, skipping empty values.
 * @param {Object} params
 * @returns {string} `?a=1&b=2` or `''`.
 */
function toQuery(params = {}) {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value === undefined || value === null || value === '') return
    search.set(key, String(value))
  })
  const query = search.toString()
  return query ? `?${query}` : ''
}

/**
 * Build the tickets API bound to one API instance.
 * @param {Object} API - API instance (active project or a project-scoped one).
 * @returns {Object} Tickets API.
 */
export const ticketsModule = (API) => ({
  /**
   * Tickets of this project in both directions (`outgoing` = placed by it,
   * `incoming` = placed here by a parent or a linked project).
   * @param {Object} params - direction, status, target_project, include_closed.
   */
  list(params = {}) {
    return API.get(`${BASE}${toQuery(params)}`)
  },

  /**
   * One ticket with its conversation and autonomy state.
   * @param {String} ticketId - Ticket id (== chat id).
   */
  get(ticketId) {
    return API.get(`${BASE}/${encodeURIComponent(ticketId)}`)
  },

  /**
   * Notifications waiting for THIS project as the requester of a ticket.
   * @param {Object} params - include_acknowledged (false by default).
   * @returns {Promise<Array>} One payload per notification (`pending` flag,
   *   `delivered_status`, `notify_mode`, `notify_chat_id`).
   */
  notifications(params = {}) {
    return API.get(`${BASE}/notifications${toQuery(params)}`)
  },

  /**
   * Consume one notification: the linked task gets the outcome, goes back to
   * `todo` (`resume` mode) and is scheduled. Idempotent.
   * @param {String} ticketId - Ticket id.
   * @param {Object} body - note.
   */
  acknowledge(ticketId, body = {}) {
    return API.post(
      `${BASE}/${encodeURIComponent(ticketId)}/acknowledge`,
      body
    )
  },
})
