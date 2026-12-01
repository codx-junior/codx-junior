/**
 * The coworking gallery must be able to turn a project folder into an image.
 *
 * The ticket: "The project has a website in the folder 'website' ... create a
 * custom coworking image from a prompt".  The backend pipeline exists
 * (`/api/computers/library/custom/from-folder`), so the gallery has to expose
 * it: a "From folder" form (folder + prompt + live changes + open in a tab +
 * start it), a Build button per folder image and the build log.
 */
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const read = path => readFileSync(resolve(here, '..', path), 'utf8')

const gallery = read('src/components/browsers/CoworkingImageGallery.vue')
const api = read('src/api/modules/computers.js')

test('the API module posts the folder build and the rebuild', () => {
  assert.match(
    api,
    /async createCoworkingImageFromFolder\(payload\) \{\s*return API\.post\('\/api\/computers\/library\/custom\/from-folder', payload\)/,
    'the folder build must post to the from-folder route'
  )
  assert.match(
    api,
    /async buildCoworkingImage\(imageId, options = \{\}\) \{[\s\S]{0,160}?\/build\$\{query\}`/,
    'the rebuild must post to the {image_id}/build route (as_task adds the query)'
  )
  assert.match(
    api,
    /const query = options\.as_task \? '\?as_task=true' : ''/,
    'the rebuild is delegated with a query flag, like the folder build'
  )
})

test('the gallery has a "From folder" form wired to the folder build', () => {
  assert.match(gallery, /From folder/, 'the launcher button must be visible')
  assert.match(gallery, /startFolder\(\) \{[\s\S]{0,200}?this\.mode = this\.mode === 'folder'/)

  const submit = gallery.match(/async submitFromFolder\(\) \{[\s\S]*?\n    \},/)
  assert.ok(submit, 'submitFromFolder must exist')
  const body = submit[0]
  assert.match(body, /createCoworkingImageFromFolder\(\{/)
  const payload = body.match(/createCoworkingImageFromFolder\(\{([\s\S]*?)\}\)/)
  assert.ok(payload, 'the folder build call must receive a payload')
  for (const field of ['folder', 'prompt', 'live', 'run', 'web']) {
    assert.match(
      payload[1],
      new RegExp(`(^|\\s)${field}(:|,)`, 'm'),
      `the payload must carry ${field}`
    )
  }
  assert.match(body, /this\.builds = \{ \.\.\.this\.builds, \[imageId\]: result \}/)
})

test('a folder image can be rebuilt from its card and shows the log', () => {
  const build = gallery.match(/async buildImage\(image\) \{[\s\S]*?\n    \},/)
  assert.ok(build, 'buildImage must exist')
  // The rebuild is delegated to a codx-junior task: the card asks for `as_task`
  // and never waits for the `docker build`.
  assert.match(
    build[0],
    /buildCoworkingImage\(\s*image\.id,\s*\{ as_task: true \}\s*\)/
  )
  assert.match(build[0], /result\?\.queued[\s\S]{0,900}?chat_id: result\.task_id/)

  // The button only appears for a folder context and the log only after a build.
  assert.match(gallery, /v-if="image\.context_folder"[\s\S]{0,400}?@click="buildImage\(image\)"/)
  assert.match(gallery, /v-if="builds\[image\.id\]\.log"/)
  assert.match(gallery, /builds\[image\.id\]\.live_changes/)
})

test('using the image keeps the web live view for a web folder', () => {
  const choose = gallery.match(/choose\(image\) \{[\s\S]*?\n    \},/)
  assert.ok(choose, 'choose must exist')
  assert.match(choose[0], /live_view: image\.web_app \? 'web' : 'screenshot'/)
  assert.match(choose[0], /strip_prefix: Boolean\(image\.web_app\)/)
})

test('the base folder is chosen in the project explorer, like the downloads selector', () => {
  assert.match(
    gallery,
    /import BrowserFolderPicker from '\.\/BrowserFolderPicker\.vue'/,
    'the gallery must reuse the project folder picker'
  )
  assert.match(gallery, /components: \{ BrowserFolderPicker \}/)

  // The button is the only way to fill the folder: it opens the explorer.
  assert.match(gallery, /@click="openFolderPicker"/)
  assert.match(
    gallery,
    /<BrowserFolderPicker[\s\S]{0,900}?mode="single"[\s\S]{0,900}?@select="onFolderPicked"/,
    'the picker must open in single mode and report the chosen folder'
  )
  assert.match(
    gallery,
    /v-if="mode === 'folder' && !folderPicker"/,
    'the explorer replaces the folder form while it is open'
  )

  const picked = gallery.match(/onFolderPicked\(selection\) \{[\s\S]*?\n    \},/)
  assert.ok(picked, 'onFolderPicked must exist')
  assert.match(picked[0], /this\.folderForm\.folder = chosen/, 'the selection fills the build context')
  assert.match(picked[0], /cannot be a build context/, 'the project root is refused')
  assert.match(picked[0], /this\.folderPicker = false/, 'picking closes the explorer')
})

test('a delegated build is never rendered as a silent failure', () => {
  const build = gallery.match(/async buildImage\(image\) \{[\s\S]*?\n    \},/)
  assert.ok(build, 'buildImage must exist')
  // The queued answer keeps its own state instead of an empty build result, and
  // a failed request keeps the real message for the card.
  assert.match(build[0], /queued: true,[\s\S]{0,80}?task_id: result\.task_id/)
  assert.match(build[0], /failed: true, error: message/)

  // Each state has its own panel and a result is only rendered when it exists.
  assert.match(gallery, /v-if="builds\[image\.id\]\?\.queued && !builds\[image\.id\]\.building"/)
  assert.match(gallery, /v-else-if="builds\[image\.id\]\?\.failed && !builds\[image\.id\]\.building"/)
  assert.match(gallery, /typeof builds\[image\.id\]\?\.ok === 'boolean'/)
  // The queued panel links to the created task and the failed one shows why.
  assert.match(gallery, /@click="openTask\(builds\[image\.id\]\)"/)
  assert.match(gallery, /\{\{ builds\[image\.id\]\.error \}\}/)
})

test('a request without a detail still explains itself', () => {
  const errorText = gallery.match(/errorText\(error, fallback\) \{[\s\S]*?\n    \},/)
  assert.ok(errorText, 'errorText must exist')
  assert.match(errorText[0], /response\?\.data\?\.detail/, 'the server detail wins')
  assert.match(errorText[0], /JSON\.stringify\(detail\)/, 'an object detail is serialised')
  assert.match(errorText[0], /HTTP \$\{status\}/, 'a bare HTTP error names its status')
  assert.match(gallery, /this\.formError = this\.errorText\(error, fallback\)/)
})