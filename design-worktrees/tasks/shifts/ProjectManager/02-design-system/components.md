# Component Specifications

Core components with their **states**, **tokens** and the **current implementation**
in `client/`. Each entry says *keep* (already correct), *align* (exists, needs tokens) or
*build* (missing) so the work is schedulable.

Anatomy is described with the token names from `design/tokens/design-tokens.json`.

---

## 1. Button

**Status:** align (daisyUI `btn` is used throughout, with size drift).

| Variant | Background | Text | Border |
| --- | --- | --- | --- |
| Primary | `brand.action.bg` (`#8F008F`) | `#FFFFFF` | none |
| Secondary | `base-content / 5%` | `base-content / 80%` | `base-content / 10%` |
| Ghost | transparent | `base-content / 70%` | none |
| Danger | `error` | `#FFFFFF` | none |
| Link | transparent | `primary` | underline on hover |

| Size | Height | Padding-x | Type |
| --- | --- | --- | --- |
| `sm` | 34px | 12px | `text.label` (15/500) |
| `md` | 40px | 14px | `text.body` (17.5/500) |
| `lg` | 50px | 20px | `text.body` (17.5/600) |

States: default / hover (+5% light) / `focus-visible` (2px ring `primary/50`, offset 2) /
active (`scale .98`) / disabled (`opacity .5`, `cursor-not-allowed`) / loading
(spinner left, label kept, `aria-busy`).

Rules: one primary button per surface region. Icon-only buttons are **40×40 minimum**
(44×44 on mobile) and require `aria-label`. Never use `btn` default padding for a
toolbar — toolbars use `btn btn-ghost btn-sm` uniformly.

---

## 2. Input, textarea, select

**Status:** align. Current patterns use `bg-white/5 border-white/10` in places
(Designer profile) and daisyUI `input` elsewhere — the target is one recipe:

```
height 40px (md) / 48px (lg, mobile)
padding 8px 12px
bg surface.sunken
border 1px border.default  →  focus: primary/50 + ring 2 primary/20
radius radius.field (6px)
text text.body, placeholder text.tertiary
```

- Label above (`text.label`, 15/500, `text.secondary`), hint below (`text.tertiary`).
- Error: border `error`, message below with `fa-circle-exclamation`, `aria-invalid="true"`
  and `aria-describedby` pointing at the message.
- **Mobile inputs are `font-size: 16px` minimum** — enforced today by `base.css` to stop
  iOS zoom; do not override it.
- Search inputs: leading `fa-magnifying-glass`, trailing clear button, `role="searchbox"`.

---

## 3. Card / panel

**Status:** keep (visual) → align (tokens).

```
bg surface.raised
border 1px border.subtle
radius radius.box (8px)
padding 16px
hover: border.default + bg raised+2%
```

Used for: task cards, project cards, profile cards, workspace cards, provider cards.
The *task card* variant adds: `radius.selector` (12px) on board view, a 3px left status
accent, title `text.body` 2-line clamp, meta row (`text.label`, mono for IDs/counts).

---

## 4. Modal / dialog

**Status:** keep — this is the best-specified component in the codebase
(`client/src/components/Modal.vue`). Two changes: raise `z-50 → z-160`, and add a
focus trap.

Spec (matches the current implementation, which should not regress):

```
backdrop  fixed inset-0 bg-base-100/60 backdrop-blur-sm
box       bg-base-300 radius.modal border border.default shadow-2xl
          max-h-[90vh]  width: full on mobile, md:max-w-2xl
header    only when a title or header slot exists; py-2 px-4/6, border-b border.subtle
body      px-6 py-4, overflow-y auto
footer    only when a footer slot exists; border-t, right aligned, gap 12px
fullscreen 100dvh, radius 0, no shadow (mobile)
```

- `Escape` closes; `@close` is the single close channel; click on backdrop closes only
  if `close` is set.
