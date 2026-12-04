# Project's Channel — architecture & build plan

> **Status:** design → M0 (spine)
> **Supersedes:** nothing. **Extends:** `design/task-to-video-channel.md` (models, TTS/video research, cost tables).
> **One line:** the Channel is the project's front door: the wiki *plus* episodes, shorts and a teacher you can talk to, all fed by one Multimedia AI manager running in the background process.

---

## 0. Locked decisions (product)

Two questions are settled. Everything below is shaped by them.

### D1 — Voice is a **profile** property, not a channel property

Every profile carries its own voice (`Profile.voice`). A video is therefore *cast*, not narrated: the `software_developer` sounds like the engineer, `ProjectManager` like the PM, `teacher` like the tutor, and a task card's messages inherit the voice of the profile that wrote them. The channel never invents a single generic narrator.

Consequences, and they are behavioural, not cosmetic:

1. **The profile editor needs real room.** `client/src/components/team-view/TeamMemberDrawer.vue` is a `max-w-[32rem]` side panel; a voice catalog + audition player + persona prompt + knowledge + tools do not fit. Profiles get a **dedicated full-page editor** (see §7.2) and the drawer keeps a shortcut to it.
2. **The voice is data on the profile file**, so it is versionable, inherited by child projects and reviewable in a diff — never a hidden environment variable.
3. **Re-voicing is cheap and explicit.** TTS cache keys include the voice id and speed, so changing a profile's voice invalidates only that profile's audio, not the rendered frames.

### D2 — Mobile first

`/channel` is designed at 360 px and widened for desktop, not the reverse. Shorts (9:16) are the primary format, the player is full-bleed, tabs sit in a thumb-reachable bottom bar, and Library/Learn must be readable on a phone. Desktop is the enlarged mobile layout.

Rationale: the strongest reason to turn tasks into video is "watch what happened while I was away" — that happens in a hand, not at a desk.

---

## 1. Why a channel and not a wiki

Today the wiki is a **generated VitePress site** (`api/codx/junior/wiki/site.py` + `wiki_template/`) with a debounced updater (`wiki/scheduler.py`) and an assistant endpoint (`POST /api/wiki/assistant`), rendered in-app by `client/src/components/wiki/WikiMarkdown.vue`.

It answers *"what is documented"*. It does not answer *"show me"*, *"why did it break"*, *"teach me this"*. Those are the three questions users actually arrive with.

The Channel keeps the wiki as the **canonical text layer** and adds three media layers on top of it:

| Layer | Answers | Produced by | Native format |
| --- | --- | --- | --- |
| **Library** (wiki, unchanged) | "what is documented" | existing `WikiManager` + scheduler | md / VitePress |
| **Episodes** | "show me / why it broke" | storyboard from a finished task or a tutorial request | 16:9 mp4 + chapters |
| **Shorts** | "what changed this week", mobile features | weekly diff digest | 9:16 mp4 ≤60 s |
| **Learn** | "teach me this" | `teacher` profile chat, scoped to the page/episode | chat + citations |

**Navigation change:** `Channel` becomes the top-level entry; `Wiki` moves inside it as the *Library* tab. Existing `/wiki/...` URLs keep working — the channel is a shell, not a rewrite.

> Rule: **text is the source of truth, video is a derived artifact.** Every episode stores the doc pages and task ids it was generated from. Delete the mp4, regenerate it. Never the other way round.

---

## 2. The two halves (this is the key split)

Most "AI video" features fail because generation and rendering are the same blocking step. Here they are separated:

**(a) Editorial path — AI, in a chat/task, on demand**
Turns evidence into an **Episode IR** (a JSON shot list). Runs as a normal task card on the `Project channel` board, with a profile, a budget and a human gate. Cost: LLM tokens only.

**(b) Deterministic path — Multimedia AI manager, in the background process**
Consumes an Episode IR and produces artifacts: voice, frames, cover, mp4, captions. **No LLM reasoning**, therefore retryable, cacheable, and free to re-run.

```
task card / request
      │  (LLM, editorial)
      ▼
Episode IR  ──▶ .codx/media/inbox/*.episode.json
      │  (no LLM, worker)
      ▼
MultimediaManager  ── S2 assets ─ S3 voice ─ S4 render ─ S5 publish
      │
      ▼
.codx/media/episodes/<id>/{master.mp4, captions.vtt, cover.png, ir.json, cost.json}
```

