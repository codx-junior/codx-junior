# codx-junior — Design Documentation

Corporate image and UI/UX foundation for **codx-junior**, derived from an audit of the
shipping product (`client/` — project `codx-junior-ui`).

> **Status:** v0.2 — *orchid palette + 125% type scale*. Everything here describes
> either (a) what the product does **today**, verified in code, or (b) a **decision
> proposal** to close a gap. Each statement is labelled so the two never get
> confused. The palette/typography update is live in the company workspace
> (`client/src/assets/company.css`); the rest of the app still runs on stock daisyUI
> themes until `tokens.css` is generated.

> **Start here — [`playbook/index.html`](playbook/index.html).** The whole design system on
> one self-contained page: live component specimens, dark/light toggle, print-ready layout.
> Hand it to any developer before they write UI code.

---

## Why this folder exists

codx-junior grew feature-first: 400+ Vue components, several parallel shells
(desktop dockview, mobile app shell, company shell, solopreneur shell) and three
different colour palettes that leaked into the codebase over time. The product
works, but it does not yet look like *one company*.

This folder is the single place where the corporate image is defined, so that:

- a new screen can be designed without inventing new colours, spacing or copy;
- a designer and a developer can agree on a spec without a meeting;
- rebrand work (logo, palette, marketing site) has a contract to break *on purpose*.

---

## How to read it

| Folder | Contents | Audience |
| --- | --- | --- |
| `playbook/` | **The playbook** (`index.html`) — this whole folder on one page, with rendered specimens | Developers, new joiners |
| `resources/` | **Official artwork** — `logo.png` (the mark, 267 × 266 PNG + alpha) and `me-and-codx-junior.png` (brand photograph). Embedded by the playbook, taken from here, never re-exported | Everyone |
| `00-audit/` | What the current UI actually is, with file-level evidence | Designers, tech leads |
| `01-brand/` | Brand platform, logo, colour, typography, voice — the *corporate image* | Everyone, marketing included |
| `02-design-system/` | Foundations (space, radius, motion, layering) and component specs | Designers, frontend |
| `03-ux/` | Information architecture, navigation model, accessibility, **feature → mode matrix** | Designers, PMs, frontend |
| `04-assets/` | Asset production rules: formats, sizes, naming, export | Design, marketing |
| `05-governance/` | Ownership, versioning, review checklist, adoption roadmap | Leads |
| `06-calendar/` | **Feature design** — agenda/calendar manager: deep analysis, clickable prototype, API fixtures. Design only, no code changed | Product, frontend, backend |
| `07-chat-timeline/` | **Feature design** — chat turn timeline (DevTools-style waterfall of a message's processing events) + insights rail. Clickable mockup, design only | Product, frontend, backend |
| `08-message-header/` | **Feature design** — chat message header + action menu: current anatomy, 5 measured defects, 3 directions (grouped popover / action palette / inline toolbar). Clickable mockup, design only | Product, frontend |
| `tokens/` | `design-tokens.json` — machine-readable source for the values above | Frontend |

Reading order for a newcomer: **audit → brand platform → colour → typography →
foundations → components → IA → [feature/mode matrix](03-ux/feature-modes-matrix.md)**.

---

## Verification

The folder is checked by a deterministic, offline suite: no network, no build step,
under one second, read-only — it never rewrites design content.

```bash
python3 -m pytest tests -q
```

Without pytest installed, the same checks run on the standard library alone:

```bash
python3 tests/test_design_repo.py
```

| Check | What it proves |
| --- | --- |
| JSON assets | `tokens/design-tokens.json` and every fixture parse; the token file keeps `$schema` / `name` / `version`. |
| HTML references | Every relative `href` / `src` in the five mockups resolves to a real file, and nothing loads from the network. |
| Token coverage | Every `var(--token)` a mockup uses is defined in that file, in `tokens/design-tokens.json`, or listed with a reason in `tests/allowed_undefined_tokens.txt`. |
| Matrix consistency | `03-ux/feature-modes-matrix.csv` and `03-ux/feature-modes-matrix.md` share the same columns and the same feature ids. |
| Markdown links | Every relative link between the numbered folders resolves. |

A failure is reported as `file:line: message`. The suite *reports* a broken
reference — it never edits a doc, a mockup or an asset to make itself pass.

---

## Ground rules

1. **The code is the current truth; this folder is the target truth.** When they
   disagree, the documents say which one wins.
2. **No new colour, radius or spacing value without a token.** If a value is
   missing, add a token here first, then use it.
3. **Every doc is versioned with the product**, not separately. See
   `05-governance/design-ops.md`.
4. **Numbers beat adjectives.** "16px, 8px grid, 4.5:1" is a spec; "modern and
   clean" is not.

---

## Source of truth (code references used throughout)

| Concern | File |
| --- | --- |
| Design tokens (live) | `client/src/assets/base.css` (Tailwind v4 + daisyUI 5) |
| Workspace theme (live) | `client/src/assets/company.css` — `--cp-*` palette + 125% type scale |
| Brand helper classes | `client/src/assets/main.css` (`.codx-primary` `#b95ab7`, `.codx-secondary` `#8f008f`) |
| Theme files (updated, still unused) | `client/src/assets/themes/codx-junior-{light,dark}.css` — carry the v0.2 palette, not imported yet; `daisy-override.css` is retired |
| Theme switch + `data-theme` | `client/src/App.vue`, `client/src/store/ui.js` (`setTheme`) |
| Application registry (IA) | `client/src/config/apps.js` |
| Mobile IA (tabs + launcher) | `client/src/config/mobile.js` |
| Shells | `client/src/App.vue`, `client/src/components/layout/DesktopSidebar.vue`, `client/src/components/mobile/MobileShell.vue` |
| Overlays & feedback | `client/src/components/Modal.vue`, `client/src/components/Toast.vue` |
| Logos / icons | `client/public/only_icon.png`, `client/public/favicon.ico` |

---

## One-paragraph summary of the brand (TL;DR)

**codx-junior** is an AI engineering companion for teams. It is calm, dense with
information and *fast to read*. Its corporate signature is an **orchid → pink**
family (`#B95AB7` → `#DC4BB7`) with a **deep violet action** (`#8F008F`) on a
**deep blue-slate** canvas, set in a **system UI typeface** at a **125% scale**
and a **monospace** for anything the machine said or wrote. The visual promise is *"the machine is working; here is exactly what it is
doing, and here is where you take over."* Every design decision should make that
promise visible.

---

## Deliverables checklist (what a "corporate image" needs)

| # | Deliverable | Status |
| --- | --- | --- |
| 1 | Brand platform (mission, positioning, personality) | ✅ this folder |
| 2 | Logo system: vector primary, monochrome, favicon, app icon, lockups | 🟡 raster supplied (`resources/logo.png`) — ⬜ **vector master still missing** — see `01-brand/logo-system.md` |
| 3 | Colour tokens, light + dark, contrast-verified | ✅ defined, 🟡 live in the company workspace, ⬜ wired app-wide |
| 4 | Typography system + licensed webfont decision | ✅ scale defined (v0.2, 125%), 🟡 live in the company workspace, ⬜ webfont pending |
| 5 | UI component library spec | ✅ core set, ⬜ long tail |
| 6 | Accessibility conformance statement | ⬜ target set in `03-ux/accessibility.md` |
| 7 | Marketing asset kit (banner, social, deck, screenshots) | 🟡 one brand photograph (`resources/me-and-codx-junior.png`) — ⬜ rest |
| 8 | Design system published as code (`tokens` → CSS variables) | ⬜ |

Track these in the kanban board attached to this project.