- **Accessibility (must add):** move focus to the dialog on open, trap `Tab`/`Shift+Tab`
  inside, restore focus to the trigger on close, `role="dialog" aria-modal="true"`
  `aria-labelledby` = title id.
- Confirm dialogs: title states the consequence, footer is `[Cancel] [Verb]` with the
  destructive verb last (`ConfirmDialog.vue` exists — use it, do not hand-roll).

---

## 5. Toast / notification

**Status:** keep (`Toast.vue`). Align copy length.

```
position  desktop bottom-4 right-4 · mobile bottom: safe-area + 4.75rem, left/right 12px
z         z.toast (130)
box       alert alert-<type> · radius.box · shadow-lg · max-w-sm
content   icon (type colour) + message (text.body) + dismiss (btn-ghost xs)
timing    auto-dismiss 3000ms, paused on hover (implemented)
stacking  newest last, max 3 visible, drop the oldest
```

Rules: one sentence, ≤ 90 characters. Success may be a single word (`Saved`). Never put
a decision inside a toast — that is a dialog. `aria-live="polite"` on the container.

---

## 6. Status badge / dot

```
badge   inline-flex items-center gap-1.5 px-2.5 py-1 radius.full
        bg <semantic>/20  text <semantic>  text.label/500
dot     size 6px, radius.full, bg <semantic>; optional 1.5px ring <semantic>/30
```

Always pair colour with a word (`● online`, `● offline` — already done in the sidebar).
Status vocabulary is fixed: `online/offline`, `running/paused/failed/done`,
`queued/blocked/review`.

---

## 7. Tabs & segmented control

- `TabNavigation.vue` / dockview tabs: active = `text.primary` + 2px `primary`
  underline (or `primary` text in dockview, already implemented in `main.css`);
  inactive = `text.tertiary`, `opacity .7`.
- Height `32px`, padding-x `12px`, gap `4px`, radius `radius.selector` for the
  segmented variant.
- Keyboard: `←/→` moves, `Home/End` jumps, `tabindex` roving, `role="tablist"`.

---

## 8. Navigation item (sidebar)

```
collapsed 64px rail    · icon 20px centred, tooltip on hover, 40px hit area
expanded  256px        · icon 16px + label text.body + optional badge
inactive  text.base-content/70, hover bg base-content/5
active    bg primary/15 · text primary · 2px left border primary
group     label text.label uppercase? → NO: sentence case, text.tertiary, 15/500
```

Constraint: with `w-16` collapsed, **every icon needs a tooltip and an `aria-label`** —
today the collapsed rail relies on `title` attributes; make them real tooltips.

---

## 9. Data table (logs, tasks, users, models)

**Status:** build a shared spec — five independent implementations exist
(`LogsTable`, `TaskTableView`, `SecurityUserList`, `AIModels`, `Cockpit`-style grids).

```
header    sticky, bg surface.raised, text.label/500 text.secondary, border-b
row       height 36px (compact) / 44px (comfortable), border-b border.subtle
hover     bg base-content/5
selected  bg primary/10
cell      padding-x 12px, truncate single line, mono for machine values
numbers   tabular-nums, right aligned
empty     in-table row: "No results" + optional clear-filters action
loading   skeleton rows (5) with the real column widths
overflow  horizontal scroll on the container, never on the page
```

Sorting indicator: `fa-chevron-up/down` 10px, `text.tertiary` → `text.primary` when active.
Row actions: right-aligned, revealed on hover **and** always visible on touch.

---

## 10. Chat message (the product's most important component)

```
row        flex, gap 12px, mb 16px
avatar     32px rounded-full (AI: brand glyph; human: user avatar)
bubble     max-w-[800px], radius.box, px 16px py 12px
  AI       bg surface.raised, border.subtle, 2px left border primary/30
  human    bg primary/10, border primary/20
meta       text.label, text.tertiary: author · time · model · tokens · cost
code       mono 14/20, bg surface.sunken, radius.field, overflow-x auto
actions    copy · retry · branch, revealed on hover, always visible on touch
streaming  no entrance animation; a single 2px primary cursor at the tail
```

