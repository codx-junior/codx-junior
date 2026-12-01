import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'
import {
  normalizeWorkspace,
  workspaceHint,
  workspaceLabel
} from '../src/utils/harnessMode.js'

const here = dirname(fileURLToPath(import.meta.url))
const read = path => readFileSync(resolve(here, path), 'utf8')

const home = read('../src/components/harness/mode/HarnessHome.vue')
const view = read('../src/views/HarnessModeView.vue')

test('the new-chat composer picks the project with the shared ProjectDetailt', () => {
  assert.match(
    home,
    /import ProjectDetailt from '@\/components\/ProjectDetailt\.vue'/,
    'the shared selector is imported'
  )
  assert.match(home, /<ProjectDetailt/, 'the picker is rendered')
  assert.match(home, /:model-value="project"/, 'it shows the active project')
  assert.match(home, /@select="onProjectSelected"/, 'the choice is reported to the view')
  assert.doesNotMatch(home, /<select/, 'the project dropdown is gone')
  assert.doesNotMatch(home, /projectOptions/, 'the dropdown options are gone')
})

test('choosing a project emits its id, never the object', () => {
  assert.match(
    home,
    /function onProjectSelected\(target\)[\s\S]*?const id = String\(target\?\.project_id/,
    'the emitted value is the project id'
  )
  assert.match(home, /emit\('select-project', id\)/, 'the view receives a plain id')
})

test('the branch selector is gone from the new-chat composer', () => {
  assert.doesNotMatch(home, /aria-label="Branch"/, 'no branch <select> is rendered')
  assert.doesNotMatch(home, /branches:\s*\{\s*type:\s*Array/, 'the branch list prop was dropped')
  assert.doesNotMatch(home, /branchOptions/, 'the branch options computed was dropped')
  assert.doesNotMatch(home, /update:branch/, 'nothing can change the branch from the composer')
})

test('the workspace toggle is labelled with the real branch name', () => {
  assert.match(home, /function workspaceLabelText\(workspace\)/, 'the label is derived, not the static one')
  assert.match(home, /\{\{ workspaceLabelText\(workspace\) \}\}/, 'the button renders the derived label')
  assert.doesNotMatch(home, /\{\{ workspace\.label \}\}/, 'the static "Current branch" label is not painted')
  assert.match(
    home,
    /const baseBranch = computed\(\(\) => String\(props\.branch \|\| props\.currentBranch/,
    'the branch comes from the ticket branch or the checked out one'
  )
})

test('the workspace toggle reports the clicked mode and paints the active one', () => {
  assert.match(home, /v-for="workspace in HARNESS_WORKSPACES"/, 'both modes are offered')
  assert.match(home, /emit\('update:workspace-mode', workspace\.id\)/, 'a click emits the mode')
  assert.match(
    home,
    /workspaceMode === workspace\.id[\s\S]*?bg-primary\/20 text-primary/,
    'the active mode is visibly pressed'
  )
})

test('the hint line names the branch the ticket runs on', () => {
  assert.match(
    home,
    /workspaceHint\(workspaceMode, baseBranch\)/,
    'the hint receives the branch now that the selector is gone'
  )
})

test('the harness view feeds the project, the branch and remembers the mode', () => {
  assert.match(view, /@select-project="selectProject"/, 'the picker reports the chosen project')
  assert.match(
    view,
    /:project="composerProject"/,
    'the picker value is the working project of the ticket, never the active one'
  )
  assert.doesNotMatch(
    view,
    /:projects="projects"\n\s+:mode="mode"/,
    'the composer no longer receives the project list'
  )
  assert.match(view, /:branch="selectedBranch"/, 'the bound branch is still passed')
  assert.match(view, /:current-branch="currentBranch"/, 'the checked out branch is still passed')
  assert.doesNotMatch(view, /:branches="branches"/, 'the branch list is no longer passed')
  assert.doesNotMatch(view, /@update:branch=/, 'the composer cannot update the branch')
  assert.match(view, /@update:workspace-mode="selectWorkspaceMode"/, 'the toggle reaches the view')
  assert.match(view, /workspace: workspaceMode\.value/, 'the mode is sent with the ticket')
  assert.match(
    view,
    /workspaceMode\.value = normalizeWorkspace\(value\)[\s\S]*?localStorage\.setItem/,
    'the choice is normalised and stored'
  )
  assert.match(view, /const stored = storedWorkspaceMode\(projectId\)/, 'the choice is restored per project')
})

test('workspaceLabel shows the branch name for the project checkout', () => {
  assert.equal(workspaceLabel('current', 'main'), 'main', 'the checked out branch is the label')
  assert.equal(workspaceLabel('current', '  feature/x  '), 'feature/x', 'the name is trimmed')
  assert.equal(workspaceLabel('current', ''), 'Current branch', 'the built-in label is the fallback')
  assert.equal(workspaceLabel('worktree', 'main'), 'Worktree', 'the worktree keeps its name')
})

test('workspaceHint names the branch of each workspace', () => {
  assert.match(workspaceHint('current', 'main'), /on main/)
  assert.match(workspaceHint('worktree', 'main'), /cut from main/)
  assert.match(workspaceHint('current', ''), /project checkout/, 'without a branch the built-in hint stays')
})

test('normalizeWorkspace keeps the toggle on a valid mode', () => {
  assert.equal(normalizeWorkspace('worktree'), 'worktree')
  assert.equal(normalizeWorkspace(' Worktree '), 'worktree', 'the value is trimmed and lowercased')
  assert.equal(normalizeWorkspace('current'), 'current')
  assert.equal(normalizeWorkspace(''), 'current', 'an empty value uses the default')
  assert.equal(normalizeWorkspace('nope'), 'current', 'an unknown value never reaches the API')
  assert.equal(normalizeWorkspace(null, ''), '', 'an empty fallback makes "unknown" detectable')
})
