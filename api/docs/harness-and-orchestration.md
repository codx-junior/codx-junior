# Two ways of running work: the orchestration run (the old "harness") and the harness session

> **Status:** both models shipped and running · **Verified:** 2026-12-03 on the
> live dev instance (`codx-junior`, image `codxjuniorai/codx-junior:dev`,
> project `codx-junior-platform`).
> **Why this document exists:** the word **harness** is used today for two
> completely different ways of working. This page records what each one is, how
> to tell them apart, how to verify both are alive, and how they plug into
> channels and meetings. A rename is the *next* decision (see §7) — nothing is
> renamed here.

---

## 1. The naming problem, stated precisely

Two runtimes, one shared vocabulary:

| | **Model A — orchestration run** (the *old harness*) | **Model B — harness session** (the *new harness mode*) |
|---|---|---|
| Backend package | `api/codx/junior/orchestration/` | `api/codx/junior/harness/` |
| First shipped | `orchestration/` last touched **2026-11-21**; design doc **2026-11-15** | **2026-12-02** (`95b34686 improve voice, harness events and project settings`) |
| Unit of work | a **run** (`run_id`) = one main task + N plan steps, each step its own chat/card | a **session** = exactly **one** task chat |
| Splits the request? | **Yes** — plan → steps → dependency stages | **No** — one conversation, one agent loop |
| Background execution | **Yes** — `OrchestrationWorker` ticks the run until terminal | Only the chat turn itself is scheduled in background; nothing continues afterwards |
| Parallelism | **Yes** — every ready step dispatched concurrently up to `max_parallel` | None |
| Tracking id | **`run_id`** (UUID) — `GET /api/orchestration/{run_id}` | `session_id` (= the chat id) |
| API | `/api/orchestration*` | `/api/harness/sessions*` |
| Tools | `orchestrator`, `delegate` | no dedicated tool (the profile contract does the work) |
| UI | **`HarnessView.vue`** (run list + step flow + task table + audit) | **`HarnessModeView.vue`** (session sidebar + transcript) |
| Authoritative doc | [`orchestration.md`](orchestration.md) | this page §3 + the module docstrings |

### The trap, spelled out

`HarnessView` is **not** a second harness mode — it is the **diagnostic view of
an orchestration run**:

> `client/src/views/HarnessView.vue` — *"A harness task *is* a codx-junior
> orchestration run: the main task (a chat) plus one child task card per plan
> step."*

So today the word *harness* is attached to **Model A** in four places
(`HarnessView`, `GET /api/harness/audit`, `GET /api/harness/status`,
`.codx/harness/audit.jsonl`, `codx/junior/harness/watchdog.py`) while a fifth
place — `codx/junior/harness/sessions.py` + `HarnessModeView` — uses it for
**Model B**. When you read "harness", decide first *which of the two* is meant:

* talking about **plan / steps / stages / run id / worker / parallel** → Model A;
* talking about **session / transcript / worktree diff / DSH-like composer** → Model B.

---

## 2. Model A — the orchestration run (the old "harness"), recapped

**One sentence:** a request is turned into a durable, board-native **run**: the
supervisor plans small self-contained **steps**, each step becomes a **task card
executed in its own chat**, the **background worker** dispatches every step whose
dependencies are done **in parallel**, and the supervisor verifies the results
and closes the run with a delivery report. `run_id` is the handle you watch.

### Entities (`codx/junior/orchestration/models.py`)

* `RunState` — the run document: `run_id`, `objective`, `status`, `config`,
  `steps[]`, `rounds`, `spent_cxjcoins`, `stop_reason`, `events[]`.
* `PlanStep` — `id`, `title`, `objective`, `acceptance`, `profile`, `files`,
  `depends_on[]`, `status`, `result`, `attempts`, `chat_id`.
* `StepResult` — the structured contract a worker must answer with (`status`,
  `summary`, `files`, `verification`, `followups`, `cost`).
* `RunConfig` — `budget_cxjcoins`, `max_step(s)`, `max_parallel` (default 2),
  `max_rounds`, `stagnation_limit`, `step_timeout_seconds`,
  supervisor reserve, `verification` (`supervisor` | `none`), `board`, `sprint`,
  `columns`.

