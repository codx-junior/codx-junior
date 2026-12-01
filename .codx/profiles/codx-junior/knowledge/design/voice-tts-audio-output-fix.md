# Voice call — assistant audio (TTS) goes silent while the call stays alive

Status: **spec + diagnosis + paste-ready implementation, no code touched yet**
(requested from the voice assistant, to be implemented in the code chat of the task
"voice assistant has no audio output").

## Symptom (as reported)
1. The live call connects, the assistant answers in text, but nothing is heard on the output device.
2. Tab is not muted, system volume is up.
3. Happens more often after several turns, or after the user interrupts the assistant.
4. A later turn does not recover the audio: it stays silent for the rest of the call.

This points to a **client-side playback state leak**, not to the model/TTS backend: the transcript
keeps streaming (WS alive) and the mic keeps working, only the `<audio>` output dies.

## Most probable root causes (check in this order)
1. **A new media element per chunk/sentence** (`new Audio(url)` / one `<audio>` per delta) with no
   teardown. Browsers cap concurrent elements; leaked elements keep `playing` state and the next
   `play()` rejects or silently no-ops.
2. **`play()` promise rejected (NotAllowedError / AbortError) and swallowed** by `.catch(() => {})`.
   The internal `isSpeaking` / `busy` flag stays `true`, so the queue never advances again and the
   call looks alive but mute. AbortError is the normal outcome of an interruption — it must be
   treated as "cancelled", not "keep going".
3. **`muted` / `volume` left at 0** by the interrupt path (barge-in sets `audio.muted = true` or
   `volume = 0` to silence the assistant and never restores it).
4. **`setSinkId()` on a device that disappeared** (headphones unplugged, Bluetooth switch). The call
   now goes to a dead sink; `setSinkId` rejects with `NotFoundError`/`OverconstrainedError` and,
   if not caught, the element stops producing sound for the rest of the session.
5. **`AudioContext` suspended** (`ctx.state === 'suspended'`) after a tab change or an interrupt,
   when TTS is played through WebAudio instead of an `<audio>` element. Needs `ctx.resume()` on the
   next user gesture / before every chunk.
6. Object URLs never revoked (`URL.revokeObjectURL`) — slow leak, mainly relevant on mobile.

## Required behaviour
- **Single reusable player**: one hidden `<audio id="tts-player">` (or one `AudioContext`) created
  once when the call starts, reused for every chunk. Refuse to create a second one.
