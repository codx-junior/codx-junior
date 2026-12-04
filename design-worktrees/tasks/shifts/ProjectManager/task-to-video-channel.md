# Task → Video channel — feasibility, architecture, models and cost

> Status: analysis / proposal · Author: codx-junior (harness) · Scope: turn task telemetry
> (timeline, tool events, reasoning) into publishable video, plus AI-authored tutorials.

---

## 1. Verdict (TL;DR)

**Yes, and it is cheaper than it looks — because the expensive part is already recorded.**

We already persist, per task, a *lossless transcript of the work*: every message, the model's
hidden reasoning, every tool call with its request/response/duration, lifecycle events, the model
used and the cost. What is missing is not data — it is a **deterministic renderer** and a
**storyboard contract** between the data and the renderer.

Three conclusions drive the design:

1. **Do not generate video with a video model at the core.** 90 % of a "how the AI solved this"
   episode is *real screens* (timeline, diff, terminal, browser), *real text*, *voice* and
   *captions*. That is a **programmatic render** (headless Chromium/Remotion/MoviePy), which costs
   cents and is byte-for-byte reproducible. Generative video is a **bumper/avatar** layer only.
2. **The scarce resource is the story, not the pixels.** One LLM pass converts a task JSON into an
   *Episode IR* (shot list + narration + evidence links). Everything downstream is mechanical.
3. **Ground every sentence in an artifact id.** Narration must reference `tool_event` / `message` /
   `run_event` ids, so a claim can be traced back to evidence (anti-hallucination) and a shot can be
   re-rendered when only that part changes (incremental, cheap re-cuts and translations).

Realistic cost: **~$0.15–0.40 per 10-minute episode** on the lean (self-hosted) tier,
**~$2–6** on the standard (hosted TTS + b-roll) tier, **~$15–60** on the cinematic (avatar +
generative b-roll) tier. The real budget item is **20–40 min of human review per episode**.

---

## 2. What we already have (evidence)

| Asset | Where | Why it matters for video |
| --- | --- | --- |
| Full task transcript | `.codx/tasks/<board>/<column>/<task>.<id>.json` → `messages[]` | Script source: `content`, `think` (reasoning), `role`, `created_at` |
| Tool events | same file → `messages[].tool_events[]` | `tool`, `request`, `response`, `output`, `duration_ms`, `status` → "the AI did X in 12 s" beats |
| Lifecycle events | same file → `messages[].lifecycle_events[]` | Phase transitions (planning → executing → verifying) = chapter boundaries |
| Cost & model per turn | same file → `cost`, `cost_info`, `meta_data.model`, `meta_data.turn_id` | On-screen "this turn cost $0.03 with deepseek-flash" — a genuinely novel, honest angle |
| Orchestration timeline | `.codx/orchestration/runs/<run>.json` → `RunEvent` (`run_created`, `plan_updated`, `step_dispatched`, `step_finished`, `report`) | Multi-agent episodes: who did what, in parallel, when |
| Browser / computer activity | `.codx/browser_sessions/<id>/activity.jsonl` (`ts`, `actor`, `action`, `params`, `result`) | "Watch the agent use a browser" replay track, timestamped and machine-readable |
| Profiles & teams | `.codx/profiles/*`, `.codx/teams/*` | Cast: each profile gets a voice + persona → multi-voice dialogue |
| Tutorial structure | tutorial mode + `create_chapter` / `tutorial_definition` tools | The storyboard skeleton for the "explain how X works" format already exists |
| Rendering precedent | `doc_converter` (headless Chromium → PDF) | Same infra (Chromium + queue + artifact storage) can render frames/video |
| Cost analytics | `api/codx/junior/api/analytics.py`, `AIModelPrice` in `api/codx/junior/model/ai_model.py` | Episode cost can be reported with the same machinery as task cost |
| UI to film | `client/src/components/chat/ChatTurnTimeline.vue`, `client/src/components/harness/HarnessTimeline.vue`, `ToolEventRow.vue`, `LifecycleEventRow.vue` | The best-looking footage we own — and it is **componentised**, so it can be driven by a script |

The last row is the key enabler: we do not need to screen-record a live session. We can mount a
**Replay Stage** route (`/replay/:episodeId`) that renders those exact components from recorded data
with a **controlled clock**, and let Playwright step the clock and capture deterministic frames.

---

