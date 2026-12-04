# Chat modes: deprecate or re-found? — AS-IS / TO-BE decision report

**Status:** decision report (read-only analysis, no behaviour changed)
**Scope:** `Chat.mode` and every hardcoded behaviour keyed by it, in `api/` and `client/`
**Rendered report:** [`chat-modes-as-is-to-be.html`](./chat-modes-as-is-to-be.html) — one self-contained file (inline CSS/JS, no network calls); open it directly in a browser or download it, no server needed
**PDF (for sharing):** [`chat-modes-as-is-to-be.pdf`](./chat-modes-as-is-to-be.pdf) — same content, A4, ready to send
**Machine-readable inventory:** [`chat-modes-inventory.json`](./chat-modes-inventory.json)
**Evidence verifier:** [`verify_chat_modes_inventory.py`](./verify_chat_modes_inventory.py)

---

## 1. Executive answer

**Yes — `Chat.mode` as a behaviour switch must be deprecated. No — the user-facing
concepts it names must not disappear.**

The field is doing **four different jobs** with one string, and three of those jobs
already have a better owner in the platform today:

| Job the `mode` string is doing | Examples | Should be owned by |
| --- | --- | --- |
| **Container / surface** — *where* the conversation lives | `channel`, `meet`, `topic`, `tutorial`, `preview`, `slides` | the chat **surface** (already half-modelled by `chat/chat_context.py`) |
| **Runtime policy** — *how much work* one turn may do | `quick` vs normal | the **effort** system (`ai/smol/effort.py`, `Profile.effort_name`) — already implemented |
| **Behaviour contract** — *what shape the turn has* | `task`, `tutorial` (refine), `vibe` | the **`codx-junior` profile** + a per-turn **turn plan** |
| **Orchestration role** — *who is allowed to schedule the turn* | `orchestrate`, `delegate` | orchestration metadata (`run_id` / `run_step_id`), not a chat mode |

The recommendation is **option C — split, then deprecate the switch** (see §6):

1. `mode` → **`surface`** (container kind, no behaviour branching beyond capabilities).
2. `mode` → **`effort_name`** already resolves the budget; `quick` becomes an effort
   tier + a profile section, not a chat mode.
3. `mode` → **`turn_plan`**, produced each turn by the `codx-junior` profile (the
   platform soul) or, for cheap/weak models, by a **deterministic default table**
   that reproduces today's behaviour exactly (no LLM dependency).
4. Orchestration keeps its role in the chat metadata, out of `mode`.

Net effect: the **hardcoded flows stay** (they are the fallback and the cheap path),
but they stop being *the* answer — they become the **default the profile can
override**, which is exactly what `Profile.chat_mode`
(`api/codx/junior/model/profile.py:401`) was already built to do and what nothing
uses today (it is `null` in all 30 project profiles).

---

## 2. Method

* Static reading of the mode pipeline: declaration → resolution → branching →
  prompt/props → persistence.
* Exhaustive string census across `api/` and `client/` for all 13 mode literals.
* Every claim below carries a `path:line` locator; `chat-modes-inventory.json`
  stores the same locators as assertions and
  `verify_chat_modes_inventory.py` re-checks them against the working tree
  (`python3 docs/transformation/verify_chat_modes_inventory.py`).

Census (non-test code):

| Metric | Count |
| --- | --- |
| Modes declared in the client (`CHAT_MODES`) | **11** |
| Modes declared in the backend (`CHAT_MODE_*` + orchestration) | **6** |
| Distinct mode strings in circulation | **13** |
| Modes with **zero** backend behaviour | **4** (`topic`, `preview`, `slides`, `agent`) |
| Mode-literal comparisons in `api/codx/junior/**` | **43** |
| `mode`-related identifiers in `chat/chat_engine.py` alone | **108** lines |
| Mode references in `client/src/**` | **146** |
| Test files covering a mode explicitly | **2** (`test_quick_chat_mode.py`, `test_chat_engine_quick_mode.py`) |

---

## 3. AS-IS

### 3.1 The field

```py
# api/codx/junior/db.py:658
mode: str = Field(default='chat')
```

Declared on `Chat`. No enum, no validation, no single source of truth: the client
declares 11 values, the engine 4, orchestration 2, and the analytics model
documents a **third, different** set:

```py
# api/codx/junior/analytics/model.py:173
"""Chat mode ('task', 'agent', 'vibe', 'chat')."""
```

That comment is already false: it omits `quick`, `tutorial`, `orchestrate`,
`delegate`, `channel`, `meet`. **Documentation drift is the first symptom of the
missing model.**

### 3.2 Runtime control flow

