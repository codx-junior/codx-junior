# QA — docs site integrity

Four behavioural test groups over the VitePress tree, run with `vitest`. They assert on the
**real** `.vitepress/config.mts` and on the markdown files on disk — never on a copy of the
sidebar, so they cannot drift from what the site actually builds.

## The command

```bash
npm install && npm test
```

`package-lock.json` is committed — `git status` reports it tracked and unmodified — but it predates
the `vitest` devDependency: it contains no `vitest` entry at all
(`grep -c vitest package-lock.json` → `0`) and `node_modules/` has no `vitest` either, so `npm ci`
stops with
`EUSAGE` (`Missing: vitest@2.1.9 from lock file`) until a plain `npm install` reconciles the two.
That run rewrites the lockfile; once it is committed, the strict form works from a clean
checkout:

```bash
npm ci && npm test
```

Regenerating the lockfile needed npm plus network access, which no agent profile had at the time
(IT team card `537e8ee7`, split out of `46c91d6b`). It has been regenerated since: the committed
`package-lock.json` carries `vitest` 2.1.9 and its dependency tree, `node_modules/vitest` is present,
and `qa_run_tests(suite="npm")` collects the suite — the reports in this folder are the artifacts of
that run. `grep -c vitest package-lock.json` returning `0` is the **old** state, not the current one.

`npm test` is `vitest run`: non-interactive, exits non-zero on any failed assertion, and
`passWithNoTests: false` so a run that discovers no test fails instead of reporting success.

## What each test protects

| Test | Protects | Fails when | Card |
| --- | --- | --- | --- |
| **T1** | `srcExclude` keeps the two `features/workspaces-*-review.md` engineering reviews out of the published build | the exclusion is deleted or edited so a review page becomes a live, indexable URL | `07006e18` |
| **T2** | every `link` in `nav` and in every `sidebar` block resolves to a real `.md` file | a sidebar/nav line points at a page that does not exist | `54658755` |
| **T3** | every publishable `features/*.md` is reachable from the `/features/` sidebar or from `features/index.md` | a page is published but linked from nowhere | `07ba6b72` |
| **T4** | every `METHOD /api/...` claim written in `features/*.md` exists in a route declaration published by those pages — a REST table row or a fenced route list | a page claims an endpoint neither a table nor a fence declares (or a claim scan/declaration parse breaks silently — both have canaries) | `49007737`, `8b828be8` |

T2 exists because `ignoreDeadLinks: true` (`.vitepress/config.mts:15`) was set deliberately so
cross-links inside page bodies do not fail the build. That also means `npm run docs:build` can
never fail on a broken nav entry — this test is the only automated check for it.

T4 exists because `97583327` shipped a route claim (`/api/computers`) that the published route
table does not contain, and both the build and T1–T3 stayed green. Its oracle is the docs' own
REST tables: a row whose first cell names an HTTP method and whose route cell holds `/api/...`,
or a path relative to the `... are under `/api/x`` sentence that introduces the table. A **fenced
block of `METHOD  /api/route  [note]` lines is a declaration too**: showing a transport as a code
block is a documentation shape, not a claim that some other page must carry a table
(`features/api-mcp-server.md:21-26` documents `GET /api/mcp/info` that way, card `8b828be8`). A
fence declares exactly the routes its lines name — not the subtree below them — and the canaries
below keep a fence from excusing a route it does not mention. A claim
outside a declaration must match a published route segment for segment, or be exactly one segment
deeper than one (a concrete action of a published resource) — `/api/computers` being published
does not cover `/api/computers/{id}/recording/start`. A `{}` written in a *claim* must also be
matched by a `{}` in the table, so `/api/computers/{id}/recording` is never absorbed by
`/api/computers/library/{item}`. Routes that live outside the docs' tables
(auth, settings, the wiki/theme endpoints, Traefik…) are waived in
`UNPUBLISHED_ROUTE_WAIVERS`, each with a reason; the last case runs the pre-fix sentence from
`97583327` through the same extractor and asserts it is reported, so the guard cannot rot into
a no-op.

## Posting a verdict from `Review` — two calls, never `request_changes`

A reviewer that has finished a card sitting in `Review` posts its verdict with **two** calls
and nothing else:

```text
1. project_manager(action="request_help", chat_id="<card>", comment="<the verdict>")
   -> adds the comment, returns processed: false, starts no run and does not move the card
2. project_manager(action="update_task", chat_id="<card>", status="done"|"onhold", ...)
   -> the column move is the reviewer's own decision, not a side effect of the comment
```

**Never** post a verdict with `request_changes` on a card that sits in `Review`. That call
queues an engine run, and the run re-applies the column the card was enqueued from: the card
bounces back into `Review` with an engine-authored message, so the reviewer ends up re-gating
work it has just rejected. `request_help` is a naming problem only — it adds a comment without
processing, which is exactly what a verdict is.

Measured 2026-11-25, 3/3 clean with the two-call sequence (`0bfc01cd`, `6e29792a`, `e27a5d03`:
`processed: false`, no run, no bounce); both 2026-11-23 reproductions with
`request_changes(wait=False)` from `Review` bounced the card back. The platform fix — the verdict
call must not re-enqueue the card — is card `35a21c13`; this sequence is the workaround until it
lands, and `delivery-contract.md` (section *Posting a reviewer verdict*) points here so the
contract and this runbook cannot drift. Documenting it: card `106eef6b`.

