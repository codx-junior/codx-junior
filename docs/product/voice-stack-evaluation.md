# HF speech-to-speech evaluation — engine for the codx-junior voice assistant

**Status:** decision memo · **Date:** 2026-11-26
**Sources:** [huggingface/speech-to-speech](https://github.com/huggingface/speech-to-speech)
(v1.1.0, Apache-2.0; `README.md`, `pyproject.toml`, `docs/configuration.md`,
`docs/response-latency.md`, `docs/echo-cancellation.md`,
`src/speech_to_speech/{STT,LLM,TTS}/README.md`).
**Repo basis:** `api/codx/junior/voice/speech.py`, `api/codx/junior/api/voice.py`,
`api/codx/junior/voice/conversation.py`, `api/codx/junior/media/voice.py`,
`api/codx/junior/media/providers/`, `client/src/utils/voice/*`,
`client/src/store/voice.js`, `docs/features/voice-conversation.md`.

---

## Verdict

**Do not adopt speech-to-speech as the voice runtime. Port four mechanisms from it,
and expose ourselves as an OpenAI-compatible speech endpoint so it can be an
optional engine.**

speech-to-speech is an excellent *speech pipeline*: VAD → STT → LLM → TTS, all local,
with a smarter turn detector than ours and a standard wire protocol (OpenAI Realtime).
It is not a voice *assistant*: it has no project context, no profiles, no knowledge
base, no permissioned tools, no persistence and no governance. Every one of those is
what codx-junior actually sells, and it would all have to be rebuilt on top of it.

The two stacks also disagree about where the work happens. Ours is browser-first on
purpose: `SpeechRecognition` + `SpeechSynthesis` cost the server **zero** GPU and work
offline (`client/src/utils/voice/capture.js:1`, `player.js:1`). Theirs assumes a GPU
host running three models per call. Our install promise is a single container on a 4 GB
server.

What is genuinely better in theirs is *turn-taking* and *measurement*, and both are
cheap for us to take: server-side VAD + semantic end-of-turn instead of a mic-level
silence timer, real AEC instead of our single-word echo heuristic, stage latency
instrumentation, and the Realtime protocol as an interop surface.

---

## 1. What we run today

| Stage | Implementation | Where |
|---|---|---|
| Capture | `SpeechRecognition` (Chrome/Edge) with interim results; fallback `MediaRecorder` + `POST /api/voice/transcribe` | `client/src/utils/voice/capture.js:1`, `src/service/chat.js:301` |
| End of speech | Mic level: `SPEECH_LEVEL=16`, `SILENCE_MS=1400`, `MIN_UTTERANCE_MS=800`, `MAX_UTTERANCE_MS=30000` | `capture.js:24` |
| STT (server) | `faster-whisper`, lazy import, defaults `small` / `cpu` / `float32`, 25 MB cap | `api/codx/junior/voice/speech.py:56` |
| Turn | `POST /api/voice/sessions/{id}/reply` → profile + conversation overlay, streamed, `CODX_JUNIOR_CONVERSATION_MAX_TOKENS=700`, six-sentence playback cap | `api/codx/junior/voice/conversation.py`, `api/voice.py` |
| TTS | browser `SpeechSynthesis` by default; server `/api/voice/speech` via the media provider registry (`piper`, OpenAI-compatible `/v1/audio/speech`) | `client/src/utils/voice/player.js:1`, `media/voice.py:49`, `media/providers/` |
| Barge-in | Player `stop()`, server cancel token + cross-worker flag file, `meta_data.voice_interruption` on the partial message | `docs/features/voice-conversation.md` |
| Echo handling | Heuristic in `bargeIn.js:108`: a one-word interim that belongs to the answer being spoken is treated as speaker echo | `client/src/utils/voice/bargeIn.js` |
| Latency | **not measured** — there is no per-stage timing anywhere in a turn | — |

## 2. What speech-to-speech is

- **Pipeline:** Silero VAD → Parakeet TDT (0.6B) → Qwen3.5-4B → Qwen3-TTS. Every stage
  is swappable (`--stt`, `--llm_backend`, `--tts`); YAML pipelines with named blocks and
  `num_pipelines` instances.
- **Protocol:** the server speaks the **OpenAI Realtime protocol** over WebSocket and
  (optional `aiortc`) WebRTC. `speech-to-speech serve` exposes it; any client written
  for OpenAI's Realtime API can be pointed at it.
- **Turn detection:** VAD plus a semantic "smart turn" decision, with echo cancellation
  (`pywebrtc-audio`) so barge-in works on speakers, plus `interrupt_response`.
- **Measurement:** every finished response logs `stt`, `llm`, `llm_first_tts`,
  `tts_ttfa`, `e2e`, `vad_settle`, `vad_decision`; the same record travels in
  `response.metadata["speech_to_speech.turn_latency"]`. Their published example:
  `stt=0.18s llm=1.24s llm_first_tts=0.42s tts_ttfa=0.12s e2e=2.01s` on Apple Silicon.
- **Extras:** speaker diarization, visemes (STV) for lip-sync, per-turn language prompt,
  client-side `tool_module`, Python embedding (`build_configured_runtime`,
  `build_configured_server`).
- **Footprint:** `torch>=2.4` + `torchaudio` + `transformers>=5.18` + `onnxruntime` +
  model downloads; Python ≥3.11; CI covers Linux and Apple Silicon, **Windows is not
  covered**; the default Qwen3-TTS wheel targets CUDA 12.8 / Ubuntu 24.04. LLM on CPU is
  documented as "slow". Ballpark: ≈8 GB of weights for a 4B LLM in bf16 (≈2.5 GB in MLX
  4-bit), plus Parakeet 0.6B.
- **Maturity:** `Development Status :: 5 - Production/Stable`, shipped as the
  conversation backend of the Reachy Mini robots.

## 3. Where it is better than what we have

| # | Mechanism | Why it matters for us | Cost to port |
|---|---|---|---|
| 1 | **Server VAD + semantic turn detection** | Our end-of-turn is a fixed 1.4 s silence timer at a hard mic-level threshold (`capture.js:24`). It cuts people off in noise and adds dead air in quiet rooms. Silero VAD is a ~2 MB ONNX model; a semantic end-of-turn decision is one small completion | Medium — new `api/codx/junior/voice/turn.py`, wired into `/transcribe` as a streaming variant |
| 2 | **Real AEC for barge-in** | We filter echo with a heuristic that guesses from transcript text (`bargeIn.js:108`). On speakers this misfires both ways: it swallows real one-word answers and lets echo through | Medium — `webrtcvad`/AEC on the client, or accept their `pywebrtc-audio` approach server-side |
| 3 | **Stage latency instrumentation** | We cannot answer "why does the call feel slow?" today. Their contract (`stt`/`llm_first_tts`/`tts_ttfa`/`e2e` in response metadata) is a ready spec we can adopt verbatim | **Low** — instrumentation inside `/reply` + session payload |
| 4 | **OpenAI Realtime protocol on the wire** | Third-party Realtime clients (and HAL-style frontends) could talk to codx-junior voice without our Vue overlay; conversely we can consume any Realtime provider | Medium — an adapter that maps Realtime events onto our streaming reply + TTS |
| 5 | Diarization + visemes | Meeting transcription (`codx/junior/whisper/audio_manager.py`) and avatar lip-sync for the HAL prototype | High — separate work, not on the voice-assistant path |

## 4. Where it would cost us

| # | Cost | Detail |
|---|---|---|
| 1 | **Loses the product** | No profiles, no project knowledge/RAG, no permissioned tool registry, no CISO gate, no task cards, no chat persistence. A spoken turn in our stack *is* a `Message` row; in theirs it is an ephemeral response |
| 2 | **Hardware** | A GPU host running three models continuously. Our default call path needs no server GPU at all; the server STT is optional and CPU-friendly (`speech.py:56`) |
| 3 | **Install weight** | torch + transformers + onnxruntime ≈ multiple GB of image, vs our lazy optional import that never breaks a normal chat (`speech.py:12-25`). Our installer documents 4 GB RAM minimum |
| 4 | **Operational surface** | Second service, model downloads on first run, CUDA-version pinning, no Windows coverage, no packaging story that matches "one container, one port" |
| 5 | **Language coverage we already have** | Our calls are locale-driven with an English/Spanish overlay and per-profile voice (`media/voice.py`); Parakeet TDT covers 25 European languages and the Whisper handlers a fixed 12-language list, so Spanish is fine but the profile/voice model is not theirs to give |
| 6 | **Tool model mismatch** | Their tools live in a client `tool_module`; ours are server-side, permissioned and audited. Moving tools to a client module would be a security regression |

## 5. The cheap interop experiment (no commitment)

Our media registry already speaks OpenAI-compatible TTS (`media/providers/`), so the two
directions are worth keeping open. Concretely:

- **Theirs → ours (works today, partially):** their `--tts openai` speaks to an
  OpenAI-compatible `/v1/audio/speech`; our `/api/voice/speech` is the same shape but on a
  different path, so an adapter route is a one-file change.
- **Theirs → ours (STT):** their `--stt openai` expects `/v1/audio/transcriptions`; ours is
  `POST /api/voice/transcribe`. **Gap:** exposing `/v1/audio/transcriptions` +
  `/v1/audio/speech` with an API key would make codx-junior a drop-in speech provider for
  any OpenAI-compatible client — independent of whether we ever run their pipeline.
- **Ours → theirs:** `speech-to-speech serve --stt openai --tts openai` against our
  endpoints is the fastest way to feel their turn-taking on our audio, without their LLM.

## 6. What I would port, in order

1. **Turn latency record** in `/reply` and the session payload (`stt`, `llm_first_tts`,
   `tts_ttfa`, `e2e`). Smallest change, immediate product value, and it makes every later
   decision measurable.
2. **Server VAD** (`api/codx/junior/voice/turn.py`) behind a capability flag, so
   Firefox/Safari calls stop depending on the mic-level timer, and Chrome can keep its
   instant interims.
3. **AEC-backed barge-in**, retiring the transcript heuristic in `bargeIn.js:108`.
4. **OpenAI-compatible speech endpoints** (`/v1/audio/transcriptions`, `/v1/audio/speech`)
   as the public surface; keep `/api/voice/*` as the internal one.
5. **Realtime adapter** last — only if a real third-party client needs it.

## 7. Signals to revisit

Adopt their *runtime* only if all of these become true:

1. Voice becomes a primary interface for a customer segment, not a convenience.
2. Those customers run a GPU host and accept a second service in the install.
3. Our turn latency measurably dominates their ~2 s end-to-end example.
4. Realtime-protocol clients become the dominant integration request.

Until then, speech-to-speech is a **reference implementation** for turn-taking and
latency measurement, and an optional engine behind our provider registry — not a
dependency.

## 8. Open questions

- What is our real `e2e` today on DeepSeek/OpenAI-compatible providers vs their 2.01 s
  Apple Silicon example? Nothing is instrumented yet; measure before comparing.
- Does Silero VAD on CPU in the API worker fit the 4 GB install, or does it belong in the
  browser (ONNX/WASM) to keep the server thin?
- Do we want codx-junior to *be* an OpenAI-compatible speech provider (API-keyed, billed)
  as a product surface, or only as an internal bridge?