```mermaid
flowchart TD
    A[Client sets Chat.mode<br/>11 values] --> B[POST turn<br/>chat_mode override optional]
    B --> C[_resolve_chat_mode_flags<br/>chat_engine.py:607]
    C --> D{hardcoded if-chain}
    D -->|task / tutorial| E[is_refine = True<br/>_is_refine :137]
    D -->|vibe| F[is_vibe = True<br/>:628]
    D -->|quick| G[is_quick = True<br/>_is_quick :141]
    D -->|anything else| H[plain chat]

    E --> E1[only last message for the description<br/>:2386]
    E --> E2[hide non-answer messages<br/>:4159]
    E --> E3[no suggested replies<br/>:3810]
    F --> F1[vibe tag + AI pre-search<br/>:947 / chat_knowledge.py:74]
    G --> G1[effort payload name=quick<br/>quick_effort_budget :146]
    G --> G2[QUICK_SYSTEM_SECTION appended<br/>:3789 / constants.py:363]
    G --> G3[no RAG, no post-turn summary<br/>:3208, :3662]

    E1 --> I[system prompt assembly]
    F1 --> I
    G2 --> I
    H --> I
    I --> J[SmolAgent turn]
    J --> K[turn record stores chat_mode<br/>:3017]
```

### 3.3 What each mode actually changes

| Mode | Backend behaviour | Locator |
| --- | --- | --- |
| `chat` (default) | none — the fallback branch | `chat_engine.py:626` |
| `agent` | **none** — documented as identical to `chat` after the `AGENT_DONE_WORD` recursion was removed | `chat_engine.py:617` |
| `task` | *refine*: description from last message, hides non-answer messages, no suggested replies; harness sessions pin this mode | `chat_engine.py:137`, `harness/prompts.py:42` |
| `tutorial` | *refine* (same branch as `task`) + `TutorialManager` requires the mode to recognise a tutorial tree | `chat_engine.py:137`, `tutorial_manager.py:8` |
| `vibe` | tag `vibe`, AI pre-search of context, hide non-answer messages, client renders the vibe panel | `chat_engine.py:628,947-948,4159`, `chat_knowledge.py:74` |
| `quick` | effort tier `quick` (bounded rounds/calls/clock), `QUICK_SYSTEM_SECTION` prompt, RAG skipped, post-turn summary skipped | `chat_engine.py:141,146,668,3789`; `smol/effort.py:397`; `smol/constants.py:363` |
| `channel` | container: Messenger channel (mention/unread/board rules) | `task_board.py:510`, `autonomy/service.py:462`, `company/manager.py:3100` |
| `meet` | container: meeting transcript/chat bridge | `meets/chat_bridge.py:28`, `meets/service.py:485`, `meets/context.py:108` |
| `topic` | **none** — a client label ("text channel inside a team") | `ChatEntry.vue:891`, `ChatIcon.vue:12` |
| `preview` | **none** — icon only | `store/chats.js:18`, `ChatIcon.vue` |
| `slides` | **none** — icon only; slide behaviour comes from the `Slides` profile | `store/chats.js:20`, `ChatIcon.vue:16` |
| `orchestrate` | orchestration supervisor role | `orchestration/constants.py:34`, `chat_engine.py:182` |
| `delegate` | orchestration worker role (cannot delegate again) | `orchestration/constants.py:39`, `chat_engine.py:959` |

### 3.4 The hardcoded prompt table

Only one mode carries its own prompt text today:

```py
# api/codx/junior/ai/smol/constants.py:363-383
QUICK_SYSTEM_SECTION: str = (
    "\n\n### ⚡ QUICK MODE — answer now\n"
    "This chat is in QUICK mode. The budget is HARD: ..."
    "1. Reach the answer with the FEWEST tool calls ..."
    "3. Do NOT write the four-section delivery report unless the user asks ..."
)
```

It is appended in `chat_engine.py:3789`. Everything else the model is told comes
from the **profile** instructions plus the harness brief
(`harness/prompts.py:56`). So the split already exists in fact: *prompt content
belongs to profiles*, and the only exception is `quick` — which is a **budget**
concern wearing a prompt as a costume.

### 3.5 What already exists to replace the switch

These are the escape hatches that make deprecation cheap:

1. **`Profile.chat_mode`** — `model/profile.py:401`:
   *"Affects on how conversation works. Like writing a document or chat messages"*.
   Already honoured by the engine:
   ```py
   # chat_engine.py:1196
   if next((p for p in sorted_profiles if _is_refine(p.chat_mode)), None):
       is_refine = True
   ```
   **A profile can already force the refine contract.** It is `null` in all 30
   project profiles, i.e. built and never used.
