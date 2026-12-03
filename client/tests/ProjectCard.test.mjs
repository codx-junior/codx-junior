/**
 * `components/ProjectCard.vue` — the project row of every picker.
 *
 * It carries the star that feeds the ONE favorite list of the user
 * (`ui.pinnedProjects`, the same list the sidebar quick switcher pins), so the
 * star must be an action of its own and must never select the project.
 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

const projectCard = await readFile(
  new URL('../src/components/ProjectCard.vue', import.meta.url),
  'utf8'
)

test('the project row offers a star that does not select the project', () => {
  assert.match(projectCard, /emits: \['select', 'open-folder', 'toggle-favorite'\]/)
  assert.match(
    projectCard,
    /@click\.stop="\$emit\('toggle-favorite', project\)"/,
    'the star must not select the project'
  )
  assert.match(projectCard, /Add to favorites/)
  assert.match(projectCard, /Remove from favorites/, 'and it says how to undo it')
})