This is also why the manager is a **new background process** and not part of the orchestration worker: orchestration is LLM-bound and variable-latency; media is CPU/GPU-bound, minutes-long, and must survive restarts of chats.

---

## 3. Multimedia AI manager

### 3.1 Package layout (new code)

```
api/codx/junior/media/
├── __init__.py
├── model.py            # MediaJob, MediaAsset, RenderSpec, EpisodeIR, VoiceProfile, ProviderInfo
├── manager.py          # MultimediaManager: queue, leases, retries, budget, per-project single-flight
├── worker.py           # start_media_worker(stop_event) / stop_media_worker()
├── ir.py              # EpisodeIR validate/load/save + citation gate
├── voice.py           # voice catalog, resolve_voice(profile) + profile→voice precedence
├── store.py            # .codx/media/* layout, retention, asset URLs
├── redaction.py        # mandatory secret/PII scan before any artifact is rendered
└── providers/
    ├── base.py         # MediaProvider interface + registry
    ├── image_local.py  # ComfyUI HTTP (SDXL-Lightning / Flux.1-schnell)
    ├── image_external.py # wraps existing engine/image_engine.py
    ├── tts_local.py    # Kokoro-82M (CPU) / Chatterbox (GPU) / Piper
    ├── tts_external.py # gpt-4o-mini-tts, ElevenLabs
    ├── capture.py      # Playwright → Replay Stage frames (uses client components)
    ├── render.py       # ffmpeg (mandatory) + optional Remotion
    └── publish.py      # mp4 → episode page + Library cross-link; YouTube adapter (opt-in)
```

Mirrors the established folders (`engine/`, `wiki/`, `orchestration/`) and keeps every provider behind one interface so local→external is config, not a rewrite.

### 3.2 Provider interface (the important part)

```python
class MediaProvider(Protocol):
    name: str                      # "kokoro", "comfyui", "gpt-4o-mini-tts"
    capability: str                # image | tts | video | capture | render | publish
    locality: str                  # "local" | "external"
    def available(self) -> ProviderInfo: ...   # installed? reachable? model cached? error
    def estimate(self, spec) -> CostEstimate: ...  # {cxjcoins, seconds, vram_mb}
    def run(self, job, spec) -> list[MediaAsset]: ...
```

- **Local providers are the default**; an external provider only runs when the project settings name it explicitly.
- `available()` already gives the settings UI a provider matrix with health and "why it's greyed out".
- `estimate()` gives the budget gate *before* any work: a job that exceeds `media_budget_cxjcoins` is rejected with a reason, not half-rendered.

### 3.3 Local-first matrix (v1)

| Capability | Default local | Fallback local | External (opt-in) | Needs |
| --- | --- | --- | --- | --- |
| Cover / stills / B-roll | ComfyUI + SDXL-Lightning (4 steps) | Flux.1-schnell | existing `ImageEngine` (DALL·E / Gemini) | 6–8 GB VRAM, or CPU (slow) |
| Voice | Kokoro-82M onnx (CPU, Apache-2.0) | Piper | `gpt-4o-mini-tts`, ElevenLabs | none / 1 core |
| Voice cloning | Chatterbox (MIT) | — | ElevenLabs | 8 GB VRAM |
| Screen/replay frames | Playwright + `/replay/:id` virtual clock | static slide renderer | — | Chromium |
| Assembly / masters | `ffmpeg` | Remotion | — | CPU |
| Captions | Whisper (**already in repo**: `whisper/audio_manager.py` + `ffmpeg`) | IR text | — | CPU |
| Gen video clips | LTX-Video distilled (bumpers only) | Wan 2.2 5B | Runway/Kling | 12–16 GB VRAM |
| Publish | local episode page | — | YouTube `videos.insert` | OAuth |

**v1 ships with zero GPU requirement**: Chromium + ffmpeg + Kokoro-on-CPU + ComfyUI *optional*. A machine with no GPU still produces episodes with slide/replay footage and a synthetic voice.

### 3.4 Job lifecycle

```
queued → leased → running → (done | failed→retry | rejected(budget/redaction))
```
- **Lease** (`worker_id`, `heartbeat_at`, `attempts`) so a crash mid-render resumes instead of duplicating.
- **Per-project single-flight** for GPU capabilities (one image/video render per project at a time), N parallel for CPU capabilities.
- **Content-addressed cache**: `asset_key = sha256(provider + model + prompt + spec)` → changing one shot re-renders one shot. This is what makes iteration cheap.
- **Cost ledger**: every job writes `cost.json` (provider, seconds, vram, cxjcoins) rolled into the project's media budget — same accounting as `cost_info` on chats.

