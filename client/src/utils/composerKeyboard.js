/**
 * Keyboard rules of the message composer (`ChatInputBox`).
 *
 * They live here, framework free, so every host of the composer — the main chat,
 * quick chat, the kanban quick chat and the harness views — shares ONE rule and
 * the rule can be tested without mounting a component:
 *
 *   Enter             → send the message (`send`)
 *   Ctrl/Cmd+Enter    → add a new line (`newline`)
 *   Shift+Enter       → add a new line (`newline`)
 *   Ctrl+Shift+Enter  → add the message without asking the AI (`add-message`)
 *   anything else     → `none`, the composer leaves the key alone
 *
 * The composer only PREVENTS the browser default for the actions it performs
 * itself: a line break is what the textarea does natively, so it is never
 * cancelled, only kept away from host shortcuts.
 */

/** What a key press means for the composer. */
export const COMPOSER_ENTER = {
  send: 'send',
  newline: 'newline',
  addMessage: 'add-message',
  none: 'none'
}

/** Short hint shown in the composer (tooltip) so the shortcuts are discoverable. */
export const COMPOSER_SHORTCUT_HINT = 'Enter sends · Ctrl+Enter adds a new line'

/**
 * True while an IME (Japanese, Chinese, Korean…) is composing: the Enter there
 * confirms the candidate, it must never send the message.
 *
 * @param {KeyboardEvent} event Key event of the composer.
 * @return {boolean} True when the key belongs to the IME, not to the composer.
 */
export function isImeComposing(event) {
  if (!event) return false
  // `keyCode === 229` is the legacy signal some browsers still send.
  return event.isComposing === true || event.keyCode === 229
}

/**
 * Decide what a key press means for the composer.
 *
 * @param {KeyboardEvent} event Key event of the composer.
 * @param {object} [options]
 * @param {boolean} [options.suggestionsOpen] A mention/emoji popup owns the
 *   bare Enter: sending now would ship a half-written `@mention`.
 * @param {boolean} [options.disabled] The composer is read-only or busy: Enter
 *   keeps its native line-break behaviour instead of sending.
 * @return {string} One of `COMPOSER_ENTER`.
 */
export function resolveComposerEnterAction(event, options = {}) {
  if (!event || event.key !== 'Enter' || isImeComposing(event)) return COMPOSER_ENTER.none

  // The explicit shortcuts win even with a popup open: the user asked for them.
  const command = Boolean(event.ctrlKey || event.metaKey)
  if (command) return event.shiftKey ? COMPOSER_ENTER.addMessage : COMPOSER_ENTER.newline
  // Alt+Enter (or AltGr) is not a send: never hijack it.
  if (event.altKey) return COMPOSER_ENTER.none
  if (event.shiftKey) return COMPOSER_ENTER.newline

  // A bare Enter sends, unless the mention/emoji popup owns it or the composer
  // is read-only/busy, where the plain line break is the useful behaviour.
  if (options.suggestionsOpen) return COMPOSER_ENTER.none
  if (options.disabled) return COMPOSER_ENTER.none
  return COMPOSER_ENTER.send
}

/**
 * True when the composer must let the browser do its normal thing with the key
 * (a line break, or a key it does not own at all).
 *
 * @param {string} action Action returned by ``resolveComposerEnterAction``.
 * @return {boolean} True when ``preventDefault()`` must NOT be called.
 */
export function composerKeepsKeyDefault(action) {
  return action === COMPOSER_ENTER.none || action === COMPOSER_ENTER.newline
}
