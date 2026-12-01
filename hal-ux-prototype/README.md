# HAL-9000 — a new UI/UX for codx-junior

An interactive, **frontend-only** prototype of the next codx-junior company interface.

One company. Four altitudes. One company intelligence.

The prototype explores how a large organisation can let every department build apps and connectors while central IT keeps governance, integrations, evidence and the production path under control — without making the experience feel like an IDE to the CEO or like a spreadsheet to a developer.

**All backend behaviour is mocked.** There is no API server, no database and no external call. Actions such as asking Junior, approving a decision, creating a ticket, requesting an app or preparing a release are simulated locally.

---

## The concept

The current product exposes a lot of power through a dense desktop with many apps. This prototype starts from the opposite direction:

- **A role-aware lens on one truth.** The same company data is presented for an Executive, Department lead, Central IT operator and Developer. The perspective switcher changes the surface, not the data.
- **Junior is the company intelligence, not a chat app.** A persistent HAL-inspired rail is always available, reads the current context (portfolio, governance, delivery) and brings decisions, evidence and follow-ups. The eye is a quiet status signal, not decoration.
- **Narrative before dashboard.** The executive screen opens with Junior's read, not a wall of widgets. The decision queue is the primary action.
- **Governance as a product surface.** Policy, approvals, guardian verdicts, the autonomy ladder and the audit ledger are first-class — not a tab buried inside a project.
- **Coworking with evidence.** The developer studio puts the ticket, code, terminal, preview, checks, Junior's session and the IDE handoff on one surface.
- **Warm, editorial, less “enterprise dark mode”.** Paper and ink with one signal coral, a serif display face for the human moments and a mono face for the system.

---

## The seven role surfaces

| Route | Perspective | What it demonstrates |
| --- | --- | --- |
| `/` | **Executive** | Junior's read, annualised value, ROI, AI run-rate, governed releases, value-vs-cost chart, decisions waiting, incidents, meetings. |
| `/portfolio` | **Department** | Five-quarter roadmap by department, initiative detail with business case and gates, governed app/connector request flow, department demand. |
| `/delivery` | **Department / delivery** | Intake → Build → Verify → Release → Live board, evidence and guardian status on every card, ticket detail, mocked ticket creation. |
| `/governance` | **Central IT / CISO** | Security posture, human decision boundary, standards as code, guardian findings, autonomy ladder, append-only audit ledger, approval flow. |
| `/operations` | **Central IT** | Environments, on-call and incidents, release trains, service health, toolchain integrations, live telemetry strip. |
| `/studio` | **Developer** | Cobrowsing session, code editor, logs/terminal, app preview, delivery gates, Junior timeline, open-in-VSCodium/IntelliJ actions, share session. |
| `/meetings` | **Executive / company** | Next room, agenda, Junior brief, minutes with decisions, action items and owners. |

Global interactions:

- **Perspective switcher** in the top bar (Executive / Department / Central IT / Developer).
- **Command palette**: `⌘K` / `Ctrl+K` to jump anywhere, request an app or ask Junior.
- **Ask Junior**: persistent right rail. Try “Why is Helix blocked?”, “Where is our AI budget leaking?”, “Brief me for the board update”.
- **Responsive shell**: desktop split view, tablet/mobile navigation and a full-screen Junior rail.

---

## Run it with Docker

### Requirements

- Docker Engine 20.10+
- Docker Compose v2

### Start

```bash
cd codx-junior-platform/hal-ux-prototype
docker compose up --build -d
```

Open **http://localhost:4173**.

The first build installs dependencies and creates the static site inside the image. It does not run a backend.

If port `4173` is taken:

```bash
HAL_UX_PORT=8088 docker compose up --build -d
# http://localhost:8088
```

### Check it

```bash
docker compose ps
curl -fsS http://localhost:4173/healthz
# -> ok
```

Container logs:

```bash
docker compose logs -f hal-ux
```

### Stop

```bash
docker compose down
```

The prototype has no volumes or persistent state. Every `up` starts from the same mock data.

### Rebuild after changes

```bash
docker compose up --build -d
```

---

## Run it without Docker (optional development mode)

Requires Node.js 20+.

```bash
npm ci
npm run dev
# http://localhost:5173
```

Production preview:

```bash
npm run build
npm run preview
# http://localhost:4173
```

`npm run build` runs the TypeScript project build and the Vite production build.

---

## Test it

### 1. Automated build and HTTP smoke checks

```bash
npm run typecheck
npm run build
docker compose up --build -d
bash scripts/smoke.sh http://localhost:4173
```

