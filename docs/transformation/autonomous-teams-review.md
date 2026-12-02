# Autonomous teams — what exists, what is missing

| | |
| --- | --- |
| **Status** | Review + first increment delivered |
| **Date** | 2026-11-27 |
| **Baseline** | `9aeccf82c28c` (+ working tree) |
| **Question** | *"A team of profiles and users working together autonomously, contacting each other when needed; we define the tasks and the team works until they are finished. What do we have, what is missing, and how is it used?"* |
| **Companion** | [How to use autonomous teams](/features/autonomous-teams) (the operator document, with the business cases) |
| **Method** | Inventory by reading the implementation (`api/codx/junior/autonomy`, `api/codx/junior/ticketing`, `api/codx/junior/company`, `api/codx/junior/teams`, `api/codx/junior/tools`), the shipped docs and the test suite. Every "exists" row names the file that proves it. |

---

## 1. What we already have

The infrastructure is **not missing**: it is a set of runtimes that were built independently and were
never joined into one story.

| # | Element | What it gives a team | Where it lives | State |
| --- | --- | --- | --- | --- |
| 1 | **Actors (autonomous shifts)** | A profile with initiative: role (`coworker`/`manager`), boards, cadence, weekly availability, per-shift and per-day budget, `dry_run`, `board_only` policy | `api/codx/junior/autonomy/` (`models.py`, `service.py`, `worker.py`, `prompts.py`, `store.py`); `api/codx/junior/api/autonomy.py`; `autonomy_management` tool | Shipped |
| 2 | **Shift cards + ledger** | One card per shift with a `## Shift report` and a stop reason; machine ledger in `.codx/autonomy/state.json` | `autonomy/service.py`, `autonomy/store.py` | Shipped |
| 3 | **Board-native work** | The shared memory: task = unit of work, `wake_at` = alarm clock, comments = conversation, assignees, priority, progress | `project_manager` / `create_task` / `schedule_task` tools; `api/codx/junior/api/kanban.py` | Shipped |
| 4 | **Teams** | Named group of profiles under a lead, roster with role + responsibility, charter, `team_context` composition | `api/codx/junior/teams/team_manager.py`, `api/codx/junior/model/team.py`, `team_management` / `team_context` tools | Shipped |
| 5 | **Delegation** | Run N self-contained asks in isolated subagents inside one turn (`wait=true` returns results) or as a durable run (`wait=false`); each is a visible card | `delegate` tool, `api/codx/junior/api/orchestration.py` | Shipped |
| 6 | **Orchestrator** | Durable board-native run: objective → step cards with dependencies → workers execute → supervisor round verifies, with budget and `max_rounds` | `orchestrator` tool, `api/codx/junior/api/orchestration.py` | Shipped |
| 7 | **Autonomous tickets** | A request one project places on another; the target implements it with its own agent loop and a **validation gate** it cannot skip | `api/codx/junior/ticketing/autonomy.py`, `ticket_create` / `ticket_update` / `ticket_autonomy` | Shipped |
| 8 | **Company layer** | Org units, hybrid teams of **users and profiles**, projects, missions dispatched to orchestration, autopilot with budget gates | `company_management`, `company_ticket`, `api/codx/junior/api/company.py` | Shipped |
| 9 | **Human ↔ agent conversation** | Team channels (optionally mirrored to Slack/WhatsApp) backed by topic chats, DMs, `@mentions`, notifications | `api/codx/junior/api/teams.py`, `api/codx/junior/api/chat.py`, `team_tools.py` | Shipped |
| 10 | **External humans** | Outreach request → waiting state → answer → resume, with a global contact directory; email + manual relay implemented | `api/codx/junior/model/external.py`, `docs/features/external-actors.md` | MVP |
| 11 | **Gates** | CISO audit and command gate, QA gate, quality guardians, harness audit trail | `security_*`, `qa_*`, `quality_*` tools | Shipped |
| 12 | **Scheduling vocabulary** | `wake_at` (`+2h`, `3 hours`, ISO), recurrence (`every friday at 12:00`, `non-working-hours`), which the worker re-arms after each run | `autonomy/models.py` `parse_when`, `autonomy/recurrence.py`, `schedule_task` | Shipped |

