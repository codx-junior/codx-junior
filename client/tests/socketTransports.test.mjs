import test from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'node:http'

import { Server } from 'socket.io'
import { io } from 'socket.io-client'

import {
  SOCKET_TRANSPORTS,
  socketConnectionOptions,
} from '../src/api/socketOptions.js'

/**
 * Regression guard for the "web socket is not working" report that followed an
 * `install.sh --update`: the browser client forced `transports: ['websocket']`,
 * so an edge/proxy that dropped the upgrade left the UI with no socket at all
 * while the REST API kept answering.
 *
 * A polling-only Socket.IO server models exactly that environment: the
 * WebSocket handshake is unavailable, but plain HTTP works.
 */
async function startPollingOnlyServer(t) {
  const httpServer = createServer()
  const sio = new Server(httpServer, {
    path: '/api/socket.io',
    transports: ['polling'],
    serveClient: false,
  })
  await new Promise((resolve) => httpServer.listen(0, '127.0.0.1', resolve))
  t.after(() => {
    sio.close()
    httpServer.closeAllConnections?.()
    httpServer.close()
  })
  return `http://127.0.0.1:${httpServer.address().port}`
}

function canConnect(url, options, timeoutMs = 2000) {
  return new Promise((resolve) => {
    const socket = io(url, { ...options, reconnection: false, timeout: timeoutMs })
    const finish = (connected) => {
      clearTimeout(timer)
      socket.close()
      resolve(connected)
    }
    const timer = setTimeout(() => finish(false), timeoutMs)
    socket.once('connect', () => finish(true))
    socket.once('connect_error', () => finish(false))
  })
}

test('the connection prefers HTTP polling before the WebSocket upgrade', () => {
  assert.deepEqual(SOCKET_TRANSPORTS, ['polling', 'websocket'])
})

test('each connection gets its own options and transports array', () => {
  const first = socketConnectionOptions()
  const second = socketConnectionOptions()
  first.transports.shift()
  assert.deepEqual(second.transports, ['polling', 'websocket'])
})

test('the client connects through polling when the websocket upgrade is unavailable', async (t) => {
  const url = await startPollingOnlyServer(t)
  assert.equal(await canConnect(url, socketConnectionOptions()), true)
})

test('websocket-only has no fallback (the guarded regression)', async (t) => {
  const url = await startPollingOnlyServer(t)
  const options = { ...socketConnectionOptions(), transports: ['websocket'] }
  assert.equal(await canConnect(url, options), false)
})
