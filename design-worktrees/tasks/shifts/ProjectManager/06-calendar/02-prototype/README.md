# Calendar manager — interactive prototype

Open **`index.html`** in any browser (`file://` works, no server, no build, no network).
Everything is demo data kept in `localStorage`; the sidebar has *Reset demo data*.

> This is a **UX prototype**, not the implementation. It exists to agree on the
> interaction model before code is written. The design it visualises is
> `../01-analysis.md`.

## What to try (5 minutes)

1. **One agenda, every project** — the bar under the toolbar is the **project
   filter**: `All`, `codx-junior platform`, `acme-web`, `internal-wiki`,
   `Personal · no project`. It is **multi-select and OR-combining**: tick
   `codx-junior platform` (6) then `acme-web` (8) then `internal-wiki` (9) then
   `Personal` (11 = the unfiltered total). Picking a filter never reloads the
   screen: the store is global (analysis D1).
2. **Calendars grouped by scope** — the sidebar has *My calendars* (private,
   `me` badge), *Shared with me* (team + workspace), *codx-junior* and *Other*.
   The counter stays honest: *Holidays (ICS)* starts unticked, so it reads
   `11/12`; tick it and it reads `12/12`. Click a calendar name to rename it or
   change its colour.
3. **A task in two calendars** — find the chip **“Sprint 42 review”**: it carries a
   two-tone bar (orange `codx-junior` + magenta `Work`) and two dots. That is the
   multi-calendar membership of one single task, not two events.
4. **Read-only projection** — open a chip on the orange calendar (“Fix onboarding
   copy”, “Run: autonomous-profiles”, “Daily standup”). The popover says
   *read-only* and offers **Open task** instead of **Edit/Delete**. That is the
   `codx-junior` system calendar of analysis §6.
5. **Reminders** — the *Spec review* event starts ~9 minutes from now with a
   15-minute reminder, so exactly one popup fires on the first load (catch-up
   behaviour, §7.2). The *Daily standup* reminder is hours old, so it lands in the
   notification centre flagged **missed** and does **not** pop: the popup is for
   the present, the centre is the record. After that, use **⏭ next** in the top bar
   to jump the simulated clock to the next pending reminder. `❚❚` pauses the clock
   (it runs at 60× by default).
6. **Notification centre** — the bell keeps a persistent, read/unread list with
   *All / Reminders / System* tabs. Snooze a popup: it re-fires 5 simulated
   minutes later and leaves an entry in the centre.
7. **Views** — Month, Week, Day, Agenda. In Week/Day click an empty slot to create
   an event at that hour; the red line is the simulated “now”.
8. **Recurrence** — *Daily standup* (Mon–Fri) and *Team retro* (monthly) are
   expanded on the fly; open either to see the RRULE in the detail popover.
9. **Create** — `+ New event`, pick a second calendar under **“Also show in”**, add
   two reminders, and check the multi-colour chip that results.

Keys: `n` new · `t` today · `m` `w` `d` `a` views · `←` `→` navigate · `Esc` close.

## Deliberate simplifications (documented, not bugs)

| Prototype | Production design |
| --- | --- |
| Naive **local** ISO strings (`2026-02-10T09:00`) | UTC ISO + the calendar's timezone; the server returns occurrences (§8) |
| Recurrence expanded in the browser, `UNTIL` honoured, `COUNT` parsed but ignored, `overrides` NOT applied | Expanded server-side, `COUNT` + `UNTIL` + per-instance `overrides`, capped at 750 instances / 2 years |
| No timezone selector | Per-calendar timezone, `Intl.DateTimeFormat` for display |
| Data in `localStorage` | `$CODX_JUNIOR_CALENDAR_PATH/*.json` — one **global** store for the whole installation, atomic writes + `flock` (§4.1) |
| Reminder tick is a browser interval | Background thread + socket broadcast + `delivered.json` dedupe (§7) |
| Single user, no ACL | `scope` (`private`/`team`/`workspace`), `members[{user, role}]`, per-request ACL (§11) |
| No drag-to-move / resize handles wired | Drag & resize call the planning API for tasks and `PUT /events` for events (§9.3) |
| No ICS/Google panel | Google is out of scope (D4); ICS export is an optional nicety, not a milestone (§10) |

## Verified in this prototype

The prototype was checked in a real browser: one global dataset (12 events, 6
calendars, 4 scope groups) renders in all four views — month 42 chips, week 10
blocks, day 3 blocks, agenda 31 rows — and the **project filter is multi-select
and OR-combining**: `codx-junior-platform` 6 + `acme-web` 2 + `internal-wiki` 1 +
`Personal` 2 = 11, exactly the unfiltered total. Toggling a calendar moves the
counter honestly (`11/12` → `12/12`). Also verified: recurrence expansion
reproduces the fixture (`5` standups Mon–Fri plus `1` spec review, `1` 1:1, `1`
retro in the window `2026-02-09 → 2026-02-16`, with the offsite and the flight
correctly excluded), one popup on load with the older reminder flagged *missed*,
multi-calendar chips, event creation with two calendars and a reminder, and the
notification centre tabs.

## Files

```
design/06-calendar/
├── 01-analysis.md                  # the deep analysis (read this first)
├── 02-prototype/
│   ├── index.html                  # the prototype (self-contained)
│   └── README.md                   # this file
└── 03-fixtures/
    └── calendar-fixture.json       # the same dataset, in the API's shape
```

`03-fixtures/calendar-fixture.json` is the canonical dataset **in the API's
shape** (version 2: 6 calendars, 8 events, 3 tasks across 3 projects, 1 run, 1
scheduled meet) with the assertions the backend tests (`api/tests/test_calendar_*.py`)
will load. The prototype keeps a smaller demo seed of the same shape; if a change
makes the two disagree on a rule, the fixture is right.
