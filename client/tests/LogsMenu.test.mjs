import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// ─────────────────────────────────────────────────────────────────────────────
// ADMIN "LOGS" SUBMENU → LogsMenu.vue
//
// The submenu groups every log surface of the installation (application logs,
// API monitoring, chat logs, decision model logs) plus the analytics views
// (Analytics, Metrics). It hides itself when the install profile exposes
// neither the `logs` nor the `analytics` feature, so no dead links are shown.
// ─────────────────────────────────────────────────────────────────────────────

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

const logsMenu = await read('../src/components/main-menu/LogsMenu.vue')
const mobileConfig = await read('../src/config/mobile.js')

test('the Logs submenu is titled Logs and hides itself when nothing is exposed', () => {
  assert.match(logsMenu, /<MenubarSub v-if="visible" title="Logs">/)
  assert.match(
    logsMenu,
    /visible\(\)\s*\{[\s\S]{0,220}?featureEnabled\('logs'\) \|\| this\.featureEnabled\('analytics'\)/
  )
  assert.match(logsMenu, /isFeatureEnabled\(this\.\$storex\?\.features, featureId\)/)
})

test('the Logs submenu links to every log surface', () => {
  // All logs → application log explorer (feature `logs`).
  assert.match(logsMenu, /v-if="featureEnabled\('logs'\)" @click="\$ui\.toggleLogs\(\)"/)
  assert.match(logsMenu, /\$ui\.toggleLogs\(\)"[\s\S]{0,90}?All logs/)
  // API monitoring (feature `logs`).
  assert.match(logsMenu, /@click="\$ui\.openApp\('api-monitoring'\)"[\s\S]{0,90}?API monitoring/)
  // Chat logs + decision model logs (feature `analytics`).
  assert.match(logsMenu, /@click="\$ui\.openChatLogs\(\)"[\s\S]{0,90}?Chat logs/)
  assert.match(logsMenu, /@click="\$ui\.openDecisionModelLogs\(\)"[\s\S]{0,90}?Decision model logs/)
})

test('the Logs submenu links to the analytics views', () => {
  assert.match(logsMenu, /@click="\$ui\.setActiveTab\('analytics'\)"[\s\S]{0,90}?Analytics/)
  assert.match(logsMenu, /@click="\$ui\.openApp\('metrics'\)"[\s\S]{0,90}?Metrics/)
})

test('the mobile app catalogue labels the git view as Repository too', () => {
  assert.match(mobileConfig, /key: 'git-view',\s*title: 'Repository'/)
  assert.match(mobileConfig, /'git-view': 'Repository'/)
})
