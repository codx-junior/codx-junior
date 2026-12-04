/**
 * Project icon resolution (`src/utils/projectIcon.js`).
 *
 * A project icon is either a URL or the path of a file inside the project.
 * Only a URL can be used as `<img src>`: a path would be requested from the web
 * server as a route and answer 404, so the API layer resolves it into the
 * project file endpoint and keeps the stored value apart.
 *
 * Run with: `cd client && npm test`
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import test from 'node:test'

import {
  isRenderableIcon,
  projectIconFileUrl,
  projectIconUrl,
  withProjectIcon
} from '../src/utils/projectIcon.js'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const api = readFileSync(join(ROOT, 'src/api/api.js'), 'utf8')

const project = {
  project_id: 'p1',
  project_name: 'app',
  abs_project_path: '/projects/app',
  codx_path: '/projects/app/.codx'
}

const query = (url) => new URLSearchParams(url.split('?')[1])

test('a URL is rendered as it is, a project file path is served by the API', () => {
  assert.equal(isRenderableIcon('https://cdn.example.com/logo.png'), true)
  assert.equal(isRenderableIcon('data:image/png;base64,AAA'), true)
  assert.equal(isRenderableIcon('/api/images/generated/a.png'), true)
  assert.equal(isRenderableIcon('assets/logo.png'), false)
  assert.equal(isRenderableIcon('/projects/app/assets/logo.png'), false)

  assert.equal(
    projectIconUrl(project, 'https://cdn.example.com/logo.png'),
    'https://cdn.example.com/logo.png'
  )
  assert.equal(projectIconUrl(project, ''), '')

  const url = projectIconUrl(project, 'assets/logo.png')
  assert.match(url, /^\/api\/files\/download\?/)
  assert.equal(query(url).get('path'), '/projects/app/assets/logo.png')
  assert.equal(query(url).get('inline'), 'true')
  assert.equal(
    query(url).get('codx_path'),
    '/projects/app/.codx',
    'the project travels in the URL: the project list renders icons of other projects'
  )
})

test('an absolute project path is used as is', () => {
  const url = projectIconFileUrl(project, '/projects/app/docs/icon.svg')
  assert.equal(query(url).get('path'), '/projects/app/docs/icon.svg')
})

test('withProjectIcon keeps the stored value and renders the resolved one', () => {
  const resolved = withProjectIcon({ ...project, project_icon: 'assets/logo.png' })
  assert.equal(resolved.project_icon_path, 'assets/logo.png', 'the stored value is what the form edits')
  assert.match(resolved.project_icon, /^\/api\/files\/download\?/)

  const remote = withProjectIcon({ ...project, project_icon: 'https://cdn.example.com/logo.png' })
  assert.equal(remote.project_icon, 'https://cdn.example.com/logo.png')
  assert.equal(remote.project_icon_path, 'https://cdn.example.com/logo.png')

  // Re-resolving an already resolved object must not wrap the URL twice.
  const twice = withProjectIcon({ ...resolved })
  assert.equal(twice.project_icon, resolved.project_icon)
})

test('the API resolves the icon of every project it returns', () => {
  assert.match(api, /import \{ withProjectIcon \} from '\.\.\/utils\/projectIcon'/)
  assert.match(
    api,
    /API\.allProjects = \(projects \|\| \[\]\)\.map\(withProjectIcon\)/,
    'GET /api/projects'
  )
  assert.match(
    api,
    /const data = await API\.get\('\/api\/settings'\)[\s\S]{0,400}withProjectIcon\(data\)/,
    'GET /api/settings'
  )
})