A **stage** is a dependency level: `ready_steps(run)` returns the steps whose
`depends_on` are all terminal — the unit the worker fans out per tick.

### Where the data lives (this detail broke the old docs)

| Artifact | Path |
|---|---|
| Run documents (**source of truth**) | `<codx_path>/orchestration/runs/<run_id>.json` |
| Read model / mirror | `Chat.run_id` + `Chat.run_status` on the main task |
| Step cards | normal task chats on the run board + `Run: <name>` sprint |
| Locks + worker heartbeat (**runtime**, not the repo) | `<runtime>/orchestration/<run_id>.lock`, `worker.json` |

`<runtime>` is `codx.junior.runtime.runtime_dir` (e.g. on the live instance
`/home/codx-junior/.codx-junior-runtime/codx-junior-1b7cd1b5fc/orchestration`).
The heartbeat is deliberately **not** in `.codx/orchestration/` any more: it is
rewritten every tick, so it lives in the ephemeral runtime folder. This is the
reason `api/docs/orchestration.md` §6.1 ("inspect `.codx/orchestration/worker.json`")
is wrong and was fixed — the API now returns both paths:

```bash
curl -s 'http://localhost:19981/api/harness/status?codx_path=<project>' | jq '{runtime_path, heartbeat_path, worker, watchdog}'
```

### Lifecycle

`created → running → (stalled | stopped | failed | budget_exhausted) → completed`

One tick (`OrchestrationWorker`, thread, default 5 s): take the per-run `flock` →
reload the run from disk → budget admission → pick the next action (dispatch a
ready step, run a supervisor round, or finish) → write → release. Crash-safe: the
OS drops the `flock`, the run resumes from the JSON without a click. A watchdog
(`codx/junior/harness/watchdog.py`) restarts a dead worker.

### How you drive it

* **Tool** `orchestrator(action=…)` — `start` → `plan` → `add_step` → `status` →
  `retry_step` → `finish` (+ `pause`/`resume`/`stop`). Returns the `run_id`.
* **Tool** `delegate(tasks=[…])` — small fan-out without a full run.
* **Profile** `orchestrator` (`api/codx/junior/profiles/orchestrator.profile`,
  a *base* profile available in every project): tools `orchestrator`, `delegate`,
  project/atlas readers, `project_manager`, `create_task`; team
  `software_developer`, `analyst`, `reviewer`, `TaskManager`, `ProjectManager`.
* **REST** `/api/orchestration` — list / create (also `main_chat_id` to anchor an
  existing task) / detail / `pause` / `resume` / `stop` / `tick` / `steps`.
* **UI** — `HarnessView` (`?run=<run_id>&chat=<chat_id>`), the board (phases) and
  the run sprint (status pipeline), plus the ChatView **Agent** mode bar.
* **Worker guard**: a supervisor turn gets `orchestrator` but **not** `delegate`;
  a worker turn gets a baseline of project tools but **never** `orchestrator`
  (`SmolAgent._orchestration_tools_for_run`) → no recursive planning, finite tree.

### What it is **not**

Not a chat mode, not a second agent loop, not a queue/Celery: it reuses
`ChatEngine` + `SmolAgent` per step. It does not stream a long answer to you; it
publishes cards, run events and one delivery report.

---

## 3. Model B — the harness session (harness mode / the DSH-like workspace)

**One sentence:** a harness session **is one task chat** owned by the project and
executed by the `codx-junior` profile in `task` mode, with the closed-loop
contract (survey → reproduce → analyse → implement → test → verify → report)
appended to the first message; the UI is a lens over that chat, not a new store.

* `codx/junior/harness/sessions.py` composes existing pieces: `ChatManager`
  creates the chat, `TaskWorkspaceManager` gives it an isolated worktree and the
  branch diff, `prompts.py` carries the contract, `session_events.py` emits
  create/update/remove events.
* **No AI turn lives there:** the turn goes through the normal
  `codx-junior-chat` socket path, so streaming, cancellation, budget and crash
  recovery are the shared ones.
