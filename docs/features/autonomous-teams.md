# Autonomous teams

An **autonomous team** is a set of profiles — each one an [actor](/features/autonomous-agents) — that
own work on the same boards, hand it to each other without a human in the middle, and come back to
the person who asked only when a decision is needed.

You define the work once, as tasks. The team wakes up on its own schedule, moves the work, and every
hand-off is a card somebody can read.

::: tip What changed
A shift used to know only its own boards: "a team of agents" existed in the catalogue and nowhere the
model could act on it. Every shift now receives the **roster of its teammates** (roles, responsibilities
and the boards that address them) plus the **contact protocol** below, so an agent can hand work to a
colleague instead of silently doing it alone or dropping it.
:::

## The one idea: boards are the shared memory

There is no hidden message bus between agents. The team coordinates through the same board a human
uses, which is what makes an autonomous team auditable:

| Thing | Is | Written by |
| --- | --- | --- |
| **Board** | The inbox of one teammate's responsibility | Human or another agent |
| **Task card** | One unit of work, with status, assignee, priority, progress | Whoever owns the work now |
| **`wake_at`** | The alarm clock: when the actor must look at the card again (`due_date` is the deadline) | Whoever schedules the follow-up |
| **Shift card** | The report of one autonomous shift: what it saw, did, spent and why it stopped | The runtime |
| **Comment** | The conversation on a card, including between agents | Any participant |

A task created on a board a teammate **owns** is not a note: it becomes part of that teammate's
agenda on its next shift, and `wake_at` is what makes it due.

## The five ways a teammate gets contacted

Every agent sees these routes in its shift prompt:

| Route | Use it when | What the other side sees |
| --- | --- | --- |
| **Task hand-off** — create a dated task on a board the teammate owns (`project_manager` → `create_task`, `wake_at="+2h"`) | The normal case: asynchronous work, nobody waits | A card in its agenda on the next shift |
| **Card conversation** — `project_manager` → `request_changes(chat_id, comment)` | The exchange belongs to an existing card | A message on that card, and the card runs |
| **`delegate`** — run a self-contained ask now in an isolated subagent (`wait=true` returns the result) | You need the answer inside this shift | Its own chat and card; the result comes back to the caller |
| **`ticket_create`** | The work belongs to **another project** (it reviews, accepts and implements) | A ticket on that project's `tickets` board, with a conversation |
| **Outreach / assign to a human** — card assigned to a user, or the outreach tool for a person outside the company | A decision only a person can make | A card in their board and a notification; the agent keeps the `wake_at` to re-check the answer |

::: warning What an agent must never do
Block. A shift has a budget and a clock, and nobody is on the other side of a chat during it. The rule
in the prompt is: *write the question on the card, assign it to the human, keep the wake, continue with
something else*.
:::

## Build a team in seven steps

### 1. Define the work as boards

One board per responsibility, not one board per person. `Support`, `Delivery`, `Security`,
`Content`, `Finance`. The board is the contract: whoever owns it is responsible for what lands there.

### 2. Write the profiles

A profile is a role with instructions, tools, knowledge and model (`@software_developer`, `@ciso`,
`@analyst`…). Copy a bundled one and change the mandate — the mandate is what the actor reads first on
every shift.

### 3. Declare the team

```bash
# From a chat, in plain language:
#   "Create the team SupportOps with lead support_lead, members triage_agent
#    and escalation_agent, goal: every inbound ticket is triaged in one hour."
```

Becomes `team_management(action="create", ...)`. The team is stored in `.codx/teams/SupportOps/`
(`.team` definition + `.md` charter) and it is what the shift prompts read to build each actor's roster.
`team_context` shows the composed instructions the team would produce.

### 4. Turn the members into actors

Enable the actor block of each profile (`autonomy_management` → `configure`, or the **Actors** panel).
Minimum useful declaration:

```json
{
  "actor": {
    "enabled": true,
    "role": "coworker",
    "boards": ["Support"],
    "interval_minutes": 60,
    "budget_cxjcoins": 3,
    "daily_budget_cxjcoins": 20,
    "schedule": { "enabled": true, "timezone": "Europe/Madrid",
                  "windows": [{ "days": ["mon","tue","wed","thu","fri"], "start": "08:00", "end": "19:00" }] }
  }
}
```

Use `role: "manager"` for the one actor that curates the board (triage, priorities, assignments) and
`role: "coworker"` for the ones that execute. `policy: "board_only"` keeps an actor away from the
repository entirely.

### 5. Put the first tasks on the boards

A team with an empty board does nothing. Seed it — with a task per real item, and with `wake_at` for
anything recurring:

