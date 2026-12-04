# Design Foundations

Space, radius, elevation, motion, icons, layering and layout grids.
These are the primitives every component composes; they are the part that must not
drift.

**Implementation target:** Tailwind v4 `@theme` variables generated from
`design/tokens/design-tokens.json`. Until then, values below are the reference and the
current implementation is noted for comparison.

---

## 1. Spacing — 4px base, 8px rhythm

Tailwind's scale is already 4px-based (`1 = 0.25rem`). Use it; do not invent pixels.

| Token | px | rem | Use |
| --- | --- | --- | --- |
| `space.0-5` | 2 | 0.125 | Optical nudges only |
| `space.1` | 4 | 0.25 | Icon ↔ label |
| `space.1-5` | 6 | 0.375 | Inside badges/chips |
| `space.2` | 8 | 0.5 | Inside buttons, tight stacks |
| `space.3` | 12 | 0.75 | List row padding, control gaps |
| `space.4` | 16 | 1 | Card padding, form field gap |
| `space.5` | 20 | 1.25 | Section inner padding |
| `space.6` | 24 | 1.5 | Panel padding, region gap |
| `space.8` | 32 | 2 | Between major sections |
| `space.12` | 48 | 3 | Page-level breathing |

**Rhythm rule:** vertical spacing between siblings comes from `2 / 3 / 4`;
spacing *between regions* from `6 / 8`. Mixing the two is what makes dense UIs feel
simultaneously cramped and scattered.

Density: this product is **compact by default** (`17.5px` text, `15px` row padding).
A "comfortable" density is not offered — it would break the tables users rely on.

---

## 2. Radius

| Token | Value | Applies to |
| --- | --- | --- |
| `radius.field` | `0.375rem` (6px) | Inputs, selects, small buttons, checkboxes |
| `radius.box` | `0.5rem` (8px) | Cards, panels, dropdowns, toasts |
| `radius.selector` | `0.75rem` (12px) | Tabs, segmented controls, nav items, mobile icon buttons |
| `radius.modal` | `0.75rem` (12px) | Dialogs |
| `radius.full` | `9999px` | Pills, avatars, status dots, tags |

The daisyUI theme already declares `--radius-selector: 0.75rem`, `--radius-field:
0.375rem`, `--radius-box: 0.5rem` — **keep these three names**, they are the contract.
One inconsistency to fix: `Modal.vue` uses `rounded-lg` (8px) while the mobile icon
buttons use `rounded-xl` (12px); dialogs should be `radius.modal` (12px).

**Never mix radii inside one component.** A card with a 12px body, an 8px header and a
9999px button reads as three objects.

---

## 3. Elevation

Dark UIs cannot rely on shadows; elevation is communicated by **surface lightness +
border + blur**.

| Level | Dark | Light | Use |
| --- | --- | --- | --- |
| 0 flat | `surface.base` | `#FFF` | Canvas, panels |
| 1 raised | `surface.raised` + `border.subtle` | `#FFF` + `border.default` | Cards, sidebar sections |
| 2 overlay | `surface.overlay` + `border.default` + `shadow-lg` | `#FFF` + `shadow-lg` | Dropdowns, popovers, toasts |
| 3 modal | `surface.overlay` + `border.default` + `shadow-2xl` + backdrop `blur-sm` | same | Dialogs |

Rules: no shadow on flat surfaces; no `shadow-xl` on inline elements; the backdrop of a
modal is `bg-base-100/60 backdrop-blur-sm` (already the pattern in `Modal.vue` — keep it).

---

## 4. Motion

| Token | Duration | Easing | Use |
| --- | --- | --- | --- |
| `motion.instant` | 0ms | — | State that must feel native (press, toggle) |
| `motion.fast` | 150ms | `ease` | Hover, focus, colour, opacity |
| `motion.base` | 200ms | `ease` | Sidebar width, tab change, menu open |
| `motion.slow` | 300ms | `ease` | Modal enter, panel expand |
| `motion.sheet` | 240ms | `cubic-bezier(0.22, 1, 0.36, 1)` | Mobile sheets (already in `base.css`) |

Rules:

