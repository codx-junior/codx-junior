# Message header & actions — feature design

**Status:** proposal · design only, no product code changed
**Mockup:** [`01-mockup/index.html`](01-mockup/index.html) — three directions (A / B / C) behind a tab switch
**Touches:** `client/src/components/ChatEntry.vue` (header block + `⋯` dropdown), `client/src/components/chat/ChatTurnTimeline.vue` (row order only)

---

## 1. What the header is today

Verified in `ChatEntry.vue` (header block, lines ~56–310) and in the running product.

One 28 px row, `flex-wrap`, left-to-right:

| # | Control | Kind | Source |
| --- | --- | --- | --- |
| 1 | Archive box | **state change** | `$emit('hide')` |
| 2 | `13/Nov 09:15` | meta | `formatDate(updated_at)` |
| 3 | Clock (+ total) | meta | `time_taken` |
| 4 | `✓✓` | **toggle** | `toggleUnseenStatus` |
| 5 | Wrench / spinner | **toggle** (events panel) | `toggleEventsPanel` |
| 6 | Participant avatars | identity | `messageProfiles` |
| 7 | `⋯` | **menu** | 11 items |

then a second row: the turn waterfall (`ChatTurnTimeline`) and its `67 tools · 6m 09s ⌄` counter.

---

## 2. Defects found while designing (each one is fixed by the mockups)

**D1 — The `⋯` menu covers the waterfall it belongs to.**
`dropdown-content` opens downward from the kebab, which sits on the row directly above the bar.
Opening the menu hides the tool counter and the `⌄` expander — the two things a reader is most
likely to want next. *Seen in the supplied screenshot: the menu covers the right end of the bar.*

**D2 — Eleven items with no structure.**
`Thread · Mark as answer · Copy · Diff · Files · Review · Run agents · View source · Edit ·
Mark un-seen · Delete`. No group labels, no separators, no state marks (a toggle is only
distinguished by turning magenta), no shortcuts. `Delete` sits immediately below a benign toggle.

**D3 — The inline action row never renders.**
Every inline action uses `class="hidden @lg/panel:inline-flex …"`. In this Tailwind v4 build
`.hidden` wins over the container-query variant (measured in the previous iteration: `hidden +
@lg/panel:inline-flex` computes to `display:none` at every container width). Consequence: on a
wide panel the header still shows **only** the `⋯`, so the flat list is not a fallback — it is the
only entry point. Any redesign must assume that.

**D4 — Four different natures at one visual weight.**
State change, meta, toggle, identity and menu all render as ~11 px grey glyphs in the same
`gap-2` line, so the eye cannot classify them. `✓✓` (a receipt toggle) looks exactly like the
`⋯` (the menu).

**D5 — No keyboard story.**
The `<ul>` is `tabindex="0"` but the items are `<a>` without `role`, no roving focus, no
shortcuts, no `Esc` handling, and `Delete` is reachable by one `Tab` past `Edit`.

---

## 3. The three directions

All three keep the identity cluster, the state badges and the waterfall **unchanged**; only the
action surface differs, so the comparison is fair. Every one of them renders the actions
**below the waterfall row**, which is the hard requirement (D1).

### A — Grouped popover *(recommended default)*

Same trigger, organised content. The existing kebab stays, the list becomes four labelled
sections (**Reply · Copy · Inspect · Automate**) plus a footer that holds the two state chips
(`Seen`, `Archive`) and `Delete` on its own. Rows carry a shortcut on the right edge, active
toggles carry a `✓`, the popover has a title (`Message actions · Assistant · 09:15`) so a
screenshot of it is self-explaining.

* Why recommended: zero muscle-memory loss (one click, same place), fixes D1 and D2, and it is
  the only option that needs no new layout concept in `ChatEntry.vue` — the popover is anchored
  to the header block instead of to the button.
* Cost: popover is 296 px wide and covers the first two lines of the body while open.

### B — Action palette