## 3. Product: four formats on one pipeline

| Format | Length | Input | Audience | Effort |
| --- | --- | --- | --- | --- |
| **A. Task story** ("how the AI solved this") | 6–12 min | one finished task card | community, prospects | automated + review |
| **B. Deep dive** ("how does X work in the project") | 5–15 min | code + knowledge RAG + screens | users, devs | automated + more review |
| **C. Shorts** (one tool event, one diff, one insight) | 30–60 s | one `tool_event` or `diff` | social, YouTube Shorts | fully automated |
| **D. Weekly digest / run report** | 3–6 min | sprint board + orchestration runs | stakeholders | fully automated |

Formats B and C are the growth engines (short, self-contained, no client secrets), A is the
differentiator (nobody else can show *real* agent reasoning + cost), D is internal comms.

---

## 4. Architecture: the Episode IR is the contract

Seven idempotent stages, each writing artifacts to disk so any stage can be re-run alone.

```
S0 INGEST      select task/run → normalize to a WorkRecord (evidence graph, redacted)
S1 STORY       LLM → Episode IR (title, hook, acts, shots, narration, citations)
   ── human gate #1: approve script (kanban card) ──
S2 ASSETS      per shot: replay frame sequence | code pane | diff | chart | b-roll
S3 VOICE       TTS per narration block → wav + word timings; optional per-profile voice
S4 RENDER      composite IR + assets + audio → mp4 (captions burned + sidecar SRT)
   ── human gate #2: QA checklist (loudness, duration, no secrets, claims cited) ──
S5 PUBLISH     YouTube resumable upload, chapters, thumbnail, SRT, playlist, SEO
S6 LEARN       analytics + viewer questions → profile knowledge → next episode topics
```

### 4.1 Episode IR (the only interface that matters)

```json
{
  "episode_id": "ep_2026_11_13_9727302c",
  "format": "task_story",
  "source": { "kind": "task", "task_id": "9727302c-…", "project": "codx-junior-platform" },
  "meta": { "title": "…", "hook": "…", "tags": [], "language": "en", "aspect": "16:9" },
  "acts": [
    { "id": "act1", "title": "The situation", "shots": ["sh1", "sh2"] }
  ],
  "shots": [
    {
      "id": "sh1",
      "duration_s": 7.2,
      "visual": {
        "kind": "replay",                  // replay | code | diff | chart | title | broll | avatar
        "component": "ChatTurnTimeline",
        "evidence": ["msg:23164c7b", "tool:call_00_aQoOiF6"],
        "clock": { "from_s": 0, "to_s": 7.2, "speed": 1.0 },
        "highlight": ["tool:project_map"]
      },
      "narration": {
        "text": "The agent starts by orienting itself — one call, 15 seconds.",
        "voice": "narrator",
        "citations": ["tool:call_00_aQoOiF6"]
      },
      "captions": ["auto"]
    }
  ],
  "audio": { "music": "bed_calm_v3", "lufs": -14 },
  "compliance": { "redaction_scan": "passed", "consent": "internal_ok" }
}
```

Properties this buys us:

* **Traceability** — every shot lists the evidence ids it shows; every narration block cites them.
  A QA check can reject any sentence with no citation (kills hallucinated narration).
* **Incremental re-render** — change one shot → re-render one shot (`S4 --shots sh7`).
* **Free localisation** — swap `narration.text` per language, keep the same visuals and shot timings.
* **One IR, many outputs** — mp4, an interactive scrollytelling page in the docs site, a wiki page,
  a Slack/WhatsApp digest. Same story graph, different renderer.
* **Diffable** — the IR is a JSON file in git; script changes are reviewable like code.

Storage layout (mirrors `.codx/` conventions):

```
.codx/media/episodes/<episode_id>/
  episode.json          # the IR (source of truth)
  work.json             # normalized, redacted evidence graph
  assets/<shot_id>/     # frames/000123.png, code.html, diff.json, broll.mp4
  audio/<block_id>.wav  # + .words.json (forced alignment)
  out/episode.mp4  out/subtitles.srt  out/chapters.txt  out/thumb.png  out/publish.json
```

### 4.2 The Replay Stage (the crucial renderer)

* New Vue route `client/src/views/ReplayStage.vue`, 1920×1080 stage, **no chrome, no cursor lag**,
  driven by an `Episode IR` subset → renders `ChatTurnTimeline` / `HarnessTimeline` /
  `ToolEventRow` with injected data and a **virtual clock**.