`scripts/smoke.sh` checks `/healthz` and all seven SPA routes. The SPA fallback in `nginx.conf` is what makes deep links work in the container.

Compose validation:

```bash
docker compose config --quiet
```

### 2. Interactive QA checklist

Open the app and walk these flows. Every action is mocked; refreshing the page resets local state.

#### Shell and perspective

- [ ] The rail shows **Briefing** active, Junior is open on a wide screen and the page has a narrative header.
- [ ] Open the **Perspective** menu. Selecting **Department** lands on `/portfolio`, **Central IT** on `/operations`, **Developer** on `/studio`, **Executive** on `/`.
- [ ] Click the search field or press `⌘K` / `Ctrl+K`. Navigate to **Coworking studio** with the keyboard and `Enter`.
- [ ] On a narrow window (≤ 980 px), the left rail disappears and the bottom navigation appears.

#### Junior

- [ ] Click **Ask Junior** in the sidebar. Type `Why is Helix blocked?` and press Enter.
- [ ] A typing indicator appears; then an evidence-grounded answer with action buttons.
- [ ] Click **Open the Atlas options**. The portfolio page opens.
- [ ] Click `Review Helix exception` from the initial conversation. Governance opens.
- [ ] Press the rotate icon in the Junior header. The thread resets to the opening brief.

#### Executive briefing

- [ ] Change the selected month in the value chart; the month's value, cost and leverage update.
- [ ] Click a decision row; the governance queue opens.
- [ ] Click a portfolio row; the roadmap opens.
- [ ] Click an incident; IT operations opens.
- [ ] Click **Prepare me** in the meetings card; Junior opens with a preparation prompt.

#### Portfolio and request flow

- [ ] Filter the roadmap by a department; only that department's swimlane remains.
- [ ] Select an initiative; inspect workstreams, ROI, gate and risks.
- [ ] Click **Request an app** → choose **Data connector** → **Continue**.
- [ ] Complete the title and outcome, toggle one or two systems, then **Submit to intake**.
- [ ] A mocked request ID and the governed route (department → architecture review → sandbox → release gate) are shown.
- [ ] Close the modal and confirm the toast.

#### Delivery

- [ ] Filter the board by department and use **Needs attention** and the ticket search.
- [ ] Open `HLX-147`; inspect acceptance criteria, evidence and activity.
- [ ] Click **Open release gate**; governance opens.
- [ ] Open `ATL-142` → **Open in coworking studio**; the studio opens.
- [ ] Click **New ticket**, create a ticket, and confirm it appears in **Intake**.

#### Governance

- [ ] Open the three decisions. Use **Approve with conditions** on one. The queue count decreases and the row shows `approved`.
- [ ] Open a guardian finding; inspect the remediation and create a remediation task.
- [ ] Click **Policy studio** or **Export audit**; a mocked toast confirms the action.
- [ ] Verify the audit ledger and the autonomy ladder are legible at desktop and mobile widths.

#### IT operations

- [ ] Switch between the **Atlas**, **Helix** and **Signal** release trains. The stages and gate copy update.
- [ ] Open **Unblock release**; governance opens on the decision/evidence surface.
- [ ] Inspect integration status; Salesforce is intentionally in **attention** state.
- [ ] Check the telemetry strip at the bottom; **Open full logs in Studio** navigates to the developer view.

#### Studio

- [ ] Switch between **Editor**, **Logs & terminal** and **Preview**. Each pane renders independently.
- [ ] Toggle **Follow** in the terminal and copy logs; a mocked toast confirms.
- [ ] Open **Open in IDE** and choose **VSCodium**, **IntelliJ IDEA** or **Terminal**; a mocked launch confirmation appears.
- [ ] Click **Share session**; the modal shows the scoped link and permissions. Copying the link produces a toast.
- [ ] Click **Ask Junior about this session**; Junior opens with the guardian-warning prompt.

#### Meetings

- [ ] Open **View minutes** on a past meeting. Review summary, decisions and actions.
- [ ] Click **Create follow-ups**; a toast confirms the action items were routed.
- [ ] Click **Join room** or **Ask Junior to prepare**; each mocked action responds.

#### Accessibility and polish

- [ ] Tab through the shell: focus is always visible and the skip target is meaningful.
- [ ] Press `Escape` to close modals, the command palette and the perspective menu.
- [ ] Enable “Reduce motion” in the OS; transitions should become effectively instant.
- [ ] Check 390 × 844, 768 × 1024 and 1600 × 1000 layouts. No horizontal overflow should appear outside the intentional roadmap/board scrollers.