### 3.5 The citation gate

`ir.py` refuses an IR where a narration block has no `evidence` refs (task id, file:line, doc page, tool event id). Consequence: a sentence the model invented cannot reach the encoder. This is the single highest-value guard in the whole feature — it converts "AI slop risk" into a build error.

### 3.6 Voice resolution (D1)

`voice.py` owns the catalog and one function:

```python
resolve_voice(profile_name: str) -> VoiceProfile   # .source tells where it came from
```

Precedence, most specific first:

| # | Source | Field |
| --- | --- | --- |
| 1 | shot override | `EpisodeIR.shots[].voice` (a profile name or explicit voice id) |
| 2 | **the profile itself** | `Profile.voice` in `.codx/profiles/<Name>/<Name>.profile` |
| 3 | project default | `settings.media_voice` |
| 4 | system default | first local TTS voice installed |

The resolved `VoiceProfile` is stored **inside the IR** (`voice_snapshot`) so a render is reproducible: change the profile voice tomorrow and old episodes keep the audio they were published with. A `--revoice` job flag is the only way to cross that line.

`ProfileVoice` (new, `api/codx/junior/model/profile.py`):

```python
class ProfileVoice(BaseModel):
    enabled: bool = True
    provider: str = ""        # "" = inherit (kokoro | piper | gpt-4o-mini-tts | elevenlabs)
    voice_id: str = ""        # e.g. "af_bella"
    model: str = ""
    speed: float = 1.0
    style: str = ""           # free-form instruction / emotion for providers that support it
    language: str = ""
    reference_asset: str = "" # sha256 of a cloning sample; bytes live in .codx/media/assets, never in the profile json
```

Rules: a profile **without** `voice` loads as `None` and is written back unchanged (no mass rewrite of existing profile files); audio previews are content-addressed by `sha256(provider+model+voice_id+speed+text)` so auditioning a line twice costs nothing; with no TTS provider installed the preview endpoint answers `503` with a reason — it never fabricates audio.

---

## 4. The background process

Wired exactly like the existing services in `api/codx/junior/background.py` (lazy import inside `try/except` so media can never break the API):

```python
# in start_background_services(stop_event)
try:
    from codx.junior.media.worker import start_media_worker
    start_media_worker(stop_event=stop_event)
except Exception as ex:
    logger.exception("Failed to start the media worker: %s", ex)
```

plus the symmetric `stop_media_worker()` in `stop_background_services()`, and the `CODX_JUNIOR_API_BACKGROUND` gate that already exists.

Properties, modelled on `wiki/scheduler.py`:
- **Inbox watcher**: `.codx/media/inbox/*.episode.json` — an agent enqueues by *writing a file*, so no new chat tool is required to start (and jobs survive an agent that crashed after writing).
- **Separate thread pool** from `WikiUpdateScheduler` (`max_workers` split CPU/GPU) so a 12-minute render never delays a wiki update.
- **Restart-safe**: state in `.codx/media/jobs/*.json`, not in memory. `stop` drains, doesn't kill.
- **Status surface**: `GET /api/media/queue` → pending/running/failed with ETAs, so the UI can show "2 episodes rendering".

---

## 5. Storage & data model

```
<project>/.codx/media/
├── inbox/       <id>.episode.json          # editorial output, the hand-off point
├── jobs/        <id>.json                  # lifecycle + lease + cost
├── episodes/<id>/{ir.json,master.mp4,captions.vtt,cover.png,cost.json}
├── assets/<capability>/<sha256>.{png,wav,mp4}   # content-addressed cache
├── voices/<profile>.json                   # resolved voice snapshot per profile (no secrets, no sample bytes)
└── voices/samples/<sha256>.wav             # cloning/audition samples, content-addressed
```

`EpisodeIR` (short form):

```json
{
  "id": "...", "project": "...", "kind": "episode|short",
  "title": "...", "audience": "...", "duration_target_s": 360,
  "shots": [{
    "id": "s01", "duration_s": 18, "visual": {"type": "replay|slide|doc|image|title", "...": "..."},
    "narration": "…", "evidence": ["task:9727302c", "api/codx/junior/background.py:41"],
    "voice": "narrator", "captions": true
  }],
  "sources": {"tasks": [], "docs": [], "runs": []},
  "consent": {"public_safe": false, "redaction_scan": "pending"}
}
```

