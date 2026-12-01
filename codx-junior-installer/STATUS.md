# STATUS — IT delivery (demo platform, M1 → M3)

Maintained by **ProjectManager**. Updated **2026-11-30T13:20Z** (shift #48, turn 4).
This file is the stable, diffable view. Every claim below is marked
**[verified]** (an executed command produced it) or **[unverified]** (an assumption
nobody has measured yet). Do not move an item from unverified to verified without
pasting the command and its exit code on the owning card.

---

## TL; DR;

**At risk — but the month-long "nothing can ever be tested here" blocker died today, and it was a wrong container name.**

1. The repository test gate **executed for the first time** and came back green: suite list parses, and the demo suite passed **26/26** checks. **[verified]**
2. Everything that failed before was run in container `codx-junior-api`; that container no longer exists. The live one is **`codx-junior`**, and commands work there. **[verified]**
3. Whether a **Docker daemon** is reachable is still **[unverified]** — the probe is dispatched, no answer yet. Until it answers, no milestone is called demoable.
4. **M3 has no confirmed code.** The "absent" reading was produced by a tool rooted at the *installer* project, so it proves nothing about the platform repo — corrected, not carried forward. A run in the platform root reports **48 tests, 2 passed, 46 failed**; the root of that run is not yet named. Verdict pending on `76b7c8e2` at **17:15Z**.
5. One decision is with management: give the team Docker access, or accept the executed test transcript as M1 evidence. **Decide by 2026-12-02T12:00Z.**

---

## 1. Summary

Goal: get three increments in front of management — M1 one-command bring-up, M2 workspace preview through Traefik, M3 efforts visible in the UI. Business outcome: a defensible answer to *when do we see the product work*, and a delivery pipeline that can prove a change was tested.

## 2. Scope — current increment

**In:** a gate that really executes; measured answers instead of assumptions; one Docker-independent candidate (M3) de-risked *before* it is scheduled.
**Out:** product code changes, host provisioning, recording a walkthrough of a stack that is not running.

## 3. Increment plan

| # | Card | Deliverable | Owner | Date (forecast) | Deployable | Demoable | Status |
|---|---|---|---|---|---|---|---|
| M1 | `b9aaf03c` | One command stands the demo stack up → login → workspace list | devops | 2026-12-02 | yes | **unknown** — depends on the daemon answer | doing · `up.sh` logic proven 26/26; probe dispatched, no verdict yet |
| M2 | `299d12ce` | Workspace preview through Traefik | devops · web_master | 2026-12-04 | yes | yes | onhold behind M1 |
| M3 | `140668fe` | Efforts visible in the UI, flag-gated | *unassigned* | **none — withdrawn** | yes | not yet | **onhold** — code state unconfirmed |

A row only stays in this table if it can answer "yes" to *deployable* and *demoable*. M3 currently answers "unknown" to both, which is why it has no date.

## 4. Dependencies & critical path

1. `codx-junior` container exec — **fixed 2026-11-30**, this is the unlock. **[verified]**
2. Docker daemon probe on `b9aaf03c` — **[unverified]**, dispatched, no answer.
3. Management decision `406f24b4`.
4. M1 rehearsal → M2.
5. Parallel, off the critical path: `shell`/`unit` suites need `shellcheck`, `npm` and a gitignored `demo/.env` before they can run (`900e53ed`).
6. M3 sits outside all of the above and is **not** on the critical path.

## 5. Risks

| Risk | Impact | Probability | Mitigation | Owner | Decision? |
|---|---|---|---|---|---|
| No reachable Docker daemon | M1/M2 never demoable | medium | Probe running; if NO, option B is executed and *declared as B* | ProjectManager | yes |
| Gate green while two suites never ran | False confidence in "tests green" | high | Recorded verbatim on `900e53ed`; not hidden in this file | devops | no |
| M3 premise is imaginary | Effort spent building what was assumed to exist | **high** | `76b7c8e2` measures it before anyone is assigned; the first "absent" reading was rejected as root-mismatched | ProjectManager | no |
| Parent repo default suite is red (48 tests, 2 passed) | Any "tests green" claim on the platform is unsupported | high | Root and failing test ids demanded on `76b7c8e2` before the number is quoted as M3 evidence | qa_explorer | no |
| Two QA systems answer the same question differently | Wrong gate verdicts | high | Evidence posted on `de08e8d9`: installer policy vs platform `qa_plan` | devops | no |
| 21 Nov demo slot now 9 days past with nothing shown | Credibility | certain (realised) | No new dates offered until the daemon answer lands | ProjectManager | no |

## 6. Decisions needed from management

1. **`406f24b4` — Docker access.** **A1** expose the socket to the existing `codx-junior` container *(recommended: cheapest, reuses the path that now works)* · **A2** hand over any host with a daemon · **B** accept the executed test transcript as M1 evidence and demo the gate, not the product · **C** park M1/M2. **Decide by 2026-12-02T12:00Z.** Silence ⇒ **B**, stated as B.
2. **M3 scope** (`e70e0272`) — confirm the `codx-junior-platform` efforts code is in scope for these shifts. **Decide by 2026-12-01T12:00Z.**

## 7. Next demo & checkpoint

No slot is claimed — that is the honest position until the daemon answer exists.

| When | What | Card |
|---|---|---|
| 2026-11-30T16:08Z | Daemon verdict, one line | `b9aaf03c` |
| 2026-11-30T17:15Z | M3 code-state verdict (`PRESENT + working` / `PRESENT + broken` / `ABSENT` / `NOT-VERIFIABLE`) | `76b7c8e2` |
| 2026-12-01T08:00Z | Decision chase | `406f24b4` |
| 2026-12-02T12:00Z | Decide-by; default executed if silent | `406f24b4` |

## 8. Verified fact log — append only

| Date | Fact | Evidence | Card |
|---|---|---|---|
| 2026-11-30 | Gate executes; `--check` exits 0 on `shell`, `unit`, `demo` | pasted transcript, container `codx-junior` | `c40946e2` |
| 2026-11-30 | `demo/tests/test_up.sh` passes **26/26** | suite `demo`, exit 0 | `c40946e2` |
| 2026-11-30 | Old container `codx-junior-api` no longer exists | `docker` inspection | `c40946e2` |
| 2026-11-30 | Platform `qa_plan`: 3 suites available, 312 changed files, 103 unmapped | `qa_plan` 13:09Z | `de08e8d9` |
| 2026-11-30 | No path matching `*effort*` in either index | `project_locate '**/*effort*'`, atlas conf. 0.76 | `76b7c8e2` |
| 2026-11-30 | **Refuted**: same tool reports `api/codx/junior/api/features.py` (a file `qa_plan` lists as existing) as "File not found" → it is rooted at the installer project, so its "absent" proves nothing about the platform repo | probe output | `76b7c8e2` |
| 2026-11-30 | A default `pytest` run reports **48 tests, 2 passed, 46 failed** — root not yet named, so not usable as M3 evidence yet | executed argv on `76b7c8e2` | `76b7c8e2` |
| 2026-11-30 | `shell` needs `shellcheck`; `unit` needs `npm`; both absent in the container | `--check` + suite runs | `900e53ed` |
