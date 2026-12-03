/**
 * `components/ProjectList.vue` — the "Select Project" picker.
 *
 * It lists the user's Favorites first, then the projects recently visited, and
 * every row carries the star that feeds the same list. The ordering rules live
 * in `src/utils/projectOrdering.js` (unit-tested in `projectOrdering.test.mjs`);
 * here we pin the wiring of the view.
 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

const projectList = await readFile(
  new URL('../src/components/ProjectList.vue', import.meta.url),
  'utf8'
)

test('Select Project renders favorites and recently visited first', () => {
  assert.match(
    projectList,
    /import \{ favoriteProjects, recentlyVisitedProjects \} from '@\/utils\/projectOrdering'/
  )
  assert.match(
    projectList,
    /favoritesToShow\(\) \{\n\s+return favoriteProjects\(this\.matchingProjects, this\.favoriteIds\)/
  )
  assert.match(
    projectList,
    /recentToShow\(\) \{[\s\S]{0,220}?recentlyVisitedProjects\(this\.matchingProjects/,
    'the visited projects follow the favorites'
  )
  assert.match(projectList, />Favorites</)
  assert.match(projectList, /Recently visited/)
  // The projects of the two top groups are never listed a second time below.
  assert.match(
    projectList,
    /promotedIds\(\) \{[\s\S]{0,220}?\.map\(project => String\(project\.project_id\)\)/
  )
  assert.match(projectList, /filter\(p => !this\.promotedIds\.has\(String\(p\.project_id\)\)\)/)
})

test('the star writes to the one favorite list of the user', () => {
  assert.match(projectList, /toggleFavorite\(project\) \{/, 'the picker handles the star')
  assert.match(
    projectList,
    /this\.\$storex\.ui\.togglePinProject\(project\.project_id\)/,
    'it writes to the pinned/favorite list of the UI store'
  )
})