* `GET/POST /api/harness/sessions`, `…/{id}`, `…/{id}/prompt`,
  `…/{id}/run-now` (single-flight queue per session), `…/{id}/stop`,
  `…/{id}/merge`, `…/archive`.
* Required for it: the `codx-junior` profile and a git checkout; each session may
  run in a **worktree** or on the current branch (`workspace`).
* **It never splits a request.** If a session's chat *also* has a `run_id`
  (because the task was promoted to Agent mode), `HarnessStepFlow` /
  `HarnessTaskTable` render that run — that is Model A data shown inside the
  Model B screen, not Model B behaviour.

---

## 4. Which one do I use?

| Situation | Use |
|---|---|
| One ticket, one context, "fix this now, show me the diff" | **Model B** (harness session) |
| Work that needs several independent contexts, hours, money caps, "go away and finish it" | **Model A** (orchestration run) |
| A meeting/call where the team decides 5 follow-ups that each need real work | **Model A**, one run per follow-up (§5) |
| A quick parallel question during a channel chat | `delegate` (Model A's small sibling) |
| You want to *see* what the background is doing | `HarnessView` (Model A) / `HarnessModeView` (Model B) |

---

## 5. Channels and meetings — how the assistant hands work to the background runtime

### 5.1 In a channel chat (works today)

The assistant of a channel chat is a normal task chat under a profile that holds
the tools, so `orchestrator` / `delegate` are directly available: it calls
`orchestrator(action="start")`, then `plan`, and the background worker takes
over. Watch it with `GET /api/orchestration/{run_id}`, the run sprint, or the
`codx-junior-orchestration` socket event. Nothing else is needed.

### 5.2 In a channel **meeting** (two deliberate hops)

A meeting answer is **tool-less by design** — `codx/junior/meets/agents.py`:
*"the model runs without agent tools (`harness=False`): a meeting answer must be
fast and must not start writing code or opening browsers by itself. The actions
it proposes are materialised later, from the minutes."*

So delegation from a live call happens **through the minutes**, and the bridge is
already implemented:

```
meeting transcript
  → generate_minutes()                 # codx/junior/meets/agents.py:373
  → MeetActionItem{title, description, assignee, profile_name, run, scheduled_at}
  → MeetService.create_tasks()         # codx/junior/meets/service.py:945
      TaskManager.create_task(..., profiles=[item.profile_name], tags=[meeting, meet_id])
      if run or item.run: asyncio.create_task(self._run_task(meet, task.id))
  → ChatEngine/config turn of that task
  → (profile orchestrator) orchestrator(action="start") → run_id
  → OrchestrationWorker executes the steps in parallel, in background
```

**The contract to use:** an action item the meeting wants executed in background
must carry `profile_name: "orchestrator"` and `run: true`. The task exposes its
`run_id`, the run shows up as cards on the meeting board and in
`Run: <name>`, and the delivery report lands on the main task. Without
`profile_name` the item still becomes a task — it just runs as a plain chat
(Model B behaviour) instead of a run.

`channel_meeting(action="start")` creates the meeting from the channel with its
members (humans + profiles); `channel_summary` / `channel_resources` keep the
resulting `run_id`, task and doc pinned to the channel.

---

## 6. Health check — evidence collected 2026-12-03

### 6.1 Offline (deterministic, no AI, ~45 s)

```bash
cd api && python -m pytest tests/test_orchestration.py tests/test_orchestration_tools.py -q
# .......................................... [100%]
# 42 passed in 44.95s
```

Covers: run model + plan graph (cycles, merge, `ready_steps`), `RunStore`
atomic writes + `flock` exclusivity, budget admission, service transitions,
worker tick / recovery / stagnation, the `orchestrator` + `delegate` tools.

### 6.2 Live instance

```bash
curl -s 'http://localhost:19981/api/harness/status?codx_path=<project>'
```
```json
{"runtime_path":"/home/codx-junior/.codx-junior-runtime/codx-junior-1b7cd1b5fc/orchestration",
 "heartbeat_path":"…/orchestration/worker.json",
 "worker":{"present":true,"pid":113,"age_seconds":1.33},
 "worker_running":true,"active_runs":[],"active_run_count":0,
 "watchdog":{"running":true,"check_seconds":30.0,"stale_seconds":120.0,"cycles":636,"incidents":1,"restarts":0}}
```

```bash
curl -s 'http://localhost:19981/api/orchestration?codx_path=<project>'   # list, worker.present per run
curl -s 'http://localhost:19981/api/orchestration/7bbcd9d8-2f84-4000-8b99-190d242b4d4e?codx_path=<project>'
# → full plan: 12 steps, 11 done, board "Project channel", sprint "Run: Project channel M0"
```

Control plane state found on disk (`<codx_path>/orchestration/runs/`): **11 runs**
→ 6 `completed`, 2 `stalled`, 2 `stopped`, 1 `failed`; the audit journal
`.codx/harness/audit.jsonl` has **35 978** entries and is **appended live**
(last write during this verification). Conclusion: **Model A is functional** —
worker present and ticking, watchdog armed, read paths answering, suite green.

Known, honest caveats seen in that history:

* `stalled` runs with `stop_reason: "Reached 4 rounds"` — the supervisor round
  cap, not a fault; raise `max_rounds`/budget when planning a long objective.
* Two "harness smoke test" runs with 0 steps completed instantly — a smoke helper,
  not real work.
* One `failed` run left 3 steps `running` (process died mid dispatch); the cards
  are recoverable with `retry_step` + `resume`.
* A stale `.codx/orchestration/worker.json` (Nov 13) still exists in the project
  folder and can mislead: the live heartbeat is the **runtime** path above.

---

## 7. Naming — the inventory to rename (decision pending)

Nothing is renamed yet; this is the list to work from.

| Model | Current names in code | Notes |
|---|---|---|
| **A** (run/steps/stages) | `codx/junior/orchestration/`, `OrchestrationWorker`, `OrchestrationService`, `/api/orchestration`, tools `orchestrator`/`delegate`, profile `orchestrator`, `HarnessView.vue`, `/api/harness/audit`, `/api/harness/status`, `codx/junior/harness/watchdog.py`, `.codx/harness/audit.jsonl`, `docs/orchestration.md` | mostly consistent; only the *harness*\* observability surface is mislabelled |
| **B** (single session) | `codx/junior/harness/` (`sessions`, `prompts`, `session_events`), `/api/harness/sessions`, `HarnessModeView.vue`, `components/harness/mode/*`, `store/harness.js`, `utils/harnessMode.js`, `HarnessSessionService` | owns the bare word "harness" today |

Candidate directions (pick one pair, then apply across code/API/UI/docs):

1. **A = `orchestration` / B = `session`** — `Orchestration run` and `Coding
   session`. Cheapest rename: A is already called orchestration everywhere; only
   `HarnessView`, `/api/harness/audit|status` and `codx/junior/harness/watchdog.py`
   move under `orchestration`.
2. **A = `run` / B = `harness`** — `Run` (board-native, plan/steps) and
   `Harness` (one DSH-like coding session). Keeps the DSH word where the product
   story is, renames the runtime to the plain word the API already uses
   (`run_id`, `RunState`, `RunStore`).
3. **A = `swarm` / B = `harness`** — keeps "harness" for the single-agent loop and
   gives the parallel runtime a name that matches "many workers".

Whatever is chosen, these five names must move together or the confusion
returns: the REST prefix, the tool names, the profile name, the UI route/view
name and the doc filenames.

---

## 8. Related documents

* [`orchestration.md`](orchestration.md) — Model A, full design (authoritative).
* [`long-running-tasks.md`](long-running-tasks.md) · [`long-running-tasks-plan.md`](long-running-tasks-plan.md) — the original LRT drafts Model A replaced.
* [`orchestration-handoff.md`](orchestration-handoff.md) — handoff notes.
* `client/src/views/HarnessView.vue` (A) vs `client/src/views/HarnessModeView.vue` (B) — the docstrings are the UI-level contract.