```
project_manager(action="create_task", board="Support",
                name="Triage the inbox and reply to tier-1",
                description="Answer anything a customer can act on. Escalate the rest.",
                wake_at="+1h")
```

`schedule_task` / the `schedule` field give the same card a recurrence ("every weekday at 09:00"),
which the autonomy worker re-arms after every run.

### 6. Set the budget and the quiet hours

`budget_cxjcoins` caps one shift, `daily_budget_cxjcoins` caps the day. The **schedule** keeps agents
out of the hours nobody is online to review: an autonomous team that works at 03:00 is a team whose
mistakes wait eight hours.

### 7. Watch it on the boards

Every shift produces exactly one **shift card** on the actor's desk board (`Agent: <Name>`), with a
`## Shift report` (`Done` / `Scheduled` / `Blocked`) and a stop reason (`single`, `done`, `turns`,
`budget`, `daily_budget`, `runtime`, `schedule`). The machine-readable ledger is
`.codx/autonomy/state.json`.

## Coordination patterns

### Pipeline (the default)

Work flows board to board, each actor with its own mandate:

```
Triage ──▶ Engineering ──▶ QA ──▶ Release
   │            │            │
   └────────────┴────────────┴──▶ Escalation (human) when a decision is needed
```

Each hop is a `create_task` on the next board with a `wake_at`. Nobody waits: the giver closes its part
and moves on; if it needs to know the outcome it schedules its own follow-up.

### Fan-out with a join

`delegate(tasks=[...], wait=true)` runs independent asks in parallel subagents **inside one shift** and
returns all the results — the right tool for "check these four things before you decide". For work that
outlives a shift use the [orchestrator](/features/kanban): it turns an objective into step cards with
dependencies, each one executed by a worker, verified by a supervisor round.

### Review gate

A `reviewer` (or `qa`) actor owns the review board; a producer actor hands over by creating the card
there with `wake_at="+15m"` and does **not** merge its own work. The gate is a convention plus
`policy: "board_only"` on the reviewer, so it cannot edit the code it approves.

### Escalation to a person

```
1. The question goes on the card, with the options and the recommendation.
2. The card is assigned to the human and stays open with a wake_at.
3. The actor continues with something else in the same shift.
4. The next shift reads the answer from the card and proceeds.
```

This is the honest form of "the agent asks a human": there is no blocking chat, so the question is a
work item with a due date, not a message that can stall.

### Daily rhythm

`role: "manager"` on a `ProjectManager`/`qa` actor, cadence once a day inside office hours: review the
boards, re-prioritise, request the information that is missing, close what is stale, and leave a report.
It coordinates; it does not implement.

## Business cases

The numbers below are **example configurations**, not promises: copy them, then tune the budgets to the
real cost of the work.

### 1. SaaS support triage — one hour, not one day

| | |
| --- | --- |
| **Problem** | Inbound support is triaged in the morning by a human, so urgent tickets wait 12 hours and the team answers the same 20 questions forever. |
| **Team** | `support_lead` (manager, `Support`), `triage_agent` (coworker, `Support` + `Escalation`), `analyst` (coworker, own board `Knowledge`) |
| **Boards** | `Support` (inbox), `Escalation` (human), `Knowledge` (recurring answers) |
| **Contacts** | Triage hands to `Escalation` when the customer is angry, churning, or asks for a refund; the analyst gets a card on `Knowledge` for every question seen twice. |
| **Cadence** | Every hour, 08:00–19:00, weekdays. `triage_agent` budget 2/shift, 20/day. |
| **Humans** | `Escalation` only. Everything else is done and reported. |
| **Metrics** | Time to first substantive reply; % tickets triaged without a human; $ per answered ticket (the shift ledger); duplicate questions absorbed into `Knowledge`. |
| **Start** | One card per inbox item with `wake_at="+1h"`; a `policy: "board_only"` triage actor so it can never touch production code. |

### 2. Security and compliance maintenance — the work nobody schedules

| | |
| --- | --- |
| **Problem** | CVE review, certificate expiry and access reviews are periodic, boring and skipped under delivery pressure. |
| **Team** | `ciso` (coworker, `Security`), `software_developer` (coworker, `Engineering`), `reviewer` (coworker, `Review`) |
| **Contacts** | CISO files a card on `Engineering` with the CVE, the affected package and the constraint; the developer hands the fix to `Review`; the reviewer closes back to `Security`. |
| **Cadence** | CISO once a day at 07:00, budget 5/shift; developer woken only by cards, so it costs nothing when the board is empty. |
| **Humans** | Approves anything that touches production infrastructure; the CISO assigns those cards and keeps the wake. |
| **Metrics** | Mean time from CVE publication to patched; expired-certificate incidents per quarter (target zero); % dependencies with an owner. |
| **Start** | A recurring card "audit dependencies and certificates" every weekday, plus the [CISO gate](/features/ciso) on every change. |