Rules: the human/AI distinction must never rely on colour alone — the left border plus
the avatar plus the author label carry it. Long content must not push the composer: the
message column scrolls, the composer is fixed to the viewport bottom.

---

## 11. Human-in-the-loop / handover state

**Status:** build — this is a brand-level differentiator identified in the audit.

```
banner   full-width, bg warning/15, border-y border warning/30, py 12px px 16px
icon     fa-hand (solid), warning
title    "Waiting for you" (text.body/600)
detail   what the human must do (login, MFA, approval), text.body
actions  [Take over] (primary) · [Skip] (ghost)
```

Applies to: browser sessions (login/captcha), payments, destructive confirmations,
guardrail blocks, budget exhaustion. Both the AI-paused and human-controlling states
must be visually distinct — never the same banner with different text.

---

## 12. Board / kanban

```
column     width 300px (min 280), radius.box, bg surface.raised, border.subtle
header     name + count badge + actions; sticky inside the column
card       3px left accent = status colour, title 2-line clamp,
           meta row: assignees (24px avatars, -6px overlap), due date, tags
drag       lifted card: shadow-lg + rotate(1deg)? → NO rotation. scale 1.02 + shadow-lg
drop       target column: bg primary/5 + 2px dashed primary/30
empty      "No tasks" + `+ Add task` inline
```

Mobile: one column at a time with scroll-snap (already implemented); swipe between
columns; the card tap opens a full-screen sheet, not a side drawer.

---

## 13. Empty state

```
container  centred, max-w-md, py 48px
icon       24px, text.tertiary (regular style, not solid)
title      text.h3, text.primary
body       text.body, text.secondary, ≤ 2 lines
action     one primary button (optional)
```

No illustrations in the product (marketing only). First-use ≠ filtered-empty — see
`01-brand/voice-and-tone.md` §7.

---

## 14. Avatar

```
size    16 / 24 / 32 / 40 / 48 px (square ratio, rounded-full)
fallback initials on brand.orchid.500 with plum ink `#1E0A22` (4.6:1) — derive from the name, not random
group   overlap -6px, ring 2px surface.base
status  optional 8px dot, bottom-right, border 2px surface.base
```

Current gap: avatars come from `api.dicebear.com` (external, off-brand, privacy leak).
Ship a local initial-based fallback and use it as the default.

---

## 15. Loading indicators

| Duration | Indicator |
| --- | --- |
| < 300ms | nothing (avoid flashing) |
| 300ms–2s | inline spinner (`w-4 h-4 border-2 border-primary/30 border-t-primary rounded-full animate-spin`) |
| > 2s | skeleton with real layout, or a progress line with a label |
| > 10s (agent work) | step list: what is running, elapsed time, cancel action |

Never a full-page spinner for a refresh of a section — replace only the affected region.

---

## 16. Component backlog (priority order)

| # | Work | Why | Effort |
| --- | --- | --- | --- |
| 1 | Emit tokens + two daisyUI themes | Everything else inherits correctness | M |
| 2 | Modal: focus trap, `z-160`, radius token | Accessibility + layering bug | S |
| 3 | Shared `DataTable` primitive | 5 divergent implementations | L |
| 4 | Logo assets + sidebar lockup | Corporate image blocker | M |
| 5 | Handover banner component | Brand promise, used by 4 features | S |
| 6 | Button/Input/Badge recipes as Vue components | Removes drift | M |
| 7 | Chat message spec (incl. streaming/meta row) | Core surface | M |
| 8 | Empty-state component + copy pass | Consistency | S |
| 9 | Local avatar fallback (drop dicebear) | Privacy + brand | S |
| 10 | Tooltip primitive for the collapsed rail | Discoverability | S |