2. **`Profile.effort_name` + `effort` block** — `ai/smol/effort.py`. Effort is
   resolved from **profile names** and the associated `effort_name`, with the
   documented precedence *effort_name > orchestration > profile names > default*
   (`_resolve_base_policy`, `effort.py:473`). `quick_policy()` already exists and
   is reachable without any chat mode.
3. **`chat/chat_context.py`** — a per-**screen** policy that decides what the model
   may do in a chat opened from a given screen (`SETTINGS_ASSISTANT`, ...). This is
   the seed of the "surface" concept and it already owns capability scoping.
4. **`analytics/decision_model.py`** — typed/ local decision models with
   persisted, auditable `DecisionModelEvent`s (choice, calibrated probabilities,
   abstention, latency). **A decision model already exists and is auditable** —
   the machinery for "let a small model decide the turn plan" is in the box.

### 3.6 Cost of the status quo

* **Dead vocabulary.** 4 of 13 strings do nothing on the server; `agent` is
  *documented* as a no-op. Every new contributor must read the engine to learn
  which of the 13 matter.
* **Duplicated policy.** `quick` exists in four places (constants, effort, engine,
  client) and its rules are restated in the prompt **and** enforced in code
  (`QUICK_SYSTEM_SECTION` warns about a budget that `quick_policy` also clamps).
  Two sources of truth for one rule.
* **Wrong axis.** `Profile.chat_mode` proves the intended design: the *profile*
  describes how to work. Today a project that wants "documents rewritten, not
  chat replies" must change the **chat**, not the profile that knows the domain.
* **Untested branches.** 43 literal comparisons, 2 test files. `vibe`, `task`,
  `tutorial` prompt effects (hide non-answer messages, reply suppression) have no
  direct test; a regression there is silent.
* **No telemetry on the decision.** Nothing records *why* a turn was quick or
  refine, so the cost profile of the modes cannot be measured or improved.

---

## 4. TO-BE

### 4.1 Four concepts instead of one string

```mermaid
flowchart LR
    subgraph Chat
      S[surface<br/>chat · channel · meet · tutorial · slide · preview]
      P[turn_plan<br/>persisted per turn]
    end
    subgraph Profile
      C[contract hints<br/>chat_mode = refine/chat]
      E[effort_name<br/>agile · max · quick]
      I[instructions<br/>the soul]
    end
    S --> P
    C --> P
    E --> P
    I --> P
    P --> R[resolved turn<br/>effort · knowledge · refine · replies · validation · hides]
```

| Concept | Values | Owner | Persisted in |
| --- | --- | --- | --- |
| `surface` | `chat`, `channel`, `meet`, `tutorial`, `slide`, `preview` | the screen that created the chat | `Chat.surface` |
| `effort_name` | `quick`, `agile`, `max`, `default` | profile / global settings | `Profile.effort_name`, turn record |
| `contract` | `chat`, `refine`, `harness`, `vibe` | `codx-junior` profile (hint) → turn plan | `turn_plan` |
| orchestration role | `supervisor`, `worker` | orchestration runtime | `run_id` / `run_step_id` already present |

### 4.2 The turn plan contract

One small object, produced **before** the prompt is assembled, persisted with the
turn record (which already stores `chat_mode` at `chat_engine.py:3017`) so it is
auditable and replayable:

```json
{
  "surface": "chat",
  "effort": "quick",
  "contract": "chat",
  "knowledge": false,
  "refine": false,
  "suggested_replies": true,
  "hide_non_answer": false,
  "validation": "answer-only",
  "reason": "one-line justification, shown in the chat footer",
  "decided_by": "profile | decision_model | default_table"
}
```

`decided_by` is the important field: it tells the operator whether a cheap
deterministic rule or the model shaped the turn, which is what makes the
"keep hardcoded flows for weak models" requirement measurable.

### 4.3 Who decides, in order

```mermaid
flowchart TD
    A[User action] --> B{Explicit choice this turn?<br/>mode/menu/reply button}
    B -->|yes| C[Use it<br/>decided_by=user]
    B -->|no| D{Profile declares<br/>chat_mode + effort_name?}
    D -->|yes| E[Use profile declaration<br/>decided_by=profile]
    D -->|no| F{Model capable of<br/>the plan schema?<br/>configurable}
    F -->|yes| G[codx-junior profile classifies the turn<br/>decided_by=decision_model]
    F -->|no| H[Deterministic default table<br/>decided_by=default_table]
    G --> I{Confidence ok and<br/>no harmful downgrade?}
    I -->|no| H
    I -->|yes| J[Apply plan]
    H --> J
    C --> J
    E --> J
    J --> K[Persist turn_plan<br/>assemble prompt]
```