* Playwright (`page.clock`) seeks the virtual clock and screenshots each frame → PNG sequence at
  24/30 fps for the animated segments only (static shots are captured once and Ken-Burns'd in the
  compositor). No live model calls, no flakiness, no API cost per re-render.
* Terminal/code/diff footage: render as HTML (`shiki`) inside the same stage → identical pipeline.
* Compositor: **Remotion** (React, best for animated captions/typography, `renderMedia` in Node) or
  **MoviePy** (Python, simpler, plays nicer with our API process). Recommendation: **Remotion** for
  the stage/timeline footage (it *is* React already) and ffmpeg for muxing/audio.

---

## 5. AI requirements

### 5.1 What is genuinely required (MVP)

| Role | Required? | Recommendation | Notes |
| --- | --- | --- | --- |
| Scriptwriter / storyboard (LLM) | **Yes** | existing project models (cheap tier) | 20–60 k tokens per episode; the task JSON is the prompt |
| TTS (narration) | **Yes** | hosted for MVP, self-host at volume (§5.2) | ~900 chars per minute of narration |
| ASR / forced alignment | **Yes** | `whisper large-v3-turbo` or `whisperX` locally | gives word timings for captions + shot sync; ~free |
| Frame capture | **Yes** | Playwright + Chromium (already installed for `doc_converter`) | CPU only |
| Compositor | **Yes** | Remotion / ffmpeg | CPU only |
| Thumbnails | Nice | existing image model provider | 1 image/episode |
| Music bed | Nice | royalty-free library (avoid NC-licensed generators) | or ACE-Step (Apache-2.0) |
| **Generative video** | **No** | optional bumper/b-roll tier | see §5.3 |
| **Avatar / lip-sync** | **No** | optional "presenter" tier | see §5.4 |

**MVP needs zero GPUs.** A 4-vCPU/8 GB worker renders a 10-minute 1080p30 episode in ~6–15 min
(Chromium capture is the hot path). This is the single most important cost fact of the whole design.

### 5.2 Voice models — open vs hosted

Per minute of narration ≈ 900 characters.

| Model | Type | Licence | Quality / control | Throughput (self-host) | Money |
| --- | --- | --- | --- | --- | --- |
| **Kokoro-82M** | open, tiny | Apache-2.0 | very good for its size, few voices, no cloning | ≫ realtime on CPU, ~50–100× on an L4 | ~$0 (own HW) |
| **Chatterbox (Resemble)** | open, 0.5 B | MIT | expressive, emotion knob, **zero-shot cloning** | ~5–15× realtime on a 4090 | ~$0.02/10 min |
| **F5-TTS** | open | MIT (weights CC-BY-NC) | excellent cloning, fast | ~10× realtime on 4090 | ~$0.02–0.05 |
| **XTTS-v2 (Coqui)** | open | CPML — **non-commercial** | great cloning, mature tooling | ~3–8× realtime | $0 but licence blocks monetised YT |
| **Piper** | open, tiny | MIT | robotic; great for "system voice"/shorts | realtime on a Raspberry Pi | $0 |
| **ElevenLabs v3 / Flash** | hosted | commercial | best prosody + cloning + dubbing | n/a | ~$0.06–0.25/1k chars → **$0.6–2.5 / 10 min** |
| **OpenAI `gpt-4o-mini-tts`** | hosted | commercial | good, styleable via instructions, cheap | n/a | ~**$0.10–0.20 / 10 min** |
| **Google Chirp3-HD / Azure Neural** | hosted | commercial | natural, SSML, many locales | n/a | ~$0.16–0.30 / 10 min |

Recommendation: **per-profile voices** are the creative unlock (the analyst sounds different from
the developer, the reviewer interrupts). Plan: `narrator` + one voice per speaking profile.
Start hosted (`gpt-4o-mini-tts` for cheapness, ElevenLabs Flash for the hero episodes), then move
the high-volume Shorts to **Kokoro/Chatterbox** once the format is proven. Voice cloning requires
explicit consent records; store `voice_id → consent` next to the profile.

### 5.3 Open video models (b-roll, bumpers — optional)

5-second 720p clip cost, self-hosted ≈ (GPU $/h) × (min/clip).