### 3. Optional: capture screenshots with Playwright in Docker

If you want deterministic screenshots for a review, use the Playwright image (no browser install on the host):

```bash
mkdir -p screenshots
docker run --rm --network host \
  -v "$PWD/screenshots:/work" \
  mcr.microsoft.com/playwright:v1.51.1-noble \
  npx playwright screenshot \
  --viewport-size="1600,1000" \
  --wait-for-timeout=2000 \
  http://127.0.0.1:4173/ /work/briefing.png
```

Repeat with `/portfolio`, `/governance`, `/operations`, `/studio`, `/meetings`.
For a mobile screenshot use `--viewport-size="390,844"`.

> Playwright/Docker may not be available in every sandbox. The built app and the HTTP smoke script are the required checks; the screenshot step is a convenience.

---

## What is mocked

| Area | Mock source | Notes |
| --- | --- | --- |
| Company, KPIs, cost, portfolio, tickets, policies, services, meetings | `src/mock/data.ts` | Hand-authored, deterministic demo data for “Northstar Group”. |
| Junior replies | `src/mock/api.ts` | Keyword-based canned context; 850–1,350 ms simulated latency. |
| Approvals, app requests, ticket movement/creation, release actions | Local React state + toasts | No persistence. Refresh resets. |
| IDE links, share links, board pack, audit export, scans | Toast / modal only | Deliberately not wired to a backend. |
| Data requests | None | No `fetch`, no WebSocket, no telemetry. |

The `DEMO` pill in the top bar is intentional. Do not present this build as a production console.

---

## Project structure

```
hal-ux-prototype/
├── compose.yaml                 # Nginx container, port 4173
├── Dockerfile                   # Node build → Nginx static image
├── nginx.conf                   # SPA fallback, /healthz, cache + security headers
├── scripts/smoke.sh             # HTTP route smoke checks
├── docs/
│   └── GAP-ANALYSIS.md          # platform capability audit and missing elements
└── src/
    ├── components/              # Shell, Junior rail, command palette, shared UI
    ├── context/AppContext.tsx   # Assistant thread, panel state, toasts
    ├── mock/                    # data and simulated API
    ├── pages/                   # seven role surfaces
    ├── styles/                  # tokens, base, layout, components, pages, responsive
    ├── lib/format.ts
    ├── types.ts
    ├── App.tsx
    └── main.tsx
```

### Change the demo company

Edit `src/mock/data.ts`. The shape of each entity is in `src/types.ts`. The UI is typed, so new fields should be added to the type first.

### Change Junior's answers

Edit the keyword rules in `sendJuniorMessage()` in `src/mock/api.ts`.

### Design tokens

`src/styles/tokens.css` holds the palette, type scale, spacing and the two rail widths. The layout breakpoints are in `src/styles/responsive.css`.

---

## Design and product notes

- **Typography:** Manrope for product UI, Newsreader for the human/editorial moments, IBM Plex Mono for system and data labels.
- **Palette:** warm paper (`#f1eee6`), ink (`#161713`), signal coral (`#f0522e`), controlled green for evidence and lime for posture. No generic blue-SaaS gradients.
- **Dark rails:** the sidebar and Junior are instruments; the work area stays light. This keeps the executive surface calm and makes the AI presence legible without giving it the whole screen.
- **Density by role:** Executive pages use fewer, larger elements; IT and developer pages keep dense tables, stages and logs.
- **No unlabelled lorem ipsum:** the demo narrative is specific (Helix, Atlas, ENV, gates) so the governance model can be discussed during a customer conversation.
- **Accessibility:** semantic buttons and navigation, modal focus handling, `Escape`, visible focus, reduced-motion support, colour not used as the only status signal.

The full platform audit behind this design — what exists, what is genuinely implemented, what is hidden, and the ten enterprise blockers — is in **[docs/GAP-ANALYSIS.md](docs/GAP-ANALYSIS.md)**.

---

## Known limitations

- This is a **UI/UX prototype**, not an implementation of the gap-analysis roadmap.
- No authentication, authorisation, persistence or API. Do not expose it as a real company portal.
- “Approve”, “Export”, “Open in IDE” and similar actions are intentionally local simulations.
- The demo data is fictional; company names, people, values and incidents are illustrative.
- The roadmap and delivery boards scroll horizontally at narrow widths; this is intentional for timeline legibility.
- Docker image testing depends on the host having a working Docker daemon. In restricted sandboxes, use the Node build and `scripts/smoke.sh` against `npm run preview`.
