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

/**
 * Desktop entry point (the left-bar launcher).
 *
 * Same "resume, never restart" rule as the mobile entries, plus the surface the
 * assistant lives in on a desktop screen (`utils/voice/placement.js`):
 *
 *   • `docked`  → the default. The panel is embedded in the left bar, so a
 *                 COLLAPSED rail has to expand first: 64px cannot host it.
 *   • `tab`     → the assistant already owns a dockview panel/tab: focus it
 *                 instead of opening a second surface over the workspace.
 *   • floating  → just open/resume; the window is already free-standing.
 *
 * Returns 'restored' | 'opened' | 'unavailable' (or 'focused' for a tab).
 */
export async function openDesktopVoiceAssistant(storex) {
  const voice = storex?.voice
  const ui = storex?.ui
  if (!voice) return 'unavailable'
  const placement = ui?.voiceAssistantPlacement || ui?.voicePlacement || 'docked'
  if (placement === 'tab') {
    await ui.openApp?.('assistant')
    return 'focused'
  }
  if (placement === 'docked' && !ui?.isMobile) ui?.expandSidebar?.()
  return openVoiceAssistant(storex)
}