| Model | Licence | VRAM | Clip time on a 4090 | Cost / 5 s clip | Use |
| --- | --- | --- | --- | --- | --- |
| **LTX-Video (distilled)** | LTXV Open Weights (check terms) | 12–16 GB | 20–60 s | **~$0.01–0.03** | best speed/cost, ideal for transitions |
| **Wan 2.2 (14B / TI2V-5B)** | Apache-2.0 | 24–48 GB | 3–10 min (14B) | $0.05–0.40 | best open quality, 5B variant is the sweet spot |
| **CogVideoX-5B** | Apache-2.0 | 18–24 GB | 2–5 min | $0.03–0.15 | solid, well-tooled |
| **Mochi-1** | Apache-2.0 | 40+ GB | 5–10 min | $0.10–0.40 | motion quality, heavy |
| **HunyuanVideo** | community (restrictions) | 45–60 GB | 5–12 min | $0.10–0.50 | quality, licence risk for monetisation |
| fal/Replicate fast APIs | commercial | n/a | seconds | $0.15–0.50 | skip the GPU ops |
| Veo 3 / Kling / Seedance | commercial | n/a | seconds | $0.50–2.00 | only for a hero trailer |

Recommendation: **no generative video in MVP**; add **LTX-Video distilled** for bumpers/transitions
later (a 10-min episode needs ~6–10 clips of 2–4 s → **$0.10–0.40**). Cinematic looks from
generative video are the *least* valuable part of a technical explainer — screens and words win.

### 5.4 Avatar / lip-sync (optional "presenter" tier)

| Option | Licence | Cost / 10 min | Note |
| --- | --- | --- | --- |
| **LatentSync 1.6** | Apache-2.0 | ~$0.30–1.00 GPU | open, needs a driving video |
| MuseTalk / Sonic / EchoMimic | research-ish terms | ~$0.30–1.50 | verify licence |
| HeyGen / Synthesia API | commercial | $5–15 | turnkey, per-minute pricing |
| Hedra API | commercial | ~$3–8 | expressive |

Recommendation: **voice-only narrator + rich visual stage**. An AI avatar in a technical tutorial
usually *reduces* trust and retention; revisit only if a "host" becomes part of the brand.

---

## 6. Cost model

Assumptions: 10-minute 1080p30 episode, ~9 000 narration characters, ~30–60 k LLM tokens,
6 generative clips *only* in the cinematic tier, self-hosted renderer on a worker we already run.

| Line item | Lean (self-host TTS) | Standard (hosted TTS + b-roll) | Cinematic (avatar + gen video) |
| --- | --- | --- | --- |
| LLM storyboard + QA passes | $0.05–0.20 | $0.20–0.60 | $0.50–1.50 |
| TTS (9 k chars) | $0.00–0.05 | $0.30–2.50 | $0.30–2.50 |
| Forced alignment (local Whisper) | $0.00 | $0.00 | $0.00 |
| Frame capture + render (CPU/GPU worker) | $0.05–0.15 | $0.05–0.15 | $0.15–0.40 |
| Generative b-roll | — | $1.20–2.40 (6 clips) | $6–40 (20 clips) |
| Avatar / lip-sync | — | — | $5–15 (API) |
| Thumbnail image | $0.01–0.05 | $0.01–0.05 | $0.05–0.20 |
| Music | $0 (library) | $0 (library) | $0–5 (AI, licence-checked) |
| **AI + compute per episode** | **$0.15–0.45** | **$2–6** | **$15–65** |
| Storage (mp4 60–120 MB + frames 1–3 GB) | negligible → prune frames after publish | same | same |

Monthly, at **8 episodes + 8 Shorts**:

* Lean: **$2–6 / month** of AI+compute.
* Standard: **$20–60 / month**.
* Cinematic: **$150–500 / month**.
* Add ~**$0.25–1/episode** for YouTube-side nothing (see below) and **$0** for hosting.

External limits worth knowing:

* **YouTube Data API v3**: default quota 10 000 units/day; `videos.insert` = **1 600 units** ⇒ ~6
  uploads/day; `thumbnails.set` = 50; `playlistItems.insert` = 50. Uploads are **free**; there is no
  per-minute charge. Quota increase is a request form, not a payment.