**Verdict on (1): the parts exist and are individually tested.** `api/tests/test_autonomy.py` already
locks the budget gate, the day ledger, agenda durability, schedule fail-closed, board-only filtering and
stale-card recovery.

## 2. What was structurally missing: the team inside the shift

The gap was not a runtime, it was **a missing edge between two runtimes**.

`ActorService._execute` built the shift prompt from the actor, its boards and its agenda. The prompt
never named another agent. `TeamManager` knew the roster, the shift did not — so:

* an actor could not **hand work to a colleague**: it had no idea which board would wake whom;
* an actor could not **escalate to a person**: the only written rule was *"Do not ask questions: no
  human will answer during the shift"*, with no replacement route;
* the roster a human wrote in `.codx/teams/<Name>.team` (role, responsibility) had **zero effect** on
  autonomous behaviour: it was documentation.

The mechanism to contact a teammate did exist (a task created on a board a teammate owns *is* its
agenda), but it was implicit and undiscoverable from the model's point of view.

### Delivered in this increment

| File | Change |
| --- | --- |
| `api/codx/junior/autonomy/prompts.py` | New `## Your team` section, built by `build_team_section` / `describe_teammates`, listing teammates with role, the boards that address them and the responsibility they own — plus the **contact protocol** (dated task hand-off, card conversation, `delegate`, `ticket_create`, human escalation with `wake_at`). Roster capped at `MAX_PROMPT_TEAMMATES` with the remainder counted. Dry runs get none of it (they cannot contact anybody). |
| `api/codx/junior/autonomy/service.py` | New `ActorService.teammates(actor)`: merges the **teams that link the profile** (`TeamManager.teams_linking_profile` → role, responsibility, team name) with the **project actor catalogue** (→ the boards each teammate owns), de-duplicated and sorted; `_watched_text` renders the hand-off addresses. Never raises: a corrupt team file degrades to the catalogue instead of failing a shift. Called once per shift in `_execute`. |
| `api/codx/junior/autonomy/constants.py` | `MAX_PROMPT_TEAMMATES = 6` (the roster is context, not a report). |
| `api/tests/test_autonomy.py` | Six tests: roster + protocol in the prompt, alone-still-teaches-escalation, cap + remainder count, dry-run exclusion, merge of team roster with the actor catalogue (role/responsibility/boards/self-exclusion), and broken team file degradation. |

Why this shape and not a new `message_teammate` tool:

* the board is already the audit trail, the wake mechanism and the UI — a second transport would need
  its own persistence, its own permissions and its own "unread" semantics;
* `wake_at` already gives the sender a **correlation point** (the card id) and the receiver an agenda
  entry, with no blocking wait and no new failure mode;
* it works today with zero migration, so the documentation can describe a system that runs.

## 3. What is still missing

Sized against the same baseline. "Blocks" is what a customer notices when it is absent.