## 6. API surface (new router `api/codx/junior/api/media.py`)

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/api/media/providers` | provider matrix + health + estimates (settings UI) |
| GET | `/api/media/queue` | jobs by state, ETA, cost |
| POST | `/api/media/episodes` | enqueue from IR body or `inbox` path |
| GET | `/api/media/episodes` / `/{id}` | feed + detail (tracks, chapters, sources) |
| POST | `/api/media/episodes/{id}/cancel` \| `/retry` | lifecycle control |
| GET | `/api/media/assets/...` | serve masters/cover/captions (Range support) |
| POST | `/api/media/covers` | cover generation only (fast path, used by shorts) |
| GET | `/api/media/voices` | voice catalog (locality, language, installed?) |
| POST | `/api/media/voices/preview` | audition `{text, voice_id, speed}` → cached wav, or 503 with reason |
| GET/PUT | `/api/profiles/{name}/voice` | read/write `ProfileVoice` (D1) |

## 7. UI surface (mobile first — D2)

```
client/src/views/channel/
├── ChannelView.vue        # shell: bottom tab bar <md, side/tab nav ≥md
├── ChannelFeed.vue        # vertical feed: hero player, latest episode, shorts rail, doc updates
├── EpisodeView.vue        # full-bleed player, sticky mini-player, chapters sheet, transcript
├── ShortsRail.vue         # 9:16 snap-scroll rail (primary format on mobile)
└── LearnPanel.vue         # teacher chat scoped to this page/episode
client/src/service/channel.js
```

### 7.1 Mobile rules (non-negotiable)

| Rule | Why |
| --- | --- |
| Bottom tab bar (Home · Library · Episodes · Shorts · Learn) with `env(safe-area-inset-bottom)` | one-handed reach at 360 px |
| Every target ≥44×44 px, primary action in the lower third | thumbs, not cursors |
| Player full-bleed, `playsinline`, poster until play; mini-player keeps position while browsing Library | users leave the player constantly |
| Chapters and the wiki tree open as bottom sheets / drawers on mobile | no nested sidebars on a phone |
| Markdown tables scroll **inside** their container, never the page | the wiki was written for desktop |
| `prefers-reduced-motion` respected by the Replay Stage **and** the channel | the same code renders capture and UI |
| Nothing measured at 360×640 may scroll horizontally; verify at 360×640 and 390×844 | the acceptance test |

Desktop is the same tree at `md+`: tab bar becomes a horizontal nav, shorts rail gains width, episodes get a two-pane (player + transcript/chapters).

### 7.2 Profile editor — new full page (D1)

The 32rem drawer cannot host voice + persona + knowledge + tools. New route `/profiles/:name/edit`:

```
client/src/views/profile-editor/
├── ProfileEditorView.vue   # page shell, sticky save bar, sections
├── VoiceSection.vue        # catalog, audition player, speed/style, resolved-voice preview
└── (reuse) ContentEditorModal.vue · ProfileKnowledgeEditor.vue · ToolDetailsModal.vue
```

- Layout: single column + sticky save bar on mobile; two-column (nav + section) on `lg`.
- **Voice section** shows the *resolution preview* first ("this profile will sound like **Kokoro af_bella** — inherited from project"), then an optional override, a play button per voice, speed slider and a sample-text field. Play is disabled with the provider's reason when no engine is installed.
- `TeamMemberDrawer.vue` keeps working and gains a "Open full editor" link per tab; no existing behaviour is removed.

Reuse, don't rebuild: `components/wiki/WikiMarkdown.vue` for the Library tab, `components/wiki/WikiTree.vue` for navigation, the existing chat components for Learn. The Replay Stage (`/replay/:episodeId`) is a **capture-only** route consumed by Playwright — it is not part of the user-facing nav.

## 8. Learn (interactive teaching)

Extend the existing `POST /api/wiki/assistant` pattern rather than a new engine: add a `scope` (`wiki_page | episode:<id>`) so the `teacher` profile gets (a) the page markdown, or (b) the episode transcript + its cited evidence ids, and must answer with citations to page anchors or `mm:ss` timestamps. Chat history stays a normal task chat on the `Project channel` board → auditable, replayable, and itself convertible into a short.

## 9. Cost

Marginal cost is **GPU-minute-bound, not token-bound**:

| Artifact (local-only) | Machine cost | Notes |
| --- | --- | --- |
| 10-min episode (slides/replay + Kokoro) | ~6–15 CPU-min, $0 | no GPU |
| Cover 1024² (SDXL-Lightning 4 steps) | 3–8 s GPU (or 40–90 s CPU) | content-addressed, reused |
| 60 s short | 1–3 CPU-min | same assets as parent episode |
| Editorial LLM (IR for 10-min) | $0.05–0.20 equiv. | the only recurring AI spend |

External connectors are priced per provider in `design/task-to-video-channel.md`; they exist so a team *can* buy quality for a hero episode, never because the pipeline needs them.

## 10. Phases & acceptance criteria

**M0 — spine (this run)**
1. `media/` models + provider registry + store + budget/estimate gate; unit tests, no network.
2. `start_media_worker`/`stop_media_worker` wired into `background.py`; job persistence with leases/retries; `/api/media/queue|providers`.
3. Channel shell in the client (`/channel`) with Library tab reusing `WikiMarkdown`; `Wiki` nav entry becomes a tab; old routes still resolve.
4. Local image provider PoC: cover for a real episode id from a ComfyUI-or-CPU-stub provider, cached by hash, served via `/api/media/assets`.
   *Accept:* `pytest tests/test_media_*.py` green · queue survives restart · `/channel` renders Library · second cover render for the same spec costs 0 s.

**M0.5 — voice in profiles + mobile shell (decisions D1/D2)**
1. `ProfileVoice` + `Profile.voice` + `GET/PUT /api/profiles/{name}/voice`; existing profiles load and save unchanged; `voice.py` resolution order; preview endpoint returns 503 (not fake audio) without an engine.
2. Full-page profile editor with the Voice section; drawer keeps a shortcut.
3. Mobile-first pass on the channel shell: bottom tabs, 9:16 shorts rail, full-bleed player, bottom-sheet navigation.
   *Accept:* a profile can be given a voice and round-tripped via API · 360×640 shows no horizontal scroll · voice preview disabled-with-reason when no TTS provider is installed.

**M1 — first real episode**: IR tool + citation gate + Playwright capture + Kokoro TTS + ffmpeg master + captions for one finished task. *Accept:* ≤6 min mp4, every narration line has an evidence ref, master re-renders from cache in <30 s after a one-shot edit.

**M2 — editorial loop**: weekly shorts from git/diff + kanban activity; two human gates as cards (approve script / approve master) on the `Project channel` board.

**M3 — Learn + consent**: per-project publishing policy (default **never** for client work), redaction scan enforced pre-render, teacher scopes.

**M4 — external connectors**: YouTube publish adapter, optional ElevenLabs/avatar tier behind the same interface.

## 11. Risks

| Risk | Mitigation |
| --- | --- |
| Secret/PII leak into a master (task cards contain `.env`, tokens, client names) | `redaction.py` runs on IR + frames before render; `consent.public_safe` default `false`; two human gates |
| GPU contention with chat/knowledge models | single-flight per project, GPU semaphore, `estimate()` refuses over-budget VRAM |
| Non-determinism between renders | virtual clock + content-addressed assets + IR versioning |
| Provider lock-in | everything behind `MediaProvider`; local is the default path |
| Video rot as docs change | every episode stores sources; stale-source detection flags episodes whose docs/tasks changed → "update episode" job |

## 12. Decisions

**Resolved**

| # | Question | Decision |
| --- | --- | --- |
| 1 | Voice identity | **Per profile**, declared in the profile settings (`Profile.voice`), resolved into the IR as a snapshot. Requires the full-page profile editor (§7.2). |
| 2 | Mobile | **Mobile first.** The Channel is designed at 360 px; bottom tab bar, 9:16 shorts primary, full-bleed player (§7.1). |

**Still open**

1. **Channel visibility per project**: internal-only (default) vs public site. `never` for client projects unless an admin flips it.
2. **Shorts cadence**: on-demand only, or a weekly digest job via the actor/autonomy scheduler?
3. **Channel vs workspace mount**: once the mobile layout exists, decide whether `/channel` should also be mountable as a workspace view (like Vibe) or stay a normal view with its own mobile route.
