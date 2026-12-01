# Voice assistant bar — minimal toolbar, hidden transcript, mobile fullscreen, tolerant noise filter

Status: **pending implementation** (spec only, no code touched).
Requested by the user twice in the voice chat; must be implemented in the code chat / task.

## Requirements (all four together, one PR)

1. **Minimal toolbar.** Only two action buttons stay visible: **hang up** (end call) and
   **finish task/chat**. Every other control (megaphone / repeat-last-message, language
   selector, chat switch arrows) moves into a secondary `⋯` overflow menu, or is removed
   when unused. The overflow menu must be reachable on mobile with one tap and must not
   change the toolbar height.
2. **Transcript hidden at start.** When the call starts, the text messages are hidden and
   the assistant works in voice-only mode. A visible toggle (small, in the toolbar or in
   the overflow menu) shows/hides the transcript, and the choice is remembered for the
   session (`localStorage`, key e.g. `codx.voice.transcriptVisible`) so it is not reset on
   every turn.
3. **Mobile fullscreen with transcript.** On the mobile breakpoint, while the transcript is
   visible, the voice assistant covers the whole screen (`position: fixed; inset: 0;
   height: 100dvh`) with no page scroll behind it and no cropped content. Use `100dvh`
   (fallback `100vh`), never `100vw`; respect safe-area insets (`env(safe-area-inset-*)`).
   When the transcript is hidden, the compact bar stays as it is.
4. **Tolerant noise filter.** Today background noise interrupts the conversation and stops
   the voice loop. Raise the speech-detection threshold / require N consecutive voiced
   frames before barge-in, add a short release/hold window before stopping playback, and
   ignore short blips (debounce). Optionally expose a "low / normal / aggressive"
   noise-suppression setting on `getUserMedia` (`noiseSuppression`, `autoGainControl`,
   `echoCancellation`) defaulting to a more tolerant value than today.

## Implementation notes

- Locate the real components before editing (do not guess paths):
  `rg -n "hangup|hang_up|hangUp|endCall|stopCall" client/src`
  `rg -n "VoiceChat|voice-chat|VoiceCall" client/src --files-with-matches`
  `rg -n "silence|threshold|vad|voiceActivity|speech" client/src`
- Reuse the existing message list ordering/max-height rule from
  `design/voice-chat-window-message-order.md` (reverse the data, never
  `column-reverse`; fixed `max-height` + `overflow-y: auto`). Mobile fullscreen must keep
  that scroll behaviour.
- The two remaining buttons must keep their accessible names (`aria-label`) so voice and
  screen-reader users can still act.
- The megaphone button being a no-op was reported by the user; if it moves to the overflow
  menu, fix or hide it in the same change instead of shipping a dead control.
- Verification: mobile viewport (Chrome devtools ≤ 430 px) — splash/voice overlay fits
  without scroll; desktop — toolbar renders two buttons + `⋯`; noisy environment — talking
  over background noise no longer stops the loop.