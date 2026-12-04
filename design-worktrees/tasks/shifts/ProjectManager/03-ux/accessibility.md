# Accessibility

**Target:** WCAG 2.2 **AA** for the whole product; AAA for body text on the primary
reading surfaces (chat, docs) where it is cheap to achieve.

**Status:** partially met. The patterns that exist are good (semantic roles, visible
focus recipes, reduced motion, 44px mobile targets); the gaps are concentrated in
overlays, contrast and streaming content.

---

## 1. Conformance checklist (what "done" means)

| # | Requirement | Target | Current |
| --- | --- | --- | --- |
| 1.1 | Body text contrast ≥ 4.5:1 | both themes | ❌ orchid text on dark is 3.6:1 (use pink 300 for brand text) |
| 1.2 | Large text / UI components ≥ 3:1 | both themes | ⚠️ mostly, verify per screen |
| 1.3 | Non-text contrast (borders, icons, focus) ≥ 3:1 | both themes | ⚠️ `base-content/10` borders are ~1.2:1 (intentional hairline, but not a control boundary) |
| 2.1 | Full keyboard operation | all screens | ⚠️ board drag & drop is pointer-only |
| 2.2 | Visible focus indicator everywhere | all screens | ⚠️ present on newer components, missing on older ones |
| 2.3 | No keyboard trap; overlays trap *and release* focus | dialogs, sheets | ❌ modal has no trap and never restores focus |
| 2.4 | Logical focus order matching visual order | dockview + mobile sheets | ⚠️ unverified |
| 3.1 | Programmatic names for every control | all | ⚠️ icon-only buttons inconsistent (`title` instead of `aria-label`) |
| 3.2 | Status messages announced without focus | toasts, streaming | ❌ no `aria-live` |
| 3.3 | Language declared | `index.html` | ✅ `lang="en"` |
| 4.1 | Reduced motion honoured | all animations | ✅ mobile shell; ⚠️ not global |
| 4.2 | Touch targets ≥ 24×24 (2.2 AA) / 44×44 (product standard) | mobile | ✅ 44px in the mobile shell |
| 4.3 | Zoom to 200% / reflow without horizontal page scroll | both | ⚠️ dense tables scroll horizontally by design (acceptable: `overflow-x` on the container) |
| 4.4 | No meaning conveyed by colour alone | status, diffs, tabs | ✅ mostly (dot + label, add/remove prefixes) |
| 4.5 | Streaming output accessible while it changes | chat | ❌ not announced, not pausable |

---

## 2. Contrast — the concrete fixes

Full measurements are in `01-brand/color-system.md` §5. The actionable rules:

| Situation | Rule |
| --- | --- |
| Orchid text on the dark canvas | Use pink `#EF8BD4` (6.5:1). **Do not** use `#B95AB7` (3.6:1) or `#8F008F` (1.8:1) as text on dark. |
| Purple `#8F008F` on dark | Never as text (1.8:1). Gradient stops and chart fills only. |
| White text on pink `#DC4BB7` | Fails (3.7:1). Use the plum ink `#1E0A22` on pink (5.1:1), or the violet action fill with white text (8.2:1). |
| Inactive mobile tab label (`text-base-content/50` on `bg-base-200/95`) | Raise to `/70`. The 12.5px label needs all the contrast it can get. |
| Placeholder text | Minimum `/55` on the field surface — placeholders must be readable, and must never be the only label. |
| Divider borders | Hairlines are decorative; **controls** (inputs, buttons, checkboxes) need ≥ 3:1 against their background. |

Implement as a token decision, not per-component: `--color-primary` is the orchid fill in
both themes (`#B95AB7`), the filled action is `#8F008F` with white, and brand **text**
uses the per-theme ink (`#8F008F` light, `#EF8BD4` dark). Components that already use
`text-primary` inside the company shell are remapped to that ink.

---

## 3. Keyboard & focus

### Required map (document it in-product with `?` shortcut help)

| Key | Action |
| --- | --- |
| `Tab` / `Shift+Tab` | Move focus |
| `Enter` / `Space` | Activate |
| `Escape` | Close the topmost overlay, cancel an inline edit |
| `←` `→` `↑` `↓` | Move within a tablist, list or board |
| `Ctrl/Cmd+K` | Command palette / global search |
| `Ctrl/Cmd+Enter` | Send message |
| `Ctrl/Cmd+S` | Save the focused editor |
| `?` | Keyboard shortcuts dialog |

