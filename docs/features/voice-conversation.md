# Voice conversation mode

Voice conversation mode turns a chat with codx-junior into a live call. The
default spoken path is **fluent conversation**: a fast, profile-aware answer
that is streamed and spoken while it is generated, and that stops the moment the
user talks over it. The transcript is **not** a separate recording session —
every utterance and every answer is a regular chat message, so the conversation
can be read, searched, resumed and exported like any other chat.

The normal task agent is intentionally not used for every spoken turn: context
gathering, tools and long reports are the right behaviour for a task and the
wrong behaviour for a phone call. The fluent path answers like a person (one
idea, a few sentences), and the chat itself keeps the complete record for a
follow-up task or a typed instruction.

The same call overlay is also the [codx-junior assistant](/features/voice-assistant):
the top-bar microphone opens a dedicated per-project assistant chat whose turns
carry a curated workspace/task/settings toolset, so you can manage the workspace
by voice. This page describes the speech/turn mechanics; the assistant page
describes the tools and safety rules.

## Fluent conversation mode

### What "fluent" means here (and what guarantees it)

Fluency is not a feeling to be hoped for: every property below is enforced by a
named module and covered by a test that fails when it regresses.

| Property | Guarantee | Enforced in | Proven by |
| --- | --- | --- | --- |
| No hole between two sentences | Sentences are queued in the player, never one awaited at a time; the engine is not cancelled between them | `client/src/utils/voice/player.js` (`enqueue`, `pump`) | `client/tests/voicePlayerQueue.test.mjs` — *two sentences play back to back without cancelling the engine* |
| No hole inside a sentence | Every chunk of one sentence is handed to the engine in a single burst, so the engine's own queue plays them gaplessly | `player.js` (`playBrowser`) | same file — *the chunks of one sentence are played without a hole between them* |
| A server voice never stalls the answer | The synthesis of the next sentence is requested while the current one is playing (at most one ahead) | `player.js` (`prefetch`) | same file — *server audio is prefetched one sentence ahead* |
| The user can always cut in | `stop()` cancels the engine once, resolves the unplayed sentences as `played: false`, and the store reports only what was really heard | `player.js` (`stop`), `client/src/store/voice.js` (`interruptTurn`) | same file — *a barge-in cancels once and reports what was never heard* |
| The turn ends quickly | Adaptive end of speech: `noiseFloor` is learned per room, the silence window scales with SNR between 450 and 1400 ms | `capture.js` (`createEndpointDetector`) | `client/tests/voiceAdaptiveEndpoint.test.mjs` |
| The user can always cut in, whatever the browser transcribes | Interruption no longer depends on the recognizer: the **gated** microphone level hands the turn over when a voice stays above the room floor for 500 ms. A recognizer mostly transcribes the assistant itself while TTS plays, so relying on it made the answer impossible to cut | `ducking.js` (`createNoiseGate`, `shouldInterruptFromLevel`), `store/voice.js` (`startBargeMonitor`) | `client/tests/voiceNoiseGate.test.mjs`, `client/tests/voiceDucking.test.mjs` |
| The volume is constant | Background noise never attenuates the answer: the ducker holds `1.0` and only tracks that the room is noisy, so the assistant is heard at the same level from the first sentence to the last | `ducking.js` (`createNoiseDucker`), `store/voice.js` (`ensurePlayer`) | `client/tests/voiceDucking.test.mjs` — *the assistant always speaks at full volume* |
| Noise never opens a turn | The gate closes the microphone path below the learned floor (fan, air conditioning, keyboard) and opens in ~200 ms for a real voice; it stays open between syllables | `ducking.js` (`createNoiseGate`) | `client/tests/voiceNoiseGate.test.mjs` |
| Muting the microphone never touches the assistant | A mute press is a **microphone** action: `speak` never depends on `muted`, and the capture pauses with a gentle `stop()` — never `abort()`, which tears the shared audio session down and cuts the voice mid-sentence on several engines. The icon shows the state; the answer keeps streaming, captioning and playing | `mute.js` (`callAudioPolicy`, `mutePlan`), `capture.js` (`pause` → `stopRecognition`) | `client/tests/voiceMute.test.mjs`, `client/tests/voiceMuteCapture.test.mjs` — *a mute press stops the recognizer gently, so the assistant keeps speaking* |
| A short answer closes the turn too | "sí" / "no" / "vale" do not wait a second silence window: the detected endpoint is remembered and the turn closes on the first frame past the minimum | `capture.js` (`handleLevel`, `endpointPending`) | `client/tests/voiceMuteCapture.test.mjs` + the adaptive endpoint cases |
| The assistant starts talking mid-generation | The first complete sentence is spoken while the model is still writing (80 ms persister flush, first-sentence mark) | `api/codx/junior/voice/conversation.py` | `api/tests/voice/test_latency.py` |
| The next turn never starts late | Every stage is measured — `stt`, `llm_first_token`, `llm_first_sentence`, `generation`, `e2e`, plus the browser's `tts_ttfa` and `playback` | `voice/latency.py`, `client/src/utils/voice/turnTiming.js` | `api/tests/voice/test_latency.py`, `client/tests/voiceTurnTiming.test.mjs` |

