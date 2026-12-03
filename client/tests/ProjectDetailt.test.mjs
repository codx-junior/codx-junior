/**
 * `components/ProjectDetailt.vue` — the Home / top-bar project picker.
 *
 * Favorites come first, the remaining projects are ordered by what the user
 * recently visited, and a search keeps its match ranking while preferring the
 * user signals INSIDE the same rank. The rules live in
 * `src/utils/projectOrdering.js`; here we pin the wiring of the modal.
 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

const projectDetailt = await readFile(
  new URL('../src/components/ProjectDetailt.vue', import.meta.url),
  'utf8'
)

test('the Home picker offers favorites first and orders by recency', () => {
  assert.match(
    projectDetailt,
    /favoriteProjects,\n\s+orderProjects,\n\s+prioritizeWithinRank\n\} from '@\/utils\/projectOrdering'/
  )
  assert.match(projectDetailt, /favorites\(\) \{\n\s+return favoriteProjects\(/)
  assert.match(
    projectDetailt,
    /key: 'favorites',\n\s+label: 'Favorites'/,
    'the section is the first thing the modal shows'
  )
  assert.match(
    projectDetailt,
    /orderProjects\(this\.otherProjects, \{ recentIds: this\.recentIds \}\)/,
    'the remaining list is ordered by the projects of the day'
  )
  assert.match(
    projectDetailt,
    /groups\.map\(group => prioritizeWithinRank\(group, this\.userPriority\)\)/,
    'a search keeps its match ranking but prefers the user signals inside it'
  )
})

test('the star writes to the one favorite list of the user', () => {
  assert.match(projectDetailt, /toggleFavorite\(project\) \{/, 'the modal handles the star')
  assert.match(
    projectDetailt,
    /this\.\$storex\.ui\.togglePinProject\(project\.project_id\)/,
    'it writes to the pinned/favorite list of the UI store'
  )
})
