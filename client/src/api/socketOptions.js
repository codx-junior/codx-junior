/**
 * Options for the Socket.IO client connection.
 *
 * This lives in its own dependency-free module so the transport policy can be
 * unit-tested without booting Vue or opening a browser.
 *
 * TRANSPORTS — WHY NOT WEBSOCKET-ONLY
 * -----------------------------------
 * The client used `transports: ['websocket']`. That works on a LAN, but it has
 * no fallback: when the WebSocket upgrade does not complete, Socket.IO never
 * connects and the whole UI stays "API is not connected" while every REST call
 * keeps working. That is exactly what happens behind an edge/CDN or reverse
 * proxy that drops `Upgrade: websocket` (or rate-limits it after the reconnect
 * storm of an update), and it is why a working instance could look broken right
 * after `install.sh --update`.
 *
 * Keep polling first: it is a plain HTTP request, so it works through every
 * proxy, and Engine.IO upgrades the same session to WebSocket as soon as the
 * upgrade succeeds. `tryAllTransports` makes the client try the next transport
 * if polling itself is unavailable, instead of retrying the first one forever.
 */
export const SOCKET_TRANSPORTS = ['polling', 'websocket']

/**
 * Build a fresh options object for one connection.
 *
 * The caller may connect several times (login, company switch, socket
 * replacement), and Engine.IO is allowed to mutate the options it receives.
 * Returning a new object — and a new transports array — keeps one failed
 * connection from changing the policy of the next one.
 *
 * @returns {Object} Options accepted by `io()` from socket.io-client.
 */
export function socketConnectionOptions() {
  return {
    path: '/api/socket.io',
    reconnectionDelayMax: 5000,
    transports: [...SOCKET_TRANSPORTS],
    tryAllTransports: true,
  }
}