What is **not** warranted by the code alone: the acoustic end of a real room.
Echo cancellation depends on the browser (`echoCancellation: true` is requested in
`capture.js`) and the server speech backends must be installed (see
`pip install "./api[voice]"`). Check the live deployment before a call:
`curl -s localhost:19981/api/voice/capabilities | jq '.transcription, .synthesis, .vad'`.

A spoken turn is generated by a tool-enabled assistant completion with:

- the **active profile** as the role (`software_developer`, `analyst`, …),
- a bilingual **conversation overlay** that controls format, language and
  turn-taking (English and Spanish today; more languages only need a rule
  block),
- a **short memory** of the last turns, clipped so a wall of task history cannot
  turn the answer into a summary,
- a token budget (`CODX_JUNIOR_CONVERSATION_MAX_TOKENS`, default 700) and a
  six-sentence safety cap on playback.

What makes it feel like two humans:

| Behaviour | How it works |
| --- | --- |
| **Answer starts before it is finished** | The assistant message is persisted with `done=false`, streamed through the normal `message-event` socket event and spoken sentence by sentence as it arrives. The call never waits for the whole answer. |
| **The user can talk over the assistant** | Barge-in stops the player immediately, cancels the in-flight generation (server-side token + a cross-worker flag file) and marks the partial message with `meta_data.voice_interruption`. The chat shows an **interrupted** badge. |
| **The user can talk while the model is thinking** | The microphone stays open while the status is *thinking*. A new final transcript cancels that thought and starts the new turn. |
| **The profile rethinks instead of repeating** | The next prompt includes the interrupted assistant turn with a marker such as `[interrupted by the user after: "…"]`; the overlay tells the profile to acknowledge briefly, reconsider and follow the new direction. "Continue" resumes only when the user asks for it. |
| **The answer stays rememberable** | The profile is told to give one useful point per turn, ask one question and stop. A run-on answer is clipped at a sentence boundary by the player and the token budget stops the model earlier. |
| **The role is preserved** | The profile instructions are composed verbatim; the conversation overlay is appended last, so a developer stays a developer but speaks in a call format. |
| **Everything is in the chat** | User and assistant messages are ordinary `Message` rows on the same chat, with `meta_data.voice = { session_id, language, mode: "conversation", profile }`. Nothing is duplicated in a recording store. |

The mode is language-aware: the call setup resolves the user's *Assistant
language*, the overlay instructs the model to answer in that language, and the
speech recognizer/synthesizer use the same locale. The setup panel also lets the
user pick the profile the call speaks as; empty inherits the chat's profile.

### How a turn flows

```text
final transcript
  -> persist user message (normal chat API)
  -> POST /api/voice/sessions/{id}/reply
       -> create assistant message (done=false)
       -> assistant completion with curated tools, max 700 tokens
       -> stream chunks -> ChatManager.update_message -> message-event
  -> client speaks complete sentences while the stream grows
  -> user speaks over?  -> POST /api/voice/sessions/{id}/interrupt
       -> cancel generation, mark partial message, next prompt sees it
  -> answer done -> speak tail -> status "Your turn"
```

