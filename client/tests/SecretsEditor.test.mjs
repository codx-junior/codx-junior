/**
 * Secrets editor (no DOM).
 *
 * Two behaviours are easy to lose and both are user-visible:
 *
 * 1. While WRITING a secret the value must be readable: the operator has to be
 *    able to check a token that was pasted from a password manager, so the
 *    field is a plain text input — never `type="password"`, and never with the
 *    browser autofill/capitalisation that corrupts a pasted secret. Reading the
 *    value back is still impossible: the table and the detail view only ever
 *    render the NAME, because no endpoint returns the value.
 * 2. A project secret and a global secret with the same name can coexist, and
 *    the PROJECT one wins. The form has to say so next to the scope selector,
 *    otherwise an operator cannot know which value an agent will receive.
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import test from 'node:test'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(join(ROOT, path), 'utf8')

const editor = read('src/components/secrets/SecretsEditor.vue')

test('the value field is visible while writing: no password input in the editor', () => {
  assert.doesNotMatch(editor, /type="password"/, 'the value must not be masked')
  assert.doesNotMatch(editor, /:type=/, 'the input type is not toggled at runtime')
  assert.match(
    editor,
    /v-model="form\.value"\s*\n\s*type="text"/,
    'the value is a plain text input bound to form.value'
  )
})

test('the visible value field does not let the browser rewrite the secret', () => {
  const field = editor.match(/<input\s*\n\s*v-model="form\.value"[\s\S]*?\/>/)
  assert.ok(field, 'the value input exists')
  const markup = field[0]
  assert.match(markup, /autocomplete="off"/, 'no stored-password autofill')
  assert.match(markup, /autocapitalize="off"/, 'mobile keyboards must not capitalise a token')
  assert.match(markup, /autocorrect="off"/)
  assert.match(markup, /spellcheck="false"/, 'no spellchecker touching a credential')
  assert.match(markup, /class="[^"]*font-mono/, 'a monospace field makes a token readable')
})

test('the form keeps telling the operator to type the value here and never in a chat', () => {
  assert.match(editor, /The value is visible while you type it/)
  assert.match(editor, /never in a\s*\n?\s*chat/i)
  assert.match(editor, /never returned by any endpoint/)
})

test('reading a secret back stays impossible: only the name is rendered', () => {
  assert.match(editor, /<td class="font-mono text-xs">\{\{ row\.name \}\}<\/td>/, 'the table lists names')
  assert.doesNotMatch(editor, /row\.value/, 'no row exposes a value')
  assert.doesNotMatch(editor, /selected\.value/, 'the detail view does not render the value')
  assert.match(editor, /the value is written once and never read back/)
})

test('setting a new value starts empty instead of echoing the stored one', () => {
  assert.match(
    editor,
    /reuse\(row\) \{[\s\S]{0,400}this\.form\.value = ''/,
    'reusing a row clears the value field'
  )
})

test('the form states the precedence: a project secret wins over a global one', () => {
  assert.match(editor, /<option value="global">/, 'global scope is offered')
  assert.match(editor, /<option value="projects">/, 'project scope is offered')
  assert.match(editor, /A project secret wins over a global one with the same name\./)
  assert.match(
    editor,
    /a child's own declaration of the same name still wins/,
    'the child-project note documents the fallback'
  )
})
