/**
 * Open the voice assistant from a mobile entry point (the bottom tab bar and
 * the "Everything" sheet both use this).
 *
 * One behaviour for every entry point, so the footer icon and the launcher card
 * can never drift apart:
 *
 *   • a call is live → `restore()` brings the minimized overlay back on screen.
 *     Starting again would tear down the running session (the store creates a
 *     new call), so resuming is the only safe action.
 *   • no call → `openAssistant()` reuses (or creates) the "codx-junior
 *     assistant" chat and starts the conversation there.
 *
 * Returns 'restored' | 'opened' | 'unavailable' so callers and tests can tell
 * what happened instead of guessing from side effects.
 */
export async function openVoiceAssistant(storex) {
  const voice = storex?.voice
  if (!voice) return 'unavailable'
  if (voice.session?.status === 'active') {
    await voice.restore?.()
    return 'restored'
  }
  await voice.openAssistant?.()
  return 'opened'
}