A task is still one typed message away: the chat keeps the full transcript and
the normal composer/agent remains available for work that needs tools.

The framework review behind these decisions (Pipecat, LiveKit Agents,
RealtimeVoiceChat, Moshi, Vocode, OpenAI Realtime/Gemini Live) and the latency
budget are in [Fluent voice conversation: framework review and
design](/design/fluent-voice-conversation).

## Starting a call

There are three entry points, all leading to the same call panel:

| Action | Where |
| --- | --- |
| **Call this chat** | Phone button in the chat header, or *Voice call* in the composer ⋯ menu — the call starts immediately |
| **New conversation** | *New conversation* in the call setup panel (creates a new chat) |
| **Continue a call** | *Voice calls…* in the composer ⋯ menu, or the home-screen button, opens the setup with the *Recent calls* list |

When a call starts, the call panel is shown, the chat is opened next to it and a
short notice is added to the transcript. The call can be minimized to a floating
pill and keeps running while you navigate to another chat or panel.

### Language

The call speaks and listens in the codx user's **Assistant language**:

- an explicit setting (`es`, `pt`, `ja`, …) wins and is mapped to a speech
  locale (`es` + a Spanish browser → `es-MX`, otherwise `es-ES`);
- `Automatic` (or no value) uses the browser language;
- the setup panel can override it for the current call.

Admins can set the same field in **Global Settings → Users** (the user's
*Assistant language* select), and users can change it in **Account settings**.
The value is stored on the `CodxUser` profile, so it follows the account across
browsers.

Fluent conversation ships tuned rule blocks for **English** and **Spanish**.
Other locales reuse the English rules with an explicit *“answer in &lt;language&gt;”*
instruction, so adding a fully tuned language only needs a new rule block in
`api/codx/junior/voice/conversation.py`.

## The call panel

- **Orb + status**: listening, transcribing, thinking, speaking, switching or
  needs attention. The orb **pulses** when the user's words are detected and
  while the assistant speaks; with the microphone muted it keeps showing the
  assistant working, because mute only affects the user's mic.
- **Live captions**: the last messages of the call plus the current interim
  transcript.
- **Microphone**: mute/unmute without ending the call. Mute is a
  **microphone-only** action: it stops the capture, the barge-in monitors and the
  turns that come from voice. The assistant keeps working — it keeps thinking,
  it answers the typed instructions and it keeps speaking its answer — because
  its own audio output is not the user's microphone.
- **Captions**: hide/show the transcript in the call panel (the chat always has
  it).
- **Language**: the language icon in the call controls switches the language of
  the running call (microphone recognition and spoken answers) and persists it
  on the session, so a resumed call keeps the new language.
- **Repeat / stop**: replay the last answer or stop the current playback.
  Stopping a live answer cancels the generation and marks the partial message,
  so the conversation continues from what was actually said.
- **Stop the assistant**: say *“stop”* (also *“be quiet”*, *“silencio”*,
  *“para”*) or simply start talking over the answer (barge-in). There is no
  Stop button: the microphone is the way to interrupt, so the call screen keeps
  only *Finish* (dump the call into the chat) and *End*.
  The live turn is cancelled and marked as interrupted, exactly like a
  barge-in, but the call stays open. *“Stop the call”* / *“hang up”* still ends
  it.
- **Barge-in**: if you start speaking while codx-junior is answering, playback
  stops immediately, the in-flight generation is cancelled and the mic listens
  again. The partial answer stays in the chat with an **interrupted** badge and
  the next turn receives it as context, so the profile rethinks instead of
  repeating. Only the user's speech triggers it: the assistant's own words
  picked up by the microphone are filtered out.
- **Interrupt while thinking**: the microphone stays open while the answer is
  being generated. Starting to talk cancels that thought and starts the new
  turn.
- **Spoken progress**: while a *task* turn is running tools, it says a short
  phrase every few seconds (e.g. *“Checking the project files.”*). The bullhorn
  button in the call controls turns this feedback on/off; it is on by default
  and deliberately sparse (first phrase after ~5s, at most 5 per turn). Fluent
  conversation turns are fast enough not to need it.
