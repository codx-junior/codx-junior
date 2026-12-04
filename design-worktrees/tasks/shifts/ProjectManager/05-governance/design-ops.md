# Design Operations & Adoption Roadmap

How this documentation stays true, who changes it, and in which order the work lands.

---

## 1. Ownership

| Area | Owner | Decides |
| --- | --- | --- |
| Brand platform, logo, voice | Whoever owns marketing/brand | Naming, logo usage, tone, external assets |
| Colour, typography, foundations | Design lead (`Designer` profile) | Tokens, scales, component anatomy |
| Implementation | Frontend | How tokens become CSS/Vue; may veto on cost, not on intent |
| Accessibility | Whoever signs the release | Conformance statement, blocking regressions |
| This folder | Design lead | Merges to `design/` |

One owner per area. A change to brand values requires brand-owner approval **in the PR
description**, not in a chat.

---

## 2. Versioning

`design/` version follows the product's **design** version, not the app version:

| Version | Meaning |
| --- | --- |
| `0.x` | Proposal stage — tokens may change without migration |
| `1.0` | Tokens implemented in code, two themes live, logo exists |
| `1.x` | Additive: new components, new docs. No breaking token renames |
| `2.0` | Breaking: a token is renamed/removed, a theme is dropped |

Every breaking change needs a migration note in this file's changelog section and a
grep-able list of the call sites.

### Changelog

| Date | Version | Change |
| --- | --- | --- |
| — | 0.1 | Initial audit + brand platform, colour, typography, foundations, core components, IA, accessibility, assets |
| 2026-11-19 | 0.2 | Orchid palette (`#B95AB7` primary, `#8F008F` action, `#DC4BB7` accent) replaces magenta; type scale raised to 125%; company workspace is the reference implementation |

---

## 3. Change process

```
idea → issue (in this project's board, column "Design")
     → draft in a branch touching design/** only
     → review by: design lead (intent) + frontend (feasibility) + a11y (contrast/focus)
     → merge → if it changes values, update tokens/design-tokens.json and regenerate CSS
```

Rules:

1. **Docs before code.** A new colour, radius, spacing step or component pattern is
   added here first. Code that introduces an undocumented value is a review reject.
2. **Tokens are the contract.** If `design-tokens.json` and a component disagree, the
   token wins and the component is the bug.
3. **No silent brand changes.** Recolouring a logo, renaming a product surface or
   dropping a theme is a `2.0` event.
4. **Evidence beats opinion** in reviews: a contrast number, a screenshot at 390px, a
   keyboard walkthrough.

---

## 4. Review checklist (paste into any PR touching UI)

```
[ ] Uses tokens (no raw hex, no arbitrary px, no new radius)
[ ] Both themes checked (dark + light)
[ ] Checked at 390 / 768 / 1024 / 1280 / 1920 px
[ ] isMobile true AND false paths checked (≤1024px uses the mobile shell)
[ ] All six states: default / hover / focus-visible / active / disabled / loading
[ ] Keyboard: reachable, operable, focus visible, Escape closes overlays
[ ] Contrast verified for text, control borders, icons, focus ring
[ ] Colour is never the only meaning carrier
[ ] Touch targets ≥ 44px on mobile
[ ] Copy follows voice-and-tone.md (sentence case, units, error formula)
[ ] Empty / filtered-empty / loading / error / permission / offline states designed
[ ] Icon: one set, aria-hidden when decorative, aria-label when icon-only
[ ] New portal surface uses the z-ladder (foundations.md §6)
```

---

## 5. Adoption roadmap

Sequenced so each phase removes a class of future inconsistency. Effort: S ≤ 2 days,
M ≤ 1 week, L > 1 week (one frontend).

### Phase 0 — Stop the drift (≈3 days)
| Task | Effort | Why |
| --- | --- | --- |
| Delete `daisy-override.css` and `assets/logo.svg`; keep the two `assets/themes/*.css` (now v0.2) for phase 1 wiring | S | Dead/incorrect brand code (audit §2, §8) |
| Fix the broken `@font-face`, adopt the mono stack | S | Real rendering bug (typography §2) |
| Retire indigo from the `Designer` profile; point it at this folder | S | Third palette (§1) |
| CI guard: no raw hex outside `tokens.css` | S | Prevents regression at the source |

### Phase 1 — Tokens live (≈1 week)
| Task | Effort |
| --- | --- |
| Generate `tokens.css` from `design-tokens.json` (`@theme`) | M |
| Register exactly two daisyUI themes: `codx-junior-dark` (default), `codx-junior-light` | M |
| Restrict `ThemeSelector` to those two (others behind a debug flag) | S |
| Per-theme `--color-primary` (orchid `#B95AB7`; action `#8F008F`; pink text `#EF8BD4` on dark) | S |

**Exit criteria:** contrast checks pass in both themes; the app looks the same to users
except for the corrected palette and the 125% type scale.

### Phase 2 — Corporate image assets (≈2 weeks, design-led)
| Task | Effort |
| --- | --- |
| Vector logo system + all variants (logo-system.md) | M |
| Favicon / PWA / OG image set | S |
| Sidebar wordmark replaced by the SVG lockup | S |
| Re-shoot the product screenshot set on the new tokens | M |
| Deck + one-pager templates | M |

**Exit criteria:** no surface still uses a raster-only mark; the asset checklist in
`04-assets/asset-guidelines.md` §8 is green.

### Phase 3 — Components (≈3 weeks)
Modal focus trap + `z-160` → shared `DataTable` → Button/Input/Badge recipes →
handover banner → chat message spec → empty states + local avatar fallback.
(Order and rationale: `02-design-system/components.md` §16.)

### Phase 4 — UX debt (≈2 weeks)
Single "Everything" launcher shared by desktop and mobile · one navigation model ·
keyboard operation for the board · `aria-live` for streaming.

### Phase 5 — Governance (ongoing)
Design review in the PR template · accessibility statement published · design system
published (Storybook or the wiki) · quarterly brand audit with screenshots.

---

## 6. Metrics that tell you it is working

| Metric | Baseline | Target |
| --- | --- | --- |
| Distinct brand palettes in the repo | 3 | 1 |
| daisyUI themes offered to users | 35 | 2 |
| Raw hex literals outside `tokens.css` | many | 0 |
| Lighthouse accessibility (Home / Chat / Board) | unknown | ≥ 90 |
| Contrast failures on primary screens | ≥ 1 (orchid on dark) | 0 |
| Components without a documented spec | majority | core set documented |
| Screenshots older than the current theme | all | 0 |

---

## 7. Open decisions (need a human, not more analysis)

| # | Decision | Owner | Blocking |
| --- | --- | --- | --- |
| 1 | Logo: glyph + wordmark **or** typographic-only? | Brand | Phase 2 entirely |
| 2 | Adopt a licensed webfont for marketing/headings, or stay 100% system? | Brand | Typography §2 |
| 3 | Keep tablets (641–1024px) on the mobile shell, or build a compact desktop? | Design + PM | IA, layout rules |
| 4 | Is `codx-junior-light` a supported theme or a convenience? | Product | Colour work, QA matrix |
| 5 | Do profiles get individual avatars as part of the brand system? | Design | Asset set |

Until 1–3 are answered, Phases 2–4 can only partially proceed. Everything in Phase 0–1
is safe to start immediately.