### Dialog focus contract (implement in `Modal.vue`)

1. On open: focus the first focusable element (or the dialog container if none).
2. `Tab`/`Shift+Tab` cycle **inside** the dialog.
3. `Escape` closes (already implemented).
4. On close: focus returns to the element that opened it.
5. `role="dialog"`, `aria-modal="true"`, `aria-labelledby` → title id.
6. Background is inert (`aria-hidden` on the app root, or the focus trap alone).

The same contract applies to `MobileActionSheet`, `ChatNavigatorDrawer`, `ProfileDrawer`
and the mobile launcher.

### Board (kanban) keyboard operation

Pointer-only drag is a 2.1 failure. Minimum viable keyboard path:

- `Tab` into a card → `Enter` opens it (this already works via the card link).
- `Ctrl/Cmd + ←/→` on a focused card moves it to the previous/next column.
- Moving must announce the result (`aria-live`: "Moved to In progress").

---

## 4. Screen-reader requirements per surface

| Surface | Requirement |
| --- | --- |
| Chat | Message list is a `log` / `feed`; author and role are announced (`aria-label="codx-junior said"`); streaming text uses `aria-live="polite"` with a **pause** control |
| Tool / step trace | Each step is a list item with its state in text (`running`, `done`, `failed`) — never icon-only |
| Board | Columns are `role="list"`, cards are list items with the status in text; counts announced |
| Tables | Real `<table>`/`<th scope>`; sort state via `aria-sort` |
| Tabs | `role="tablist"/"tab"/"tabpanel"`, `aria-selected`, roving `tabindex` (tab bar already does this) |
| Diffs | Add/remove conveyed by prefix characters and text, not only by green/red |
| Live views (VNC browser) | An accessible alternative summary of what the agent is doing — the canvas is opaque to assistive tech |
| Toasts | `aria-live="polite"`, `role="status"`; errors `role="alert"` |
| Icons | Decorative → `aria-hidden="true"`; meaningful → `aria-label` |

---

## 5. Motion, timing and flashing

- Minimum transition duration `150ms`, maximum `300ms` (except the mobile sheet
  `240ms` curve). No animation over `400ms`.
- `prefers-reduced-motion: reduce` disables transforms **globally**, not only in the
  mobile shell (today: `base.css` covers the mobile shell only).
- No flashing above 3 Hz. Spinners are the only infinite loops allowed.
- Streaming text must not auto-scroll if the user has scrolled up (respect manual scroll
  position — partially implemented in the chat scroller; make it a rule).
- Auto-dismissing toasts: `3000ms`, **paused on hover and on focus** (hover is
  implemented; focus is not).

---

## 6. Mobile specifics

- Minimum target `44×44px`, gap `8px` (product standard, above the 24px AA minimum).
- Inputs are `16px` minimum to prevent iOS zoom (already enforced by `base.css`).
- Safe areas respected: `env(safe-area-inset-top/bottom)` — used by the tab bar and
  toasts; must also apply to full-screen modals and bottom sheets.
- Landscape: the shell must remain usable at `667×375`; the tab bar must not overlap the
  composer.
- No hover-only affordances: row actions that appear on hover must be permanently
  visible on touch.

---

## 7. Testing protocol (per release)

1. **Automated:** Lighthouse accessibility ≥ 90 on Home, Chat, Board, Settings (both
   themes, desktop + mobile).
2. **Keyboard-only:** complete F1 (ask → result) and F2 (board move) without a mouse.
3. **Screen reader:** one pass with NVDA (Windows) or VoiceOver (macOS) over Chat and
   Board.
4. **Zoom/reflow:** 200% at 1280px; 320px width (reflow) without page-level horizontal
   scroll.
5. **Contrast:** automated pass on the token pairs listed in `color-system.md` §5.
6. **Reduced motion:** enable the OS setting; confirm no transform/transition runs.

Record results in the release notes; regressions block release.

---

## 8. Definition of Done for a component

- [ ] All states keyboard-reachable and focus-visible.
- [ ] `aria-*` correct (role, name, state) and verified with one screen reader.
- [ ] Contrast verified in **both** themes for text, borders of controls, icons and focus.
- [ ] Colour is never the only carrier of meaning.
- [ ] Touch target ≥ 44px on mobile.
- [ ] Motion respects reduced-motion.
- [ ] Announced when it appears, changes or fails (`aria-live` where relevant).