* **Human review** (the real cost): 20–40 min/episode at the script gate and 10–15 min at the QA
  gate. At 8 episodes/month that is ~4–7 h of attention. Design for it (checklists, auto-QA, diff
  against the previous episode) instead of trying to remove it: unreviewed AI narration is how a
  technical channel loses credibility.
* **Storage discipline**: frame sequences are the biggest artifact (1–3 GB/episode). Keep
  `episode.json` + `out/` forever, prune `assets/` and `frames/` after publish (they are
  reproducible from the IR — that is the whole point of determinism).

---

## 7. Channel management

* **Board**: `Media` kanban with `Ideas → Scripted → Assets → Rendered → Review → Published → Archived`.
  Every stage is a task card, so the board *is* the production queue (and the harness can drive it).
* **Triggers**: a task can be nominated by a human (`@video_producer`), by a board label, or
  automatically (rule: task `done` + duration > 15 min + ≥ 12 tool events + no sensitive data).
  Formats B/C can be generated from a *question*, not a task — a `video_topic` task is enough.
* **Two gates, both human**: approve script (cheap to change) and approve master (expensive to
  change). Gates are kanban cards with `request_changes` so iteration happens in the existing UI.
* **Cadence**: 1 flagship (A) + 2 shorts (C) per week is achievable with one reviewer and no GPU.
* **Publishing metadata** is generated, not typed: title variants (LLM), description with cited
  evidence links, chapters straight from `acts[]`, tags, SRT (`out/subtitles.srt`), localised
  variants (re-TTS from `narration.text[lang]`).
* **Trust & compliance** (non-negotiable for a channel about a product):
  1. **Secret/PII scan** before render: reuse the existing secret-pattern machinery on every string
     that can reach a frame or the narration (this is the #1 risk — task cards contain `.env`
     contents, tokens, client names).
  2. **Consent policy** per project: `internal_ok` / `public_ok` / `never`. A client project must
     default to `never`.
  3. **Citation gate**: narration sentence without an evidence id ⇒ fail the build.
  4. **Honesty about AI**: episodes state the model, the cost and the duration on screen. It is a
     differentiator, not a disclaimer.

---

## 8. Implementation plan (increments)

| Milestone | Deliverable | Effort | Acceptance |
| --- | --- | --- | --- |
| **M1 · Skeleton** | `video_plan` tool → Episode IR from a task id; slide-style renderer (titles, code panes, static replay frames) + hosted TTS + burned captions → mp4 | 2–3 weeks | one real task becomes a watchable 6-min mp4, $< 1, no manual editing |
| **M2 · Replay Stage** | `ReplayStage.vue` + Playwright virtual clock → animated timeline footage with highlights | 2 weeks | the timeline animates exactly like the UI, no live session needed |
| **M3 · Production loop** | `Media` board, two review gates, redaction scanner + citation gate, YouTube publisher, chapters/SRT/thumbnail | 2 weeks | 1 episode published end-to-end by a reviewer pressing "approve" twice |
| **M4 · Volume** | Shorts generator (1 `tool_event` → 45 s vertical), self-hosted Kokoro/Chatterbox voices, batch queue | 2 weeks | 8 shorts/week unattended |
| **M5 · Formats B/D** | "How does X work" from code+RAG; weekly digest from sprint/run data; localisation | 3 weeks | a tutorial episode that a new user rates as useful |

Suggested first PoC (M1): pick **one** finished task from the `codx-junior maintenance` board, render
it at *Lean* tier, and judge it on a single question — *"would I watch 6 more minutes of this?"*.
Everything else (avatar, generative video, dubbing) should be decided after that answer.

---

## 9. Open questions for the product owner

1. **Primary goal**: marketing/awareness, user onboarding (docs as video), or internal learning?
   That changes the format mix and the tone (A is marketing, B is onboarding, D is internal).
2. **Voice**: synthetic narrator only, or one voice per profile (dialogue style)? Cloning any real
   person's voice requires consent paperwork.
3. **Face of the channel**: no presenter, AI presenter, or a human doing cold-open + AI-generated
   middle?
4. **Public data policy**: which projects may ever appear in a video? Default `never` with an
   allow-list is the safe configuration.
5. **Budget ceiling** per month for AI+compute (Lean $5, Standard $50, Cinematic $300 are the
   natural tiers) — and who owns the review time.
6. **Language(s)** at launch: English only, or English + Spanish from day one (localisation is
   nearly free once the IR exists, but it doubles the review surface).