1. **Only animate `transform` and `opacity`.** Never animate `width`/`height` on a
   surface that scrolls or contains a virtualised list (the sidebar's `w-16 ⇄ w-64`
   transition is 200ms of layout thrash on every toggle — acceptable today, but do not
   copy it into new surfaces; use `transform: translateX` + a fixed-width container).
2. **Never loop** except an explicit in-progress indicator (spinner, pulse dot).
3. **Respect `prefers-reduced-motion`.** `base.css` already disables the mobile shell
   transitions; extend that to every new transition group.
4. **No entrance animation on content that streams.** Messages appear; they do not slide.

---

## 5. Iconography

- **Set:** Font Awesome 6.5.1 Free, vendored at
  `client/src/assets/fontawesome-free-6.5.1-web`, used as `<i class="fa-solid fa-*">`.
  A second library (`@iconify/vue`) is installed — pick **one** per surface; the
  recommendation is FA for chrome (already everywhere) and Iconify only for brand
  logos/marks that FA does not have.
- **Styles:** `fa-solid` for UI and status; `fa-regular` for "soft" navigation and
  empty states; `fa-brands` for third-party products (GitHub, VS Code…).
- **Sizes:** `12px` inline with `12px` label · `14px` in rows and buttons · `16px` in
  section headers · `20px` in the mobile tab bar · `24px` in empty states.
- **Colour:** inherits `currentColor`. Never hard-code an icon colour.
- **Decorative icons must be `aria-hidden="true"`** (already the pattern in
  `MobileTabBar.vue`); icon-only buttons need `aria-label`.
- **Stroke vs fill:** FA solid is already a filled style; do not mix in a line-icon set
  in the same view.
- **Do not use emoji as icons** in UI chrome. They render differently per OS and cannot
  be recoloured.

**Icon choice consistency (fix list):** `fa-comments` (regular) is used for both *Chat*
and *Messenger* in `config/apps.js` and `config/mobile.js`. They are different apps —
give them distinct glyphs (`fa-comments` / `fa-inbox` or `fa-paper-plane`).

---

## 6. Layering (z-index)

The audit found an unordered ladder; a modal at `z-50` can paint **below** the mobile
sidebar at `z-150` (`00-audit/ui-audit.md` §8.3). This is the replacement scale —
a single source of truth, spaced by 10 so future layers fit between.

| Token | z | Occupant (today → target) |
| --- | --- | --- |
| `z.base` | 0 | Page content |
| `z.raised` | 10 | Sticky headers, in-flow toolbars |
| `z.sticky` | 20 | Table headers, board column headers |
| `z.tabbar` | 30 | Mobile tab bar (`MobileTabBar` — already `z-30`) |
| `z.chrome` | 50 | Desktop sidebar (currently `z-50`, keep) |
| `z.backdrop` | 100 | Mobile nav backdrop (currently `z-100`, keep) |
| `z.toast` | 130 | Toasts (currently `z-[130]`, keep) |
| `z.nav` | 150 | Mobile launcher / sheet panel (currently `z-150`, keep) |
| `z.modal` | 160 | **Dialogs — move from `50` to `160`** |
| `z.popper` | 200 | Reka/dropdown portals (currently `200`, keep — must stay above everything) |

Rule: a portalled surface is always above the surface that opened it, and **toasts are
above modals** (a failure inside a dialog must be visible). Verify after the change:
open a dialog on mobile with the launcher closed, then open a dropdown inside it.

---

## 7. Layout grid

### Desktop (≥ 1280px)

```
┌──────┬───────────────────────────────────────────────┐
│ rail │  dockview workspace                           │
│ 64px │  ┌────────┬──────────────┬─────────────────┐  │
│  or  │  │ chat   │ changes      │ preview         │  │
│ 256px│  │ 30%    │ 33%          │ 37%             │  │
└──────┴──┴────────┴──────────────┴─────────────────┘  │
```

- Sidebar: `64px` collapsed / `256px` expanded (`w-16` / `w-64`).
- Panels: resizable, widths persisted in `ui.panelWidths` (`chat 30`, `changes 33`,
  `preview 37`); minimum panel width **280px**.
- Content max width for prose: `68ch`; tables/logs: full width.
- Sash/drag target: visual seam 4px (dockview-fixed), **pointer target 10px** — already
  implemented via pseudo-elements in `main.css`; copy that technique for any new splitter.

