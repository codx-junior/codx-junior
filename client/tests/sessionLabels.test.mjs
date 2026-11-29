import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// ─────────────────────────────────────────────────────────────────────────────
// SESSION LABELS — CO-DESKTOP REDEPLOY
//
// The redeploy flow reuses the shared vocabulary: the button, its hint and the
// in-flight/completed notices live here, so the panel and the store never
// hardcode a user-facing string.
// ─────────────────────────────────────────────────────────────────────────────

const read = path => readFile(new URL(path, import.meta.url), 'utf8')

const labels = await read('../src/utils/sessionLabels.js')
const browsersStore = await read('../src/store/browsers.js')
const panel = await read('../src/components/browsers/BrowserSessionPanel.vue')

test('the redeploy labels exist', () => {
  assert.match(labels, /redeploy: 'Redeploy container'/)
  assert.match(labels, /redeployHint: 'Rebuild the container from the project of this co-desktop/)
  assert.match(labels, /noticeRedeploying: 'Redeploying co-desktop \{name\}…'/)
  assert.match(labels, /noticeRedeployed: 'Co-desktop redeployed'/)
})

test('the redeploy labels are actually used by the co-desktop UI', () => {
  assert.match(panel, /sessionLabels\.redeploy\b/)
  assert.match(panel, /sessionLabels\.redeployHint\b/)
  assert.match(browsersStore, /label\('noticeRedeploying'/)
})

test('the redeploy label does not collide with the restart one', () => {
  assert.notEqual(
    labels.match(/redeploy: '([^']*)'/)?.[1],
    labels.match(/restart: '([^']*)'/)?.[1]
  )
})