- **Switch conversation**: pick another chat, or say *"switch to the payments
  task"*.
- **End**: ends the call and stores a final notice in the chat.
- **Type instead**: every call has a text input. It is the fallback when the
  browser has no microphone/SpeechRecognition, and it is useful in noisy places.

## Switching the conversation

A running call can move to another chat in two ways:

1. **The user asks for it** — the panel has a chat picker, and the deterministic
   voice commands *"switch to &lt;chat&gt;"*, *"change the conversation to
   &lt;chat&gt;"*, *"go back to &lt;chat&gt;"* (English) and *"cambia la
   conversación a &lt;chat&gt;"* (Spanish) are recognised before the message
   reaches the model. If the name is ambiguous, codx-junior asks for the full
   name instead of guessing.
2. **The assistant asks for it** — when the turn is handled by the task agent
   (for example a typed request), the `voice_switch_chat` tool records a pending
   switch on the call. The client applies it as soon as the answer that
   requested it has been spoken, so the answer stays in the chat where the user
   asked and the call then continues in the destination.

Either way both chats are informed:

- the destination gets *"Voice conversation switched here from …"*,
- the previous chat gets *"Voice conversation moved to …"*,
- the call panel and the chat header follow the move.

## How the transcript is stored

- Spoken user messages are normal `Message` rows with
  `meta_data.voice = { session_id, language, mode, source: 'voice' }`; the chat
  renders a small **voice** badge next to them.
- Assistant answers are normal streamed messages. Nothing is duplicated.
- A spoken turn that the user talked over carries
  `meta_data.voice_interruption = { reason, spoken_chars, spoken_text, at }`.
  The transcript shows the partial answer with an **interrupted** badge and the
  next prompt uses that marker.
- Call state (current chat, switched-chat trail, turn counters, pending switch)
  lives in the generated data plane, `<codx_path>/voice/sessions.json` by
  default (it moves with `CODX_JUNIOR_CODX_DATA_PATH` and is git-ignored), and
  is mirrored into `Chat.meta_data.voice_session`, so the chat knows the call is
  active.
- The call UI is global (`VoiceCallOverlay`), because a call may outlive the
  panel/route where it started.

## Speech engines

The default is entirely client-side and needs no configuration:

- **Input**: the browser `SpeechRecognition` API when available.
- **Output**: the browser `SpeechSynthesis` API.

When the browser cannot do one of them, codx-junior degrades gracefully:

| Situation | Behaviour |
| --- | --- |
| No SpeechRecognition, server transcription configured | records one utterance at a time (MediaRecorder + silence detection) and posts it to `POST /api/voice/transcribe` |
| No microphone or no transcription backend | the call still works as a text + voice-output conversation |
| No SpeechSynthesis and no server TTS | answers stay in the chat (captions) |
| Server TTS fails mid-call | the player falls back to the browser voice |

### Optional server backends

**Text-to-speech** (OpenAI-compatible `/audio/speech`):

```bash
CODX_JUNIOR_TTS_BASE_URL=https://api.openai.com/v1
CODX_JUNIOR_TTS_API_KEY=sk-...
CODX_JUNIOR_TTS_MODEL=tts-1
CODX_JUNIOR_TTS_VOICE=alloy
CODX_JUNIOR_TTS_FORMAT=mp3
```

`GET /api/voice/capabilities` reports what is available; the client only tries
the server voice when it says so and always falls back to the browser.

**Speech-to-text** (`faster-whisper`): install the optional dependency
(`pip install faster-whisper`) and, optionally, tune:

```bash
CODX_JUNIOR_WHISPER_MODEL=small
CODX_JUNIOR_WHISPER_DEVICE=cpu
CODX_JUNIOR_WHISPER_COMPUTE_TYPE=float32
```

The model is loaded lazily on the first transcription and cached. Without it,
`POST /api/voice/transcribe` answers `503` with a reason instead of failing the
call.

### Conversation budget

The fluency settings are deliberately small and can be tuned per deployment:

```bash
# Completion budget of one spoken turn (default 700 tokens).
CODX_JUNIOR_CONVERSATION_MAX_TOKENS=700
```

