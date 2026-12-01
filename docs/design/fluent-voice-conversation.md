# Fluent voice conversation: framework review and design

Status: implemented (0.0.1) — fast profile conversation, streaming speech,
barge-in, thinking interruption and interruption-aware memory.

## The problem

The old voice call routed every spoken sentence through the full task agent:
prompt gathering, knowledge search, tool loops and a complete work report. It was
slow, verbose and impossible to interrupt in a useful way. Stopping the audio
did not stop the model, and the next answer had no idea it had been cut off, so
it repeated the same monologue.

The product goal is narrower and harder: **two humans talking**. The profile
must answer quickly, speak while it is still thinking, yield when the user
starts talking, remember that it was interrupted, and continue from there — in
English and Spanish, with more languages later.

## What the open-source projects get right

The comparison below is about **fit with codx-junior** (FastAPI + Socket.IO +
chat/profile persistence + a user-selected OpenAI-compatible model), not about
which project has the best benchmark.

| Project | What it is | Strengths | Costs for codx-junior | Verdict |
| --- | --- | --- | --- | --- |
| [Pipecat](https://github.com/pipecat-ai/pipecat) | Python framework for real-time voice/multimodal pipelines (Apache-2.0) | The cleanest model of the problem: transport → VAD → STT → LLM → TTS processors, interruption frames, turn strategies, FastAPI WebSocket transport, and ~40 STT/LLM/TTS providers. Also supports OpenAI Realtime, Gemini Live and Ultravox as speech-to-speech services. | A second pipeline/runtime to own; its processors do not know about codx-junior profiles, chats or persistence. Adopting it wholesale would duplicate the message store or force a bridge. | **Best architectural reference and the likely next step** for server VAD/WebRTC/telephony. The current implementation borrows its interruption and sentence-streaming ideas without adding the dependency. |
| [LiveKit Agents](https://github.com/livekit/agents) | Agent framework on top of the LiveKit WebRTC SFU (Apache-2.0) | Best-in-class real-time media, semantic turn detection and adaptive interruption (distinguishes “mm-hmm” from a real barge-in), native SIP/telephony, strong client SDKs. | Requires running and operating a LiveKit server/SFU and moving the browser to WebRTC. Too much deployment change for a single-user local install whose audio already works through the browser. | Best at scale/telephony; **not the right first move** for the local product. The adaptive-interruption idea is worth adopting later. |
| [RealtimeVoiceChat](https://github.com/KoljaB/RealtimeVoiceChat) | MIT local voice chat (~500 ms) using RealtimeSTT/Whisper, Ollama and Kokoro | Excellent product ideas for naturalness: smart turn detection, interruptible playback, short spoken turns, local models. The README now states it is no longer actively maintained. | Unmaintained; Python/JS demo, not a framework; local model assumptions do not match codx-junior’s provider catalogue. | **Read it for behaviour**, do not depend on it. |
| [Moshi](https://github.com/kyutai-labs/moshi) | Full-duplex speech-text foundation model (~200 ms) | True simultaneous listening/speaking; the research direction for “two humans”. | Own model and GPU footprint, limited provider choice, weak fit for project tools/profiles and persisted chat semantics. | Research reference only. |
| [Vocode](https://github.com/vocode/vocode-core) | Voice agent framework (MIT) | Used to be a common starting point. | Dormant since late 2024; no reason to adopt it now. | Skip. |
| [TEN Agent](https://github.com/TEN-framework/ten-framework) | Real-time agent platform/framework | Realtime RTC, interruptions, many integrations. | Heavy platform; more than a local call needs; overlaps with codx-junior’s own orchestration. | Skip for this feature. |
| OpenAI Realtime / Gemini Live | Provider-native speech-to-speech | Lowest latency, native interruption and emotion. | Provider lock-in and a second conversation brain that does not know profiles, chat history or tools; transcripts still have to be reconciled with the chat. | Optional future “phone mode” behind the same service interface; not the default. |

### Why the current implementation is a lean Pipecat-style cascade

The winning pattern in all the good projects is the same:

1. **Detect speech, not silence** — a turn starts when the user actually talks.
2. **Stream every stage** — STT partials, LLM tokens, TTS sentences.
3. **Interruption is a first-class event** — stop playback, cancel generation,
   keep the partial answer, remember where it stopped.
4. **Short turns** — the model is instructed (and budgeted) to speak like a
   person, because the bottleneck is human memory, not model context.

codx-junior already has the hard parts: authenticated FastAPI, Socket.IO
message streaming, durable chat storage, profiles and an OpenAI-compatible model
catalogue. What was missing was a **fast conversational turn** and
**interruption semantics**. That is what this change adds, in-process:

- `api/codx/junior/voice/conversation.py` — plain-completion turn, bilingual
  overlay, clipped history, interruption flag files, cost/turn persistence.
- `POST /api/voice/sessions/{id}/reply` and `/interrupt`.
- `client/src/utils/voice/streamingSpeech.js` — sentence stream that never
  speaks the same sentence twice.
- `client/src/utils/voice/waitForReply.js` — watch the streamed message.
- `client/src/store/voice.js` — speak while streaming, cancel on barge-in,
  listen while thinking, mark interruption, restore “your turn”.

### The assistant layer

The voice assistant is the same conversation turn with two additions:

1. **A curated toolset.** A spoken assistant turn gets `assistant_workspace`
   (projects, tasks, screens, support), `codx_api` (boards/columns/profiles),
   `settings_read`/`settings_propose`/`settings_apply`, `ticket_query`,
   `web_search`/`fetch_webpage`, plus the global `ui_action`/`ui_state`. It does
   not get the 130-tool catalogue; the model spends the turn answering instead
   of choosing a tool.
2. **A minimal system prompt.** `SmolAgent` gained a `minimal_system` mode:
   tools and the tool loop stay, but the agent workflow/global prompt is not
   injected. The profile role + assistant duties + live workspace snapshot are
   the whole system prompt.

The workspace snapshot (projects, active task counts, recent tasks, current
screen) makes “how are the projects doing?” answerable without a tool round;
the tools handle anything fresh, cross-project or actionable.

Settings are the one place where a tool cannot act alone: `settings_propose`
stores a proposal and only an explicit “yes” lets the model call
`settings_apply(confirm=true)`. This is the voice equivalent of the settings
assistant’s Apply button.

Project switching is deliberately blocked while a call is active: the call is
attached to the current chat/project, and switching clears the chat store the
call depends on. Cross-project reads/writes still work; navigation waits for the
call to end.

### The turn contract

```text
user speaks
  -> final transcript persisted as a normal chat message
  -> /reply creates the assistant message (done=false) and starts the tool-enabled assistant completion
  -> chunks update the message -> message-event -> client speaks complete sentences
  -> barge-in: player stops, /interrupt cancels the completion, partial message is marked
  -> next /reply sees the interrupted turn and rethinks
  -> done: tail is spoken, status returns to "Your turn"
```

Persistence is deliberately boring: the same `ChatManager.add_message` /
`update_message` calls as any chat. The voice store only keeps call state. A
crash or a reconnect leaves a normal `done=false` message that the existing
recovery/stop machinery can close, and the transcript is always readable.

### Latency budget

| Stage | Target | Current |
| --- | --- | --- |
| End of user speech → final transcript | 300–600 ms | Browser `SpeechRecognition` final + 500 ms debounce; server `faster-whisper` is the fallback. |
| Final transcript → first token | 300–900 ms | Assistant completion with curated tools, profile + short history. |
| First token → first spoken sentence | 0–400 ms | Sentence boundary + browser TTS; server TTS adds one request per sentence. |
| Barge-in → silence | < 150 ms | Local player stop before the network interrupt call. |
| Barge-in → generation stopped | one chunk | In-process token; cross-worker flag file checked on every chunk. |

The remaining latency risks are the browser recognizer (network/echo) and server
TTS round trips. Both are isolated behind the client speech utilities, which is
where a Pipecat transport or a speech-to-speech provider can be plugged in
without touching the chat/profile model.

## What we deliberately did not do

- **No new voice framework dependency yet.** Pipecat is the right choice when we
  need server VAD, WebRTC or telephony; adding it now would duplicate the
  browser audio path and the chat store.
- **No speech-to-speech model as the default.** OpenAI Realtime/Gemini Live can
  be a later “phone mode”, but profiles, project knowledge and chat persistence
  would still need the same bridge.
- **No automatic task execution from a fluent turn.** A conversation answer must
  not silently start a coding run. The typed composer/task flow remains the way
  to ask for work; a spoken handoff is a planned addition.

## Next steps

1. Pipecat `FastAPIWebsocketTransport` + Silero VAD as an optional server-side
   audio path, keeping the current browser path as the zero-config default.
2. `pipecat` interruption/turn strategies for backchannels (“mm-hmm” should not
   stop the assistant).
3. Optional speech-to-speech provider (OpenAI Realtime / Gemini Live) behind
   `ConversationService`, with the same transcript and profile bridge.
4. Meeting creation by voice: invite profiles and open the Meet room from the
   assistant turn.
5. More language rule blocks (the overlay is data, not logic).
6. Richer UI automation (multi-step forms) once the screens declare more
   `[data-ui]` anchors.