Two hard rules that keep this from becoming "an LLM decides everything":

1. **Default table first.** With no model, no profile hint and no user choice, the
   system must reproduce **exactly today's behaviour**. Nothing depends on a
   model being smart. This is the "keep hardcoded flows to avoid heavy LLM
   dependencies" requirement, made explicit.
2. **No silent upgrades.** The decision may *narrow* a turn (refine, quick) but
   never widen a budget or grant capabilities the surface/profile did not grant.
   `quick_policy` already implements exactly this clamping discipline
   (`effort.py:397-447`: the profile can tighten, never reopen).

### 4.4 Deprecation map

| Today | Becomes | Backwards-compatible alias |
| --- | --- | --- |
| `chat` | `surface=chat`, plan default | yes |
| `agent` | **removed** (already a no-op) | `mode=agent` → `surface=chat` |
| `quick` | `effort=quick` (+ `codx-junior` section, kept as-is) | `mode=quick` → plan `effort=quick` |
| `task` | `surface=task` + `contract=harness` when a harness session, else profile `chat_mode=refine` | yes |
| `tutorial` | `surface=tutorial` + `contract=refine` | yes |
| `vibe` | `contract=vibe` (surface `chat` + vibe UI) | yes |
| `channel` | `surface=channel` | yes |
| `meet` | `surface=meet` | yes |
| `topic` | `surface=channel` (+ `channel_kind=topic`) | yes |
| `preview`, `slides` | client-only view state; `slides` → the `Slides` profile | yes |
| `orchestrate`, `delegate` | `orchestration_role` from `run_id`/`run_step_id` | yes |

A single **normalizer** (`Chat.mode` → `surface` + `turn_plan`) absorbs the old
strings for at least one release, so existing chats, saved tasks, turn records and
client bookmarks keep working. Nothing is deleted from the data before the
migration is measured.

### 4.5 What the `codx-junior` profile gains

The profile already owns the mandate ("the platform soul and brain"). Today its
`effort_name` is `agile` and its `chat_mode` is `null`. In the TO-BE it gains the
**turn contract** section of its instructions — the rules that used to be hidden
inside `if` statements:

* "A request that fits in a few tool calls is answered now: no plan, no survey,
  no delivery report." (was `QUICK_SYSTEM_SECTION`)
* "When the user asks to rewrite the document, produce the document, not a chat."
  (was `is_refine`)
* "When the request is research-shaped, gather context before answering."
  (was `is_vibe` pre-search)
* "A harness session keeps the contract and the four-section report."
  (already in `harness/prompts.py`, unchanged)

Those are **instructions**, and instructions belong to the profile — the exact
argument the ticket makes.

---

## 5. Decision matrix

Scoring 1 (worst) – 5 (best).

| Criterion | A. Keep as-is | B. Delete modes now | **C. Split + deprecate the switch** | D. Let the LLM decide everything |
| --- | --- | --- | --- | --- |
| Respects "profile is the soul" | 1 | 4 | **5** | 5 |
| Works on weak / local models | 5 | 2 | **5** (default table) | 1 |
| Behaviour preserved today | 5 | 1 | **5** (normalizer + default table) | 2 |
| Cost control / predictable budgets | 2 (`quick` hardcoded) | 2 | **4** (effort tiers) | 1 |
| Auditability of the decision | 1 | 3 | **5** (`decided_by`, turn plan) | 2 |
| Risk of shipping | 5 | 1 | **4** (phased) | 1 |
| Maintenance cost over 12 months | 1 | 4 | **5** | 2 |
| Effort to implement | 5 | 3 | **3** (3 phases) | 2 |
| **Total** | 25 | 20 | **36** | 19 |

**Decision: C.** Keep the vocabulary the user sees, remove `mode` as the behaviour
switch, keep every hardcoded flow as a deterministic default, and let the
`codx-junior` profile (optionally through an existing decision model) diverge from
that default with an auditable reason.

---

## 6. Migration plan

### Phase 0 — Model the vocabulary (no behaviour change)

* Add `Chat.surface` + `wizard`/normalizer `chat_mode → (surface, plan)`.
* Freeze the mode list in **one** place (a shared enum served to the client) and
  delete the three drifted copies (`chats.js`, `CHAT_MODE_*`, the analytics docstring).
* Log `turn_plan` with `decided_by=default_table` for every turn.
* **Gate:** every turn of a full working day produces a plan identical to today's
  flags; zero diff in prompts (snapshot test).

### Phase 1 — Effort absorbs `quick`

