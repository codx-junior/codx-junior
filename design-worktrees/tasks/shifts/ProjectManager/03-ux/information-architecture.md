# Information Architecture & Core Flows

Derived from the two registries that actually drive navigation:
`client/src/config/apps.js` (29 app keys) and `client/src/config/mobile.js`
(4 tabs + 5 launcher groups).

---

## 1. The navigation model (as built)

codx-junior does **not** have pages. It has **apps** that can be opened in two ways:

```
                 ┌──────────────────────────┐
   user action →│  openApp(key, payload)    │
                 └───────────┬──────────────┘
                             │ reads config/apps.js
              ┌──────────────┴───────────────┐
   !isMobile / desktop            isMobile / single
              │                              │
   dockview PANEL (expert)        ROUTE (router)
   multi-instance by params       params in the URL
```

Consequences that must be respected by every design:

- **The same app must look right in both destinations.** A screen designed only as a
  dockview panel will be wrong as a full-page route (no sidebar, its own scroll,
  back button, 60px tab bar).
- **Multi-instance apps open several panels** (`tasks` per board, `browser-viewer` per
  session, `file-viewer` per file, `workspace` per workspace, `team-channel` per
  channel). Their titles must be distinguishable — include the instance name.
- **Deep links are real.** Boards, chats, teams and workspaces encode their identity in
  the URL; a design that hides "where am I" breaks refresh and sharing.

---

## 2. The app catalogue (grouped the way users think)

### Work
| App | Key | Notes |
| --- | --- | --- |
| Home | `home` | Command centre; mobile uses the management dashboard as home |
| Chats | (route `chats`) | Inbox of conversations |
| New chat | — | Primary action, available from every shell |
| Task Manager | `tasks` | Multi-instance (one panel per board) |
| Planning | `planning` | Same component as Task Manager, `view: planning` |
| Company | `company` | Org, hybrid teams, missions, autopilot |
| Management | `management-dashboard` | Cross-project pulse, blockers, delivery, cost |
| Projects | `projects` | Browse every project |
| Harness | `harness` | Runs, worker health, audit journal |

### People
Messenger (`messenger`) · Meet (`meet`) · Team (`team`, plus `team-channel`)

### Build
Files (`file-explorer` / `file-viewer`) · Git (`git-view`) · Workspaces
(`workspaces` / `workspace`) · Browsers (`browser-sessions` / `browser-viewer`) ·
Infrastructure (`infra`) · Wiki (`wiki`) · Docs (`docs`) · Knowledge (`knowledge`)

### Insights
Analytics (`analytics`) · Metrics (`metrics`) · API monitoring (`api-monitoring`) ·
Chat logs (`chat-logs`) · Decision logs (`decision-model-logs`) · Logs (`log-viewer`)

### Account
Project settings (`settings`) · Global settings (`global-settings`) ·
Knowledge settings (`knowledge_settings`, `wiki_settings`) · Account (`account`) ·
Vibe coding (`vibe-coding`) · Solopreneur (`solopreneur`)

---

## 3. Shells

| Shell | Who | Chrome |
| --- | --- | --- |
| **Desktop** | `!isMobile` | 64/256px sidebar (apps + workspaces + user footer) · dockview workspace · status/toast |
| **Mobile** | `≤1024px` | 56px top bar (title, back, actions) · content · 60px tab bar (Home, Chats, Tasks, More) |
| **Company** | company role | Own tab bar (Company, Ask, Add person, New team, More) — desktop keeps the standard shell |
| **Solopreneur** | full-screen route | Own sidebar/topbar; no codx-junior chrome |

**Design debt to resolve:** desktop hides most apps behind `WindowsMenu` while mobile
hides them behind *More*. Two mental models for one catalogue. Target: **one
"Everything" launcher**, used by both shells, with the same grouping and search
(the mobile `MOBILE_APP_GROUPS` already models it well — promote it to the desktop).

---

## 4. Core flows (the five that matter)

### F1 · Ask for work, watch it happen
```
New chat → pick profile + model → type request
  → assistant streams: thinking → tool call → file change → result
  → artifacts appear inline (diff, PR, card, preview)
  → accept / iterate / hand off
```
Design requirements: the step trace is *always* visible while running; cost and elapsed
time accrue in place; the composer never scrolls away; a completed run collapses to a
summary with an expand affordance.

### F2 · Track the work
```
Board → column → card → chat thread inside the card → done
```
Design requirements: card = task + conversation + artifacts; dragging must not lose
scroll or selection; the board is a *view* of the same tasks as Planning/Sprint/Table.

### F3 · Review a change
```
Git view → branch → PR → file list → diff → comment → merge
```
Design requirements: diff typography is non-negotiable (mono, fixed line-height,
tab-size 2); the file tree, diff and conversation are three panes on desktop, three
routes on mobile; risk/impact summary at the top.

### F4 · Hand a task to a machine session
```
Workspace / Browser / Computer → launch → AI drives → *needs human* → Take over → Give back
```
Design requirements: the live view is the hero; the control lease (who is driving) is
always visible; the handover banner (see `components.md` §11) is the only way to switch.

### F5 · Understand the cost and the health
```
Analytics / Metrics / Harness → window selector → chart → drill into a run
```
Design requirements: one time-window control reused across all insight screens
(`TimeSelector.vue` exists); every number has a unit and a comparison; empty and
partial-data states are designed, not left blank.

---

## 5. Navigation states (must be designed for every screen)

| State | Desktop | Mobile |
| --- | --- | --- |
| Loading | panel skeleton | page skeleton, top bar keeps its title |
| Empty | first-use copy + action | same, centred |
| Filtered-empty | "No results" + clear | same |
| Error | inline error block with retry, panel stays open | full-page error with retry |
| Streaming / running | persistent step trace + cancel | same, sticky under the top bar |
| Permission denied | explanation + request action | same |
| Disconnected | sidebar footer shows `offline`, banner if actions are blocked | top-bar dot + banner |

---

## 6. Naming conventions in the UI

| Element | Convention | Example |
| --- | --- | --- |
| App titles | Title Case | `Task Manager`, `Global Settings` |
| Panel/tab titles | Instance-qualified | `Tasks — Sprint 12`, `File — chat_engine.py` |
| Routes | kebab-case | `/git-view`, `/management-dashboard` |
| Board/column names | user-defined, sentence case | `In progress` |
| Profiles | `snake_case` as identifier, Title Case in prose | `software_developer` |
| Machine values | mono, unchanged | `claude-sonnet-4-5`, `api/chat/chat.py` |

---

## 7. IA checklist for a new app

- [ ] Registered in `config/apps.js` with `id`, `title`, `component`, `icon`, `route`.
- [ ] Added to the correct `MOBILE_APP_GROUPS` group in `config/mobile.js`.
- [ ] Distinct icon from every existing app (check for duplicates — `fa-comments` is
      used twice today).
- [ ] Designed as a **panel** (no own sidebar, no own top bar) **and** as a **route**
      (own title, back affordance, safe-area padding).
- [ ] Multi-instance? Then the title includes the instance and panels do not collide.
- [ ] All seven navigation states above are designed.
- [ ] Deep-linkable if it has internal state (board, chat, team, workspace, file).