### Tablet & mobile (≤ 1024px — JS breakpoint)

```
┌─────────────────────┐
│ MobileTopBar  (56px)│  ← title + back + actions
├─────────────────────┤
│ content (scroll)    │  ← 16px side padding
├─────────────────────┤
│ MobileTabBar  (60px)│  ← + safe-area-inset-bottom
└─────────────────────┘
```

- One column. No side-by-side panes; use a **sheet** or a **route** instead.
- Horizontal board scrolling: `scroll-snap-type: x proximity`, one column at a time
  (already in `base.css`).
- Touch targets ≥ 44×44px; 8px minimum gap.
- Modal → `fullscreen` variant (`100dvh`, no radius) — already supported.

**Breakpoint table** (single source):

| Name | Range | Shell |
| --- | --- | --- |
| `mobile` | 0–640px | Mobile shell |
| `tablet` | 641–1024px | **Mobile shell** (by design; verify with users) |
| `desktop` | 1025–1535px | Desktop sidebar `64px` + dockview |
| `wide` | ≥ 1536px | Desktop, three panes visible |

The `≤1024px` boundary is decided in JS (`store/ui.js → handleResize`), so CSS
`md:`/`lg:` utilities alone cannot compensate: **any layout you write must be checked
against `isMobile`, not only against the viewport width.**

---

## 8. Focus, hover, active, disabled, loading (state contract)

Every interactive component must define all six. Shared recipe:

| State | Visual |
| --- | --- |
| Default | `bg-base-content/5` (secondary) or `bg-primary` (primary) |
| Hover | `+5%` surface lightness, **150ms**; never a colour change for the primary fill |
| Focus-visible | `outline: 2px solid var(--color-primary)`, `outline-offset: 2px` — or the existing `ring-2 ring-primary/50`; must be visible on both themes |
| Active/pressed | `transform: scale(0.98)` (or `active:scale-95` as used today) + one step darker, **0ms** transition |
| Disabled | `opacity: 0.5`, `cursor: not-allowed`, no hover, `aria-disabled="true"` |
| Loading | Spinner replaces the icon, label unchanged, `aria-busy="true"`, pointer-events off |

Rules: never remove the focus ring; never use colour alone to signal state; a disabled
control must not be the only way to discover why an action is unavailable (show a
reason in a tooltip).

---

## 9. Token implementation target

```css
/* client/src/assets/tokens.css — generated from design/tokens/design-tokens.json */
@theme {
  --color-brand-50:  #FAF0F9;
  --color-brand-500: #B95AB7;               /* the brand */
  --color-brand-700: #8F008F;               /* action fill */
  --color-accent-300: #EF8BD4;              /* brand text on dark */
  --radius-field: 0.375rem;
  --radius-box: 0.5rem;
  --radius-selector: 0.75rem;
  --font-sans: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  --font-mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}
```

Then:
1. Register exactly two daisyUI themes (`codx-junior-dark`, `codx-junior-light`)
   instead of `themes: all`.
2. Delete `daisy-override.css` and `assets/themes/*.css` (dead code — see audit §2).
3. Delete `client/src/assets/logo.svg` (the Vue logo).
4. Fix the broken `@font-face` in `main.css`.
5. Add a lint rule / grep in CI: no raw hex outside `tokens.css`
   (`rg -n "#[0-9a-fA-F]{6}" client/src --glob '!**/tokens.css'`).

---

## 10. Foundations checklist

- [ ] Spacing from the Tailwind scale only; no arbitrary `p-[17px]`.
- [ ] Radius from the three named tokens; one radius per component.
- [ ] Elevation via surface + border, shadow only for overlay/modal.
- [ ] Every transition ≤ 300ms, `transform`/`opacity` only, reduced-motion respected.
- [ ] Icons: one set per surface, `aria-hidden` on decorative, `aria-label` on icon-only.
- [ ] New portal surface uses the `z` ladder, not a new number.
- [ ] Layout checked at 390 / 768 / 1024 / 1280 / 1920 px **and** with `isMobile` true/false.
- [ ] All six interaction states defined.