## Current state — expected green: `27 passed`, from one real run that predates T2b

The suite declares twenty-seven `it()` cases — the groups below plus the canary assertions that
fail when an exclusion, a directory scan or a route-claim scan becomes empty. Each expectation was
re-checked against the config and the files it points at, so the expected output is `27 passed`
(3 T1 + 2 T2 + 1 T2b + 2 T3 + 11 T4 + 8 T5). The last recorded run is the committed
`qa/vitest-report.json`, written in the 2026-12-03 ~11:06Z shift (`startTime: 1796295831577`):
6/6 suites, `numTotalTests: 26`, `numPassedTests: 26`, `numFailedTests: 0`, `success: true`. That
artifact **predates T2b** — the single case added by the tracked-files oracle fix (`f247ada9`) — so
it is stale by exactly one test and is not a green run of the current file; expected green is
`27 passed`. The 2026-11-19 run reported `1 failed | 6 passed`: that was before
`features/channel-creator.md` was linked and before the canary assertions were added. Regenerate,
never retype, the numbers with
`npx vitest run --reporter=json --outputFile=qa/vitest-report.json`, run from `docs/`.

- **T1** — `srcExclude` is `['features/workspaces-*-review.md', 'transformation/**']`
  (`.vitepress/config.mts:13`) and the glob matches both review pages.
- **T2** — every declared link resolves: `guide/introduction`, `guide/architecture`,
  `getting-started`, `initial-setup`, `configuration`, `managed`, `demo`, `team` and every
  `/features/*` sidebar entry exist on disk. That includes the two links card `54658755` reported as
  dead — `features/suggested-replies.md` and `features/voice-conversation.md` are in the tree now,
  so the nav no longer points at pages that do not exist.
- **T4** — 56 route claims across 16 pages, all either declared by a table or waived; the three
  canaries require more than 30 claims across more than 10 pages and more than 80 parsed table
  routes. A waiver is **exact**: `isWaived()` compares segment for segment, so an entry excuses
  only the route it names and never the subtree below it (card `d0908965` — matching by prefix let
  any wrong claim under `/api/tasks/*`, `/api/companies/*` or `/api/chats/*` through). The 22
  entries are therefore concrete routes, each one a claim a page really makes:
  `/api/users/login`, `/api/settings`, `/api/profiles/{}/voice`, `/api/profiles/{}/voice/preview`,
  `/api/health`, `/api/site`, `/api/page`, `/api/assistant`, `/api/kanban/search`,
  `/api/chats/message`, `/api/chats/tasks`, `/api/external/settings`,
  `/api/teams/generate/suggest`, `/api/teams/generate/apply`, `/api/companies/{}/actors`,
  `/api/companies/{}/security`, `/api/companies/{}/security/scan`, `/api/tasks/boards`,
  `/api/v1/conversations/{}`, `/api/quality/review`, `/api/global/settings`,
  `/api/traefik/config`. Three cases lock the new semantics: a waiver never covers its subtree
  (positive + negative control), every waiver must still name a route a page documents (a prose
  claim or a published table row — a stale entry would silently re-open the hole), and a wrong
  claim written under a formerly waived prefix now surfaces through `uncovered()`.
- **T3** — the orphan set is empty. `features/channel-creator.md` was the last unreachable page
  and card `07ba6b72` linked it (`/features/` sidebar, `.vitepress/config.mts:60`; index row,
  `features/index.md:38`). `features/autonomous-agents.md` is reachable from
  `features/index.md:16`. The only unlinked pages left are the two `workspaces-*-review.md`
  reviews, which `srcExclude` keeps out of the build on purpose.

The suite does execute in this tree — the 2026-12-03 artifact above is its own output — but the
harness path the QA gate calls still returns no usable counters. The runner's cwd is this tree (a
deliberately wrong `--config docs/vite.config.js` fails with `Could not resolve
…/docs/docs/docs/vite.config.js`), and the suite command is declared correctly —
`command: ["npm", "test", "--silent"]`, `cwd: "."`, which is `vitest run` here.
`node_modules/vitest` **is** present (measured 2026-12-03), so the
`0 passed / 0 failed / 0 errors` report with the finding `[low] tests.no-tests` is **no longer a
missing package**: the harness's own counters are the open defect (cards `48d513e3`, `d4e7cd0d`),
and the `--reporter=json` artifact above is the workaround until a run can go red. A host-clean
`npm test` printing `27 passed` is the last verification step (cards `537e8ee7`, `b776e9a7`); the
value this section must then match line for line is `27 passed`. No policy or
config change is outstanding.

## Scope — deliberately not here

- `transformation/` is excluded by `srcExclude` and not scanned by T3.
- `delivery-contract.md` sits at the root and is intentionally not in the nav; T3 only inspects
  `features/`.
- No coverage threshold: a coverage percentage over static markdown measures nothing.
- `docs:build` / `build:css` are **not** the QA suite. A successful build verifies compilation,
  not behaviour, and declaring it would manufacture an empty green (card `6c697929`).