The overlay, history limits (`MAX_HISTORY_*`) and playback cap
(`createSpeechStream`, six sentences / 720 characters by default) live in
`api/codx/junior/voice/conversation.py` and
`client/src/utils/voice/streamingSpeech.js`.

## API

All routes are under `/api/voice`:

| Route | Purpose |
| --- | --- |
| `GET /capabilities` | server speech backends, provider list and reasons |
| `GET /sessions` | recent calls (`status`, `chat_id`, `limit`) |
| `POST /sessions` | start/continue/resume a call (`chat_id`, optional `session_id`) |
| `GET /sessions/{id}` | session + current chat |
| `POST /sessions/{id}/switch` | move the call (`chat_id`, `reason`, `announce`) |
| `POST /sessions/{id}/language` | change the call language (`language`) |
| `POST /sessions/{id}/end` | end the call (`reason`, `announce`) |
| `POST /sessions/{id}/turns` | record the chat message ids of one turn |
| `POST /sessions/{id}/reply` | fluent conversation: one short, profile-aware, interruptible answer |
| `POST /sessions/{id}/interrupt` | stop the live answer and mark the partial message (`message_id`, `spoken_text`, `spoken_chars`, `reason`) |
| `POST /transcribe` | audio clip → text (optional local backend) |
| `POST /speech` | text → audio (optional provider; `503` when absent) |
| `GET /metrics` | measured turn latency, p50/p95 per stage |
| `POST /vad` | speech segments and silence of a clip (no transcription) |
| `POST /sessions/{id}/latency` | the browser-measured numbers of one turn |

`/reply` runs the voice assistant turn: a minimal-system completion with the
curated workspace/settings/UI toolset described in
[codx-junior assistant](/features/voice-assistant). It persists/streams the
answer through the normal chat message pipeline. The full task agent is still
available through the normal composer; it is not started by a spoken turn unless
the assistant explicitly starts a task. `GET /capabilities` also returns the
`conversation` block (mode, languages, token budget, streaming/interruptible
flags).

## Measuring a turn

Every spoken turn is timed, because a voice agent that cannot be measured cannot
be improved. Two halves meet in one record:

- **server** (`codx/junior/voice/latency.py`): `stt_ms`, `llm_first_token_ms`,
  `llm_first_sentence_ms`, `generation_ms`, `e2e_ms`; stored on the assistant
  message under `meta_data.conversation.latency` and returned by
  `POST /sessions/{id}/reply`;
- **browser** (`client/src/utils/voice/turnTiming.js`): only the client knows
  when the user stopped talking and when the first audio frame was *heard*, so
  after the answer drains it posts `e2e_ms`, `tts_ttfa_ms` and `playback_ms` to
  `POST /sessions/{id}/latency`.

Read the aggregate at any time:

```bash
curl -s http://<host>:19981/api/voice/metrics -H "authorization: Bearer $TOKEN" \
  -H 'x-codx-path: /home/codx-junior-projects/<project>' | jq .metrics
# p50/p95 per stage over the last 200 turns, server and client records merged
```

The same router exposes the VAD on its own, so a clip can be checked without
transcribing it: `POST /api/voice/vad` returns the speech segments and how much
silence the recording carries (`speech_ms`, `trimmed_ms`). The capture engine
already ends the turn adaptively (`client/src/utils/voice/capture.js`): the
silence window shrinks to ~450 ms in a quiet room instead of the old fixed
1.4 s.

### Verifying the stack from a shell

`dev/voice-smoke.sh` walks the same three hops an external engine uses —
credential → single-use ticket → socket — and drives the server VAD with a
generated tone, with no LLM and no speech backend involved:

```bash
CODX_TOKEN=cxj_pat_... ./dev/voice-smoke.sh
# 1. GET /api/v1/realtime/config      available=true
# 2. GET /api/chats                   chat to attach the call to
# 3. POST /api/v1/realtime/session    single-use ticket
# 4. WS /api/v1/realtime?ticket=…     session.created, then 2/2 VAD events
```

With an external `--stt openai` engine (Hugging Face `speech-to-speech`) this is
the fastest way to tell a broken credential from a broken adapter. Server-side
transcription needs the optional extra — `pip install "./api[voice]"`
(`faster-whisper`) — which the released image installs.