* `mode=quick` → `effort=quick`; move `QUICK_SYSTEM_SECTION` into the `codx-junior`
  profile instructions (guarded so it is only rendered for `effort=quick`).
* Remove `quick` from the mode list; keep the alias.
* **Gate:** `test_quick_chat_mode.py` + `test_effort.py` green with the mode removed
  from the input.

### Phase 2 — Contract moves to the profile

* `task`/`tutorial`/`vibe` semantics become `contract` hints resolved from
  `Profile.chat_mode` and the harness descriptor, not from `Chat.mode`.
* Delete `_is_refine` / `_is_quick` / `CHAT_MODE_*` from `chat_engine.py`; the
  engine reads the plan.
* **Gate:** a matrix test over the 13 legacy strings asserting the same plan today
  and after.

### Phase 3 — Let the profile (or a decision model) decide

* `codx-junior` may return a plan (`{effort, contract, knowledge, refine}`) before
  the prompt is assembled; validated against the profile/surface grants, clamped by
  the effort policy, persisted with `reason` + `decided_by`.
* Ship it **off by default** per project (`features.turn_plan_ai`), measured with
  the existing `DecisionModelEvent` analytics.
* **Gate:** the plan-decision quality is measured (cost, latency, corrections) and
  can be switched off per project without losing behaviour.

### Phase 4 — Remove the switch

* Delete `Chat.mode` behaviour branching; keep `surface`.
* **Gate:** no `mode` literal comparisons left in `api/` (the census in §2 is the
  baseline: 43 → 0).

---

## 7. Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| Old chats / tasks resume with a string that no longer means anything | normalizer + `Chat.mode` kept as a read-only alias for one release |
| A weak model decides a bad plan and burns budget or downgrades quality | deterministic default table; the plan may narrow, never widen; effort policy clamps |
| Prompt regressions (hide non-answer, reply suppression) | snapshot tests on the assembled system prompt per plan, added in Phase 0 |
| Two sources of truth during the transition | `decided_by` + the plan persisted per turn; the census (§2) is the progress metric |
| The `Slides`/`preview` client states get confused with capabilities | they stay client view state; `slides` behaviour comes from the profile |

---

## 8. Open questions for the decision

1. **Alias lifetime.** One release, or until the census shows zero `mode` literal
   comparisons?
2. **Decision model scope.** Should the plan be decided by the `codx-junior` profile
   itself (one more instruction, no extra call) or by a dedicated cheap decision
   model call (extra latency, auditable event)? *Recommendation:* the profile first,
   the decision model only for projects that enable it.
3. **`task` surface.** Does a board card deserve its own surface, or is it a chat
   with `contract=harness`? *Recommendation:* `contract=harness`, matching
   `harness/prompts.py:42` which already declares `HARNESS_MODE = "task"`.
4. **Naming.** `surface` (chosen here) vs `kind` / `container` / `space`.

---

## 9. Evidence index

| Claim | Locator |
| --- | --- |
| `Chat.mode` field, free string, default `chat` | `api/codx/junior/db.py:658` |
| 11 client modes | `client/src/store/chats.js:13-25` |
| 4 backend mode constants | `api/codx/junior/chat/chat_engine.py:88-94` |
| 2 orchestration modes | `api/codx/junior/orchestration/constants.py:34,39` |
| Mode flags resolution | `api/codx/junior/chat/chat_engine.py:607-646` |
| `agent` is a documented no-op | `api/codx/junior/chat/chat_engine.py:617` |
| refine branch | `api/codx/junior/chat/chat_engine.py:137-138` |
| quick branch + prompt + budget | `chat_engine.py:141,146,157,3789`; `smol/constants.py:363`; `smol/effort.py:397` |
| profile can force refine (built, unused) | `chat_engine.py:1196`; `model/profile.py:401` |
| effort precedence from profile names | `api/codx/junior/ai/smol/effort.py:473-500` |
| per-screen capability policy (surface seed) | `api/codx/junior/chat/chat_context.py` |
| auditable decision models | `api/codx/junior/analytics/decision_model.py` |
| harness = `codx-junior` profile in `task` mode | `api/codx/junior/harness/prompts.py:35-44` |
| tutorial requires the mode | `api/codx/junior/tutorial_manager.py:8` |
| channel/meet as containers | `task_board.py:510`, `meets/chat_bridge.py:28`, `meets/context.py:108` |
| turn record persists `chat_mode` | `api/codx/junior/chat/chat_engine.py:3017` |
| drifted mode documentation | `api/codx/junior/analytics/model.py:173` |

Run `python3 docs/transformation/verify_chat_modes_inventory.py` to re-check every
locator above against the working tree.