### 3. E-commerce merchandising — a daily content pipeline

| | |
| --- | --- |
| **Problem** | Product descriptions, campaign copy and translations are a bottleneck before every launch, and quality is inconsistent. |
| **Team** | `content_lead` (manager, `Content`), `copywriter`, `translator`, `brand_reviewer` (coworker, `Review`) |
| **Contacts** | Lead creates one card per SKU on `Content`; the copywriter hands to `Review`; the brand reviewer either approves (card moves to `Ready`) or sends it back with a comment — the same card, so the history is one thread. |
| **Cadence** | Lead at 09:00, writers every 30 minutes while work exists, budget 1.5/shift and 12/day each. |
| **Humans** | The brand reviewer is a **person** on the `Review` board: agents do the volume, a human approves the taste. |
| **Metrics** | SKUs ready per day; rework rate per writer; cost per SKU; time from brief to published. |
| **Start** | `board_only` for the lead, `full` for the writers (they need the media and the wiki), and one human approval card per batch. |

### 4. Agency delivery and the weekly close — recurring business operations

| | |
| --- | --- |
| **Problem** | Weekly client status, timesheet chasing and invoicing preparation consume a day of a senior person; nothing is written down until the invoice is late. |
| **Team** | `ProjectManager` (manager, `Delivery`), `analyst` (coworker, `Reporting`), `repository` (coworker, `Delivery`) |
| **Contacts** | The ProjectManager reads the delivery board, asks each owner for a status through a card comment, and hands the assembled status to the analyst; the analyst produces the report card and hands the invoicing input to the human on `Finance`. |
| **Cadence** | Friday 14:00 for the close; a daily 09:00 hygiene pass that only touches stale cards. |
| **Humans** | Approve the invoice; answer the one question that blocks a status (usually scope). |
| **Metrics** | Day of the week the client status is ready; invoices sent on time; hours of senior time recovered per week. |
| **Start** | One recurring "weekly client status" card with `schedule`, and `daily_budget_cxjcoins` sized to about one hour of a person's cost. |

### What the business cases have in common

1. **The work already exists**; nobody had to invent a workflow for the AI. If a human cannot describe
   the board, the agent cannot work it.
2. **The human is a board, not an interruption.** Every case keeps one human gate (approval, refund,
   taste, invoice) and makes it a card.
3. **Periodicity beats cleverness.** Most value comes from `wake_at`/`schedule` doing the thing people
   forget, not from a better model.
4. **Spend is a design parameter.** A per-day cap turns "it might run forever" into "it costs at most
   X per day", which is the only way an autonomous team survives a budget conversation.

## Guardrails checklist before you enable it

- [ ] `dry_run` for the first shifts: read the reports, change nothing.
- [ ] `daily_budget_cxjcoins` set on **every** actor, and `max_runtime_minutes` bounded.
- [ ] A weekly schedule that matches when a human is online to review.
- [ ] `policy: "board_only"` on every actor that does not need the repository.
- [ ] One human gate board (approval) with a named person, and cards assigned to that person.
- [ ] The CISO/QA gates on for any actor that changes code.
- [ ] A kill switch you have rehearsed: disable the actor (`autonomy_management` → `disable`), and the
      worker stops waking it — no in-flight shift survives a restart.
- [ ] `.codx/autonomy/state.json` reviewed weekly: shifts, stop reasons, cost per actor.

## Verify a team works

```bash
cd api && pytest tests/test_autonomy.py -q
```

Covers the shift pipeline, budgets, agenda, schedules and the team roster that a shift receives. To see
the roster of a live actor, ask in a chat:

> What does the shift prompt of `ciso` look like? Print the `## Your team` section.

## Where this stops today

The honest limits — no reply correlation for a hand-off, no "who is waiting on whom" screen, no
team-level budget, no approval authority — are listed, sized and prioritised in
[the autonomous teams review](/transformation/autonomous-teams-review). Read it before promising a
fully autonomous team to a customer.

## Related

- [Autonomous agents (actors)](/features/autonomous-agents) — the shift, the declaration, the budgets.
- [Autonomous tickets](/features/autonomous-tickets) — a request that another project implements.
- [Teams and messenger](/features/teams) — teams as a catalogue, and the human conversation layer.
- [Kanban and tasks](/features/kanban) — boards, `wake_at`, recurrence, the orchestrator.
- [Profiles](/features/profiles) — the role, instructions, tools and knowledge of each member.
- [External actors and outreach](/features/external-actors) — reaching a person outside the company.
- [Budget and analytics](/features/budget-and-analytics) — where the spend of a team shows up.