## OpenAI compatible endpoints

Anything that speaks the OpenAI audio API — the OpenAI SDK, an external realtime
engine, a Hugging Face `speech-to-speech` deployment — can use this installation
as its speech backend. Point its base URL at `http://<host>/api/v1`:

| Route | Purpose |
| --- | --- |
| `POST /api/v1/audio/transcriptions` | clip → text (`json`, `text`, `verbose_json`); the server VAD trims leading/trailing silence first |
| `POST /api/v1/audio/speech` | text → audio (`mp3`, `wav`, `pcm`, …); `503` when no TTS provider is configured |
| `GET /api/v1/audio/models` | the models this deployment can actually serve |
| `GET /api/v1/realtime/config` | what the realtime socket speaks (events, formats, defaults) |
| `POST /api/v1/realtime/session` | authenticated: one single-use ticket for the socket (`chat_id` or `voice_session_id`) |
| `WS /api/v1/realtime?ticket=…` | the OpenAI Realtime protocol |

`POST /api/v1/realtime/session` returns `websocket_path`; open it immediately,
the ticket is single use and expires in `expires_in` seconds (`401` when the
caller is not authenticated, handshake `403` for an unknown, expired or reused
ticket). Audio is `pcm16` mono at 24 kHz in both directions, turns are cut by the
server VAD and barge-in cancels the answer being spoken. `CODX_JUNIOR_VOICE_REALTIME=0`
disables the socket, `CODX_JUNIOR_VOICE_SERVER_VAD=0` disables the silence
trimming; `GET /api/voice/capabilities` reports both under `realtime` and `vad`.

### Authenticating the audio routes

`/api/v1/audio/*` take a credential in `Authorization: Bearer <key>` (or
`x-api-key`):

- a personal access token (`cxj_pat_…`, scope `chat:write`) is validated by the
  platform, so a token created in the UI works from any machine;
- a shared key configured in `CODX_JUNIOR_VOICE_API_KEY` is compared in constant
  time — this is what an external engine's `--api-key` should carry;
- with nothing configured the routes stay as open as the rest of `/api` and the
  deployment's proxy is the only gate. `GET /api/v1/audio/models` reports the
  active mode under `auth.mode` (`pat` / `api_key` / `open`), so the setting is
  never a guess.

A missing or wrong key answers `401` in the OpenAI error envelope
(`code: invalid_api_key`).

External engine example:

```bash
OPENAI_BASE_URL=http://<host>/api/v1 \
  python -m speech_to_speech --stt openai --tts openai
```

## Assistant tool

`voice_switch_chat(chat, reason)` is available to the model during a **task
agent** turn. Fluent conversation turns run without tools, so a spoken switch
there uses the deterministic voice commands described above. The tool only acts
when there is an **active voice call** for the current chat:

- resolves the destination by id, exact name or distinctive name fragment,
- rejects ambiguous matches with the candidate list,
- records `pending_switch` on the session and confirms the destination in the
  answer.

Outside a voice call it explains how to start one and does nothing.

## Limitations

- Browser `SpeechRecognition` availability depends on the browser; Chrome/Edge
  are the best supported. Firefox/Safari rely on the optional server
  transcription backend.
- The microphone stays open while codx-junior speaks, so barge-in keeps working:
  the assistant's own audio is filtered out of the transcript instead of the
  microphone being paused.
- The voice assistant can manage projects, tasks and settings, but it does not
  edit code or run arbitrary tools. Code work is sent as a normal message/task
  (the transcript is already there); starting a task moves the work to the
  project agent in the background.
- Interruption is cross-worker best effort: the local cancellation token stops
  the stream immediately in the process that owns it; a small flag file in
  `<codx_path>/voice/interrupts/` lets a turn running in another API worker
  notice the interruption at its next chunk.
- A call can only switch between chats that are visible/loadable in the active
  project; the panel and the tool use the project's chat catalogue.

## Related

- [Voice stack evaluation](/product/voice-stack-evaluation) — why the engines are
  what they are (Hugging Face `speech-to-speech` vs. this stack) and which of its
  mechanisms we chose to port.
