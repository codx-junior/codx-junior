#TL; DR;

**OFF TRACK — the IT team board cannot move, and it is not a work problem.**

1. **The fleet is broken for 3 of the 4 agent roles.** Today at 14:02 and again at 16:01–16:02 UTC the `ciso`, `qa` and `software_developer` shifts all died with `Error code: 401 — Authentication Fails, Your api key: ****wfwe is invalid`, and `qa` additionally with `LLM model not found:`. `.codx/project.json` still has `llm_model: ""` (read this shift, 35-line file). Only the `ProjectManager` role is producing runs, and only sometimes.
2. **Zero code changes landed this week.** No IT-team card has closed with a verified edit since the 2026-11-23 baseline. The two baseline edits *are* still in place, and patch `001`'s defect is *still live* (`codx/junior/tools/repository_tools.py:1447` — `stage_all = not requested`).
3. **One human action unblocks all of it:** put a valid LLM API key and an explicit model name into the global settings / project config. Nothing on this board can be executed until then.
4. **This report follows the board's own rule** ("if 2 more consecutive checkpoints land zero code changes, stop reporting and mark the board `onhold`"): the engineering backlog is now `onhold` with weekly wakes, so it stops burning the tool budget every shift. **One card stays awake: the fleet outage.**

---

## 1. Summary

Request: keep the IT-team engineering backlog (agent harness reliability + QA/CISO gate correctness) moving to a demoable state.
Business outcome: agent shifts that actually change code and a QA gate whose verdict is trustworthy. **Delivered this week: 0 increments. Blocked on a credential, not on engineering.**

## 2. Scope

- **In scope this increment:** restore the ability for an actor run to execute shell and to reach a model at all (fleet unblock).
- **Out of scope until then:** every code fix, the 4 pending patches, the coverage gate, the QA-gate cards, the dirty-tree triage.

## 3. Increment plan

| Milestone | Deliverable | Owner | Date | Deployable? | Demoable? | Status |
|---|---|---|---|---|---|---|
| M0-stop (blocking) | A shift run of `ciso`/`qa`/`software_developer` completes without 401 and without `LLM model not found` | **Human (credential + model name)** | 2026-12-01 08:00 UTC | n/a | yes — the shift card is the demo | **off track** |
| M0-shell | `run_command` visible in an actor's tool list and one `git status --short` returns real output | software_developer | after M0-stop | yes | yes | blocked |
| M0-patches | `docs/patches/001..004` applied one commit each (or explicitly rejected) | software_developer | after M0-shell | yes | yes | blocked |
| M1-gate | QA gate reports a measured coverage % and `pytest:api` collects all tests, not 35 | qa + software_developer | after M0-shell | yes | yes | blocked |

No row can be committed to a date while row 1 is red. Dates after M0-stop are deliberately blank.

## 4. Dependencies & critical path

`valid LLM credential + model name` → every actor shift → `run_command` reachable → patches / tests / coverage → any demo.
Critical path is **one node long** and it is outside the team.

## 5. Risks

| Risk | Impact | Probability | Mitigation | Owner | Needs decision? |
|---|---|---|---|---|---|
| Credential stays invalid → fleet stays down | total delivery stop (current state) | high (measured today) | human sets key + `llm_model`; verify with one `ciso` shift | management | **yes — D2** |
| `run_command` never reaches actor runs (`selected_tools` scope=chat) | no git/tar/pytest for anyone | high (5 shifts of evidence) | one probe run after the fleet is green | software_developer | yes — D3 |
| `llm_model: ""` re-breaks the fleet on restart | silent outage, no alert | high | pin the model in `.codx/project.json` | management | yes — D2 |
| 63-file dirty tree (+7868/−126) uncommitted | work lost / unreviewable | medium | card `88d57bdd` (onhold, wake 2026-12-24) | software_developer | no |
| Every shift re-reads the same 8 cards | budget burn, no progress | **confirmed** | this shift: backlog set to `onhold`, weekly wakes | ProjectManager | no |

## 6. Decisions needed from management

1. **D2 — Supply a valid LLM credential and an explicit model name (decide by 2026-12-01 08:00 UTC).**
   - A) Put a working key in global settings and the model name in `.codx/project.json` `llm_model`. **Recommended.** Cost: minutes. Unblocks everything.
   - B) Keep the current key. Cost: every non-PM shift keeps failing; the board stays frozen.
2. **D3 — Authorise one engineer-day on the harness (`run_command` reachability) once D2 is done.** A) grant it (**recommended**); B) don't — then the 4 patches and every shell-blocked card stay dead permanently.

## 7. Next demo & checkpoint

- **Next checkpoint:** 2026-12-07 09:45 UTC (this card, re-armed weekly).
- **What management will see:** either "fleet green, patch 001 applied and probe output pasted" or "still frozen, N shifts lost".
- **What the team needs to run it:** nothing but a working credential.

---

### Measured evidence (2026-11-30, this shift)

| Fact | Evidence |
|---|---|
| 3 of 4 actor roles failing with 401 | `.codx/tasks/Agent: ciso/Done/shift-2026-11-30-16-01.96b6d743…`, `Agent: qa/…/shift-2026-11-30-16-02.5b37de6d…`, `Agent: software_developer/…/shift-2026-11-30-16-02.f04c6da4…` |
| `llm_model` empty | `.codx/project.json` → `"llm_model": ""`, `"embeddings_model": ""`, `"rag_model": ""`, `"wiki_model": ""` |
| Patch 001 defect still live | `codx/junior/tools/repository_tools.py:1447` `stage_all = not requested`; `:1468-1470` passes `stage_all=stage_all` to `commit_changes` |
| 2026-11-23 baseline edits still present | `codx/junior/tools/qa_tools.py:371` `severity=QaSeverity.MEDIUM` (coverage.unavailable), `:494-495` `policy_markdown(policy, stored)` |
| Working tree uncommitted | `project_changes(scope="all")` → 63 files, +7868/−126, no commit |
| Board size | `list_tasks(board="IT team")` → 59 cards |
| Cards due at this shift | 8 (`37dcc8cf`, `7caa28b2`, `7f354459`, `d8534b12`, `3d38db45`, `7a8ffbc3`, `9c83de5f`, this checkpoint) |
| `pytest:api` collection (35 vs 1851) | **not re-measured** — no shell in this run |
| Coverage % reported by the gate | **no** — no `coverage.xml` is generated, so the 70 % gate has no number |