- Before every playback: `audio.muted = false`, `audio.volume = 1` (or the user's stored level),
  `audio.srcObject`/`src` set to the new chunk.
- `await audio.play()` inside `try/catch`; distinguish:
  - `AbortError` → normal (new chunk or barge-in): cancel the pending queue, do **not** raise the
    error banner, and always reset the "speaking" flag in a `finally`.
  - `NotAllowedError` → autoplay policy: show a visible **"Tap to enable audio"** button and retry
    `play()` from that click handler. Never stay silent without a UI hint.
  - `NotFoundError`/`OverconstrainedError` from `setSinkId` → fall back to the default device
    (`setSinkId('')`), clear the stored sink id and warn the user once.
- **Watchdog**: if a turn produced audio chunks but ended with no `timeupdate` progress for >1.5 s,
  log `tts_audio_stalled`, reset the player and retry the same chunk once.
- **Recovery per turn**: the turn-start handler must always reset `muted=false`, `volume>0`,
  `currentTime=0`, and if `AudioContext` is used, `await ctx.resume()`.
- **Device change listener**: `navigator.mediaDevices.ondevicechange` → re-validate the stored sink
  id against `enumerateDevices()`; fall back to default when it vanished.
- **Telemetry** (cheap, keeps the next debug fast): emit `tts_play_start`, `tts_play_ok`,
  `tts_play_error` with `{ name: err.name, message, sinkId, turnId }` on the existing client log
  channel; surface the last error in the voice widget's status line.

## Step 0 — confirm the root cause before patching (30 s in DevTools)

Run this in the console of the mute call, once while the assistant "speaks":

```js
const audios = [...document.querySelectorAll('audio')];
console.table(audios.map(a => ({
  src: (a.currentSrc || a.src || 'stream').slice(-60),
  paused: a.paused, muted: a.muted, volume: a.volume,
  readyState: a.readyState, time: a.currentTime.toFixed(2), err: a.error?.code ?? null
})));
```

Interpretation:
- `audios.length` grows turn after turn → **cause 1** (element leak).
- One element with `paused: true` and no error → the `play()` promise was rejected and swallowed
  (**cause 2**); the console of the *network* tab will not show anything, so also check for
  `NotAllowedError` warnings.
- `muted: true` or `volume: 0` on the only element → **cause 3** (interrupt path).
- Element fine, `paused: false`, `time` advancing, still nothing audible → **cause 4** (`sinkId`);
  compare `navigator.mediaDevices.enumerateDevices()` with the id passed to `setSinkId`.

## Files to locate first
This project's voice call player is not mapped yet in the knowledge base. Find it with:

```
grep -rn "setSinkId\|new Audio(\|<audio\|createMediaElementSource" client/src --include=*.vue --include=*.ts
grep -rn "isSpeaking\|barge-in\|bargeIn" client/src
```

Patch **that one place**; do not duplicate the fix in the mobile view — the mobile view must reuse
the same player/composable.

## Paste-ready reference implementation

```ts
// client/src/composables/useTtsPlayer.ts
import { ref, shallowRef, onBeforeUnmount } from 'vue'

export type TtsState = 'idle' | 'playing' | 'needs-gesture' | 'error'

export function useTtsPlayer(onError?: (msg: string) => void) {
  const audio = shallowRef<HTMLAudioElement | null>(null)
  const state = ref<TtsState>('idle')
  const lastError = ref<string | null>(null)
  let pending: string | null = null            // chunk waiting for a user gesture
  let speaking = false
  let watchdog: number | undefined

  function ensure(): HTMLAudioElement {
    if (!audio.value) {
      const el = new Audio()
      el.preload = 'auto'
      el.setAttribute('playsinline', '')
      audio.value = el
    }
    return audio.value
  }

  function reset() {
    const el = ensure()
    el.muted = false
    el.volume = 1            // or the user's stored level
    el.currentTime = 0
    speaking = false
    clearTimeout(watchdog)
  }

  async function applySink(sinkId?: string) {
    const el = ensure()
    if (!sinkId || !('setSinkId' in el)) return
    try {
      await (el as any).setSinkId(sinkId)
    } catch (e: any) {
      // device gone: fall back to default, warn once
      await (el as any).setSinkId('').catch(() => {})
      lastError.value = 'output-device-lost'
      onError?.('El dispositivo de salida cambió; usando el altavoz por defecto.')
    }
  }

  async function playUrl(url: string, sinkId?: string) {
    reset()
    pending = url
    const el = ensure()
    await applySink(sinkId)
    el.src = url
    try {
      await el.play()
      pending = null
      state.value = 'playing'
      armWatchdog()
    } catch (e: any) {
      const name = e?.name
      if (name === 'AbortError') {
        // interruption: normal, keep the queue free
        state.value = 'idle'
      } else if (name === 'NotAllowedError') {
        state.value = 'needs-gesture'
        onError?.('Toca para activar el audio.')
      } else {
        state.value = 'error'
        lastError.value = `${name}: ${e?.message ?? ''}`
        onError?.('No se pudo reproducir el audio del asistente.')
      }
    } finally {
      speaking = false   // never leave the flag stuck
    }
  }

  /** call from the click of the "tap to enable audio" button */
  async function resumeFromGesture() {
    if (!pending) return
    const el = ensure()
    try {
      await el.play()
      pending = null
      state.value = 'playing'
      armWatchdog()
    } catch {
      state.value = 'error'
    }
  }

  function armWatchdog() {
    clearTimeout(watchdog)
    const el = ensure()
    const start = el.currentTime
    watchdog = window.setTimeout(() => {
      if (state.value === 'playing' && el.currentTime === start) {
        el.pause()
        const url = pending
        if (url) playUrl(url)
      }
    }, 1500)
  }

  const onDeviceChange = () => { void applySink(/* stored sinkId */ undefined) }
  navigator.mediaDevices?.addEventListener?.('devicechange', onDeviceChange)

  onBeforeUnmount(() => {
    navigator.mediaDevices?.removeEventListener?.('devicechange', onDeviceChange)
    clearTimeout(watchdog)
    const el = audio.value
    if (el) { el.pause(); el.removeAttribute('src'); el.load() }
    audio.value = null
  })

  return { state, lastError, playUrl, resumeFromGesture }
}
```

Notes:
- `speaking` **must** be reset in `finally`, that is the single line that fixes "mute for the rest
  of the call".
- `audio` is `shallowRef` on purpose: never let Vue proxy the media element.
- If the backend already streams PCM/WebAudio, keep the same contract but replace the `play()`
  call with `await ctx.resume()` + `BufferSource`, still with the `try/finally`.
- UI: bind the speaker icon to `state` (`needs-gesture` → show a "tap to enable audio" pill;
  `error` → show the `lastError` text in the status line).

## Acceptance criteria
1. 20 consecutive turns keep audible output.
2. Interrupting the assistant mid-sentence and asking again: the next answer is audible.
3. Unplugging the output device between turns does not mute the rest of the call.
4. Blocking autoplay (fresh page load, no gesture) shows a clear "tap to enable audio" affordance
   instead of silence.
5. No unbounded growth of `<audio>` elements: `document.querySelectorAll('audio').length` is stable
   across the whole call.

## Notes for the implementer
- Locate the voice call component and its TTS player first (`<audio`, `play()`, `setSinkId`,
  `AudioContext` in `client/src/**`), then patch that single place; do not duplicate the fix in the
  mobile view.
- Keep the mute button state and the player state in one store flag so the UI can never claim
  "unmuted" while the element is muted.