| # | Gap | Blocks | Smallest useful fix | Size |
| --- | --- | --- | --- | --- |
| G1 | **No reply correlation on a hand-off.** The giver creates a card and moves on; nothing guarantees a return path. The receiver's `## Shift report` lives on *its* desk, not on the card the giver watches. | "Did my hand-off get done?" forces the giver to poll with its own `wake_at`. | `handoff` envelope on the card (`meta.handoff = {from, card, expects, due}`) + the receiver must comment its outcome on the origin card before closing; the giver's agenda surfaces "hand-offs awaiting an answer". | M (3-4 d) |
| G2 | **No "who is waiting on whom" view.** The waiting graph exists only inside cards a human has to open one by one. | A manager cannot see a stalled team; the autonomous team is opaque exactly where it matters. | Actors panel section: per actor `waiting_on` / `blocking` derived from open cards with an unanswered hand-off; one REST read for the UI. | M (3 d) |
| G3 | **Budgets are per actor, never per team or per objective.** Four actors × 20/day can spend 80 with no single number to approve. | The business case cannot be costed: "the support team costs at most X/day" is not expressible. | `team_budget_cxjcoins` + `team_daily_budget_cxjcoins` resolved from the team definition, checked in the same pre-turn gate as the actor budgets (union of the linked teams). | S-M (2 d) |
| G4 | **Humans are not woken.** A card assigned to a user produces a notification; nobody re-asks, nothing escalates, no SLA. | The human gate silently stalls and the agent's next shift re-reads an unanswered card forever. | Escalation ladder on the card: `assigned → reminder after X → reassign/notify after Y`, evaluated by the actor's shift, plus a `/api` inbox read for the UI. | M (3 d) |
| G5 | **A team's charter is not injected into a shift.** `team_context` composes it on request; the actor prompt uses only its own standing orders. | Two members of the same team can hold different versions of the team's method. | Append the composed team charter (clipped) to `instructions` when the actor belongs to a team. Small, same file as this increment. | S (1 d) |
| G6 | **Delegation has no return path across turns.** `delegate(wait=false)` is durable but reports to its own card; the caller is not woken by the result. | Long delegated work is invisible to the delegator. | On subagent completion, create a wake-up card on the caller's desk (`wake_at=now`) — one hook in the delegation runner. | S-M (2 d) |
| G7 | **No authority / approval matrix.** A card can be produced and approved by the same actor, and no entitlement says who may spend or merge. | Regulated customers cannot adopt it; "review" is a convention, not a rule. | Roles → allowed actions map on the team, enforced in the tool layer (like `board_only` already is), plus maker-checker on the approval column. | L (1-2 w) — already scoped in `autonomous-company-roadmap.md` §Authority |
| G8 | **Agenda does not distinguish "assigned to me" from "on my board".** | Two actors watching one board both work the same card. | Filter `collect_tasks` by assignee/actor ownership marker before the agenda slice. | S (1 d) |
| G9 | **No team metrics.** The ledger has cost and stop reasons per actor; there is no cycle time per hand-off, no rework rate, no utilisation. | The business cases cannot be invoiced or improved. | Derive from card transitions already stored (created → moved → closed) + a small report per team. | M (2-3 d) |

### Rule out (checked, not a gap)

* **"There is no way for agents to talk."** The transport exists: a dated task on an owned board, a card
  conversation, `delegate`, `ticket_create`, outreach. What was missing was that the model did not
  *know* it — fixed here. A separate messaging tool would duplicate the board, not add a capability.
* **"No autonomous execution engine."** It exists twice (actor shifts, orchestration runs) and both are
  budget-gated and restart-safe.
* **"Cross-project work needs a human."** `ticket_autonomy` already runs the target side to green.
* **"External people cannot be asked."** Email + manual relay outreach is implemented.

## 4. Recommended build order

| Priority | Items | Exit criterion |
| --- | --- | --- |
| **P0 — make the team legible (1 week)** | G5, G8, G1 | A team of 3 actors can take a card from intake to done across boards, and the origin card shows the outcome without a human asking. |
| **P1 — make it governable (1.5 weeks)** | G3, G2 | One number per team per day is approvable; a stalled hand-off is visible on a screen in under 10 seconds. |
| **P2 — make it adoptable (2-3 weeks)** | G4, G6, G9, G7 | A customer can be promised: a human gate with an SLA, delegated work that reports back, and a cost/cycle-time report per team. |

## 5. Non-goals

* A **second communication channel** between agents (chat bus, agent DMs): boards are the medium.
* **Self-assigned authority** for agents: money-, merge- and customer-facing decisions stay a human
  gate until G7 lands.
* **Unbounded autonomy**: no configuration ships without a `daily_budget_cxjcoins` and a schedule.

## 6. How to verify

```bash
cd api && pytest tests/test_autonomy.py -q     # 26 passed
cd docs && npm test                            # site integrity: the new pages are linked and reachable
```

To read the real prompt of a live actor, ask in a chat: *"Print the `## Your team` section of the shift
prompt of `ciso`"* — it lists the roster, the boards that address each teammate and the contact rules.

## Related

* [Autonomous teams](/features/autonomous-teams) — the operator guide and the business cases.
* [Autonomous agents (actors)](/features/autonomous-agents) — the declaration, the shift, the budgets.
* `autonomous-company-roadmap.md` — the company-level layers (strategy, capital, governance, authority,
  rhythm); G7 is the subset that this team-level story needs.
* [External actors and outreach](/features/external-actors) — reaching a person outside the company.