The header keeps a single `Actions ⌘K` trigger; what opens is a filter field + category rail
(**All 11 · Reply 2 · Copy 3 · Inspect 5 · Automate 2 · Danger 1**) with counts, keyboard hints
and a footer that teaches `↑ ↓ ↵ esc`.

* Why: the only shape that still works at 25 actions, and it makes shortcuts discoverable.
* Cost: two clicks for Thread/Copy, ~450 × 400 px surface, and it presumes a shortcut layer the
  product does not have yet (`⌘K` must be claimed globally).

### C — Inline toolbar

No overlay. The actions expand **in place** as a labelled chip row inside the sticky header
(`Thread · Answer · Copy | Events & tools · Source · Diff · Files · Review PR | Run agents · Edit |
Un-seen · Archive · Delete`). The waterfall shifts down one row; nothing can ever be covered.

* Why: labels instead of guesses (`Review PR` reads; a branch glyph does not), zero occlusion,
  and it is the calmest option to screenshot for docs.
* Cost: +72 px of header height while open (measured, 13 chips, 2 rows at 1024 px), and it is
  visually louder than the current hover-only icon row.

---

## 4. Decision matrix

| | A popover | B palette | C toolbar |
| --- | --- | --- | --- |
| Occludes the waterfall (D1) | ✅ no | ✅ no | ✅ no |
| Groups by intent (D2) | ✅ 4 sections | ✅ 5 categories | ✅ 3 groups |
| Clarity on wide panels (D3) | ✅ | ✅ | ✅ |
| Visual hierarchy (D4) | ✅ identity / state / actions separated | ✅ best | ✅ |
| Keyboard (D5) | ✅ hints, needs wiring | ✅ best | ✅ tab order |
| Cost of first action | 1 click | 2 clicks | 1 click |
| Scales to ~25 actions | 🟡 scrolls | ✅ | ❌ wrapped |
| Layout risk in `ChatEntry.vue` | low | medium (new overlay) | low |
| Vertical cost while open | 0 | 0 (floats) | +72 px |

**Proposal:** ship **A** now (it fixes the three measurable defects and needs no new concept),
and keep **C** as the wide-panel form if the action list grows past ~12 — the two share the same
markup, A is C with the labels hidden.

---

## 5. Implementation sketch (option A)

1. **Anchor the popover to the header block**, not to the button: wrap
   `header-row + timeline-row` in a `position: relative` element and render the popover as an
   absolute child with `top: calc(100% + 8px); right: 0`. This is what removes D1 — the popover
   can no longer start above the waterfall.
2. **Replace the `<ul class="dropdown-content">`** with a `<div role="menu">` whose children are
   `<button role="menuitem">`, grouped by `<div role="group" aria-label="Reply">`. Keep the
   existing `@click.stop` handlers untouched.
3. **State marks:** `aria-checked` (or `aria-pressed`) on the three toggles — Knowledge answer,
   Diff/Files/Review — and render `✓` from that attribute instead of from `showDiff &&`.
4. **Footer:** `Seen` / `Archive` chips bound to `isMessageSeen` and `displayMessage.hide`;
   `Delete` stays `text-error` and is the only red item.
5. **Shortcuts** (`T C E S D F R P`): available only while the menu is open and no input has
   focus. Document them in the app's shortcut registry rather than hard-coding here.
6. **`.hidden` + `@lg/panel:inline-flex`**: replace with the inverse variant
   (`@max-lg/panel:hidden`) or drop the inline row for A entirely — the popover is sufficient at
   every width, which also removes D3.

---

## 6. Open questions

- Does the product already claim `⌘K`? If yes, B becomes the natural default.
- Should the header be **hover-only** for actions or always visible? Today it is always visible;
  all three mockups show it always visible for legibility at rest.
- `Seen` as a chip in the footer (A) versus an always-visible badge in the identity cluster
  (B, C). The badge is more honest — a receipt is state, not an action.
- Mobile (< 640 px): A's 296 px popover becomes a bottom sheet; C's chip row wraps to 4 rows and
  is probably too tall — the mockup collapses to one column below 820 px only to stay readable.
