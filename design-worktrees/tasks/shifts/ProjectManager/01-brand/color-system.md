# Colour System

**Status:** v0.2 — **palette live in the company workspace**
(`client/src/assets/company.css`); the rest of the app still runs on stock daisyUI
themes until `tokens.css` is generated. See `00-audit/ui-audit.md` §2 and
`05-governance/design-ops.md` phase 1.

Contrast ratios below are computed with the WCAG 2.1 relative-luminance formula
against the stated backgrounds. The machine-readable values live in
`tokens/design-tokens.json` (`color.contrast`).

---

## 1. What changed in v0.2 (and why)

The shipped v0.1 palette used magenta `#CC0099` as the primary and pink `#FF69B4`
as the dark-mode text colour. Two problems survived contact with the real UI:

- magenta at full saturation dominated dense surfaces — every badge, progress bar
  and active row competed for attention;
- the magenta → purple pair had a hard hue jump, so gradients and charts read as
  two brands rather than one family.

v0.2 replaces the core with a single **orchid → pink** family and moves saturated
purple to the action layer:

| Role | v0.1 | v0.2 | Use |
| --- | --- | --- | --- |
| Brand primary | `#CC0099` magenta | **`#B95AB7`** orchid | fills, tints, graphics, focus, brand accents |
| Action / CTA | `#CC0099` (same as primary) | **`#8F008F`** violet | the filled call-to-action, white label |
| Accent | `#F530A8` / `#FF69B4` | **`#DC4BB7`** pink | highlights, progress, charts, active icon tiles |

`#8F008F` is not new — it was already the brand secondary. v0.2 promotes it to the
**action** colour so the brand colour can be soft while the button stays loud
(8.2:1 with white), and it demotes saturated magenta to a retired value.

> **Retired:** `#CC0099` (v0.1 primary), `#CC049C` (near-miss from the dead
> `daisy-override.css`) and `#6366F1` (the old Designer indigo). Do not reintroduce
> them. `#CC0099` remains only in historical audit/mockup files.

---

## 2. Brand ramps (source of truth)

### Orchid (primary signature)

| Token | Hex | OKLCH | Use |
| --- | --- | --- | --- |
| `brand.orchid.50` | `#FAF0F9` | `oklch(96.5% 0.016 329)` | Tinted background (light) |
| `brand.orchid.100` | `#F4E6F4` | `oklch(94.0% 0.024 326)` | Selected row / active nav (light) |
| `brand.orchid.200` | `#E9CDE7` | `oklch(87.9% 0.046 328)` | Borders on tint |
| `brand.orchid.300` | `#DBA7D8` | `oklch(79.2% 0.089 328)` | Soft text on dark |
| `brand.orchid.400` | `#CB7FC8` | `oklch(70.1% 0.133 328)` | Hover on dark |
| `brand.orchid.500` | **`#B95AB7`** | `oklch(61.6% 0.168 328)` | **Brand. Fill, tint, graphic** |
| `brand.orchid.600` | `#A948A7` | `oklch(56.3% 0.172 328)` | Pressed / hover on light |
| `brand.orchid.700` | **`#8F008F`** | `oklch(45.6% 0.210 328)` | **Action fill** (white text, 8.2:1) |
| `brand.orchid.800` | `#6B006B` | `oklch(37% 0.170 328)` | Deep accent, charts |
| `brand.orchid.900` | `#4A0A47` | `oklch(29.3% 0.119 330)` | Tinted dark background |

Orchid `500` is the brand value that appears on screen. It is **not a body-text
colour**: 4.0:1 on white and 3.6:1 on the dark canvas — AA large/UI only.

### Pink (accent, speed, "now")

| Token | Hex | OKLCH | Use |
| --- | --- | --- | --- |
| `brand.pink.50` | `#FDF0F9` | `oklch(96.8% 0.018 337)` | Tinted background |
| `brand.pink.100` | `#FBE0F3` | `oklch(93.4% 0.039 337)` | Selected row |
| `brand.pink.200` | `#F6C3E7` | `oklch(87.3% 0.074 337)` | Borders on pink tint |
| `brand.pink.300` | **`#EF8BD4`** | `oklch(76.5% 0.150 338)` | **Primary text/icon on dark** (6.5:1) |
| `brand.pink.400` | `#E66BC6` | `oklch(70.4% 0.185 338)` | Hover on dark |
| `brand.pink.500` | **`#DC4BB7`** | `oklch(64.7% 0.213 339)` | **Brand accent** |
| `brand.pink.600` | `#C43AA6` | `oklch(58.7% 0.207 338)` | Pressed, 4.7:1 on white |
| `brand.pink.700` | `#A32B8B` | `oklch(50.9% 0.186 337)` | Deep accent, charts |
| `brand.pink.800` | `#7C1E69` | `oklch(41.7% 0.153 337)` | — |
| `brand.pink.900` | `#4F1443` | `oklch(30.9% 0.106 337)` | — |

Pink `500` on white is 3.7:1 and on the dark canvas 4.0:1. Use it as a **fill**
(then the label is the plum ink `#1E0A22`: 5.1:1) or as a non-text accent. On dark,
pink text is `#EF8BD4` (6.5:1).

### Violet (secondary, depth)

| Token | Hex | Use |
| --- | --- | --- |
| `brand.purple.400` | `#C24AC2` | Secondary text on dark (legacy) |
| `brand.purple.500` | `#B000B0` | Secondary fill |
| `brand.purple.600` | **`#8F008F`** | **Action / secondary.** Fill and gradient only on dark |
| `brand.purple.700` | `#6B006B` | Gradient end, pressed |

> `#8F008F` on the dark canvas is **1.8:1** — a *fill* colour only.
> Never use it for text on dark.

### Action tokens

| Token | Value | Rule |
| --- | --- | --- |
| `brand.action.bg` | `#8F008F` | Filled CTA, both themes |
| `brand.action.hover` | `#7A007A` | Pressed / hover (10.0:1 with white) |
| `brand.action.content` | `#FFFFFF` | 8.2:1 on the CTA fill |
| `brand.action.ink` | `#1E0A22` | Plum ink on orchid / pink fills |

The action tokens are what `.cp-cta-dark` and DaisyUI's `--color-secondary` consume
in the company shell. There is exactly **one** filled action colour per theme —
violet — so a dashboard never shows two competing "primary" buttons.

---

## 3. Neutrals (surfaces & text)

The neutral ramp is **blue-slate** (hue ≈ 240–250), not pure grey: it keeps pink
from vibrating and matches the product's "workbench" feel. **No change in v0.2.**

### Dark (default theme)

| Token | Value | Hex (reference) | Use |
| --- | --- | --- | --- |
| `surface.base` | `oklch(18% 0.04 240)` | ≈ `#1F2937` | App canvas |
| `surface.raised` | `oklch(22% 0.04 240)` | ≈ `#273244` | Panels, cards, sidebar |
| `surface.overlay` | `oklch(26% 0.04 240)` | ≈ `#2F3A4D` | Modals, popovers, hover |
| `surface.sunken` | `oklch(15% 0.03 240)` | ≈ `#161E29` | Code blocks, wells, inputs |
| `border.subtle` | `base-content / 5%` | — | Dividers |
| `border.default` | `base-content / 10%` | — | Cards, inputs |
| `border.strong` | `base-content / 20%` | — | Active/focus borders |
| `text.primary` | `oklch(96% 0.02 240)` | ≈ `#F3F4F6` | Body |
| `text.secondary` | `base-content / 70%` | — | Labels, metadata |
| `text.tertiary` | `base-content / 55%` | — | Hints, timestamps |
| `text.disabled` | `base-content / 40%` | — | Disabled |

### Light

| Token | Hex | Use |
| --- | --- | --- |
| `surface.base` | `#FFFFFF` | Canvas |
| `surface.raised` | `#FAFAFC` | Panels |
| `surface.overlay` | `#F0F0F5` | Modals, hover |
| `surface.sunken` | `#F3F4F6` | Code, wells |
| `text.primary` | `#14141E` | Body |
| `text.secondary` | `#3F3F52` | Labels |
| `text.tertiary` | `#6B7280` | Hints |

**Rule of opacity:** hierarchy is built with *opacity of `base-content`*, never with a
new grey. This is what keeps 400+ components visually consistent across both themes.

---

## 4. Semantic colours

Identical hues in both themes; only lightness changes. **No change in v0.2.**

| Token | Dark | Light | Meaning |
| --- | --- | --- | --- |
| `info` | `oklch(75% 0.22 220)` | `#4696DC` | Neutral information, links |
| `success` | `oklch(68% 0.28 140)` | `#3CB450` | Saved, passed, merged, connected |
| `warning` | `oklch(82% 0.26 70)` | `#FFB428` | Budget, retry, degraded, needs review |
| `error` | `oklch(68% 0.32 25)` | `#F05050` | Failed, destructive, blocked |

**Never** use `danger`/`error` red for decoration, and **never** use brand orchid or
pink to signal an error state — orchid means *codx-junior*, not *bad*.

---

## 5. Contrast verification (the part that constrains the design)

Measured against the dark canvas `#1F2937` and white:

| Foreground | On `#1F2937` (dark) | On `#FFFFFF` (light) | AA body (4.5) | AA large / UI (3.0) |
| --- | --- | --- | --- | --- |
| `#B95AB7` orchid | **3.6 : 1** ❌ | **4.0 : 1** ❌ | fails both | passes both |
| `#DC4BB7` pink | **4.0 : 1** ❌ | **3.7 : 1** ❌ | fails both | passes both |
| `#8F008F` violet | **1.8 : 1** ❌ | **8.2 : 1** ✅ | fill only on dark | fails on dark |
| `#EF8BD4` pink 300 | **6.5 : 1** ✅ | 2.2 : 1 ❌ | dark text only | — |
| `#FFFFFF` on `#8F008F` fill | — | **8.2 : 1** ✅ | ✅ buttons | ✅ |
| `#1E0A22` ink on `#B95AB7` fill | — | **4.6 : 1** ✅ | ✅ | ✅ |
| `#1E0A22` ink on `#DC4BB7` fill | — | **5.1 : 1** ✅ | ✅ | ✅ |
| `#FFFFFF` on `#B95AB7` fill | — | **4.0 : 1** ❌ | ❌ | ✅ |
| `#FFFFFF` on `#DC4BB7` fill | — | **3.7 : 1** ❌ | ❌ | ✅ |

### The five resulting rules

1. **Orchid and pink are fills, tints and graphics — not body text.** On dark,
   text in the brand family is pink `#EF8BD4` (6.5:1). On light, text in the brand
   family is violet `#8F008F` (8.2:1).
2. **On dark, violet is never text.** Gradient stops and chart series only.
3. **Filled actions are violet with white labels.** `#8F008F` is the only fill that
   clears AA body with white (8.2:1); it is the single CTA colour in both themes.
4. **Pink/orchid fills need the plum ink.** White on pink fails; `#1E0A22` on pink
   passes (5.1:1) and on orchid passes (4.6:1). DaisyUI's `--color-primary-content`
   and `--color-accent-content` are therefore `#1E0A22`, not white.
5. **Never use brand colour to mean "error".** Error is red; brand is identity.

The company shell implements these rules through its `--cp-accent-ink` /
`--cp-secondary-ink` pairs (light `#8F008F`; dark `#EF8BD4` / `#E0A9DD`), and by
rescoping `.text-primary`, `.text-secondary`, … to those inks.

---

## 6. Application map (what gets which colour)

| Surface / element | Dark | Light |
| --- | --- | --- |
| App canvas | `surface.base` | `surface.base` |
| Sidebar | `surface.base` + right border `border.subtle` | `surface.raised` |
| Panel / tab bar | `surface.raised` | `surface.raised` |
| Card | `surface.raised` + `border.subtle` | `#FFF` + `border.default` |
| Modal | `surface.overlay` + `border.default` | `#FFF` + `border.default` |
| Primary button / CTA | `#8F008F` fill, white text | same |
| Secondary button | `base-content/5` fill, `base-content/80` text | `base-content/5` |
| Ghost button | transparent → `base-content/5` hover | same |
| Destructive button | `error` fill, white text | `error` fill |
| Focus ring | `primary/50`, 2px | `primary/50`, 2px |
| Active nav item | `#B95AB7` at 16% bg + `#EFC9EC` text | `#F4E6F4` bg + `#8F008F` text |
| Selected tab (dockview) | `text.primary` + `primary` underline | same |
| AI-authored content | 2px `primary/30` left border | same |
| Human-authored content | 2px `neutral/30` left border | same |
| Code block | `surface.sunken` | `surface.sunken` |
| Diff add / remove | `success/15` / `error/15` bg | `success/10` / `error/10` |
| Charts (series order) | `orchid` → `violet` → `pink` → `info` → `success` → `warning` → `error` | same |

The accent pink is for *state and motion* (progress, live indicator, active icon
tile), not for every second surface. Two pinks and two orchids on one screen means
the hierarchy has collapsed.

---

## 7. Data-visualisation palette

Ordered series, chosen for hue separation in both themes:

```
1  #B95AB7   orchid    (brand primary)
2  #8F008F   violet    (action / secondary)
3  #DC4BB7   pink      (accent)
4  #4696DC   info blue
5  #3CB450   success green
6  #FFB428   warning amber
7  #F05050   error red
8  #14B8A6   teal      (only in charts)
```

Rules: sequential = single hue, 4 steps of lightness; categorical = the order above;
never more than 6 series on one chart; always pair colour with a label or pattern.
The company dashboard's activity chart uses orchid / pink / red in that order.

---

## 8. The 10% rule

Measured on any primary screen, brand orchid + pink together should cover **≤ 10% of
pixels** — a primary button, an active nav item, a status dot, a chart line. If a
screen is more than ~10% brand colour, the design has lost hierarchy: reduce the
accent surface, do not add another colour.

---

## 9. Implementation notes

- **Company workspace (live):** `client/src/assets/company.css`. The `--cp-*`
  variables are the workspace palette; they are mirrored into daisyUI's `--color-*`
  inside `.company-shell` so stock components follow the theme. Classic names such
  as `--cp-lime` are legacy and now hold the **pink accent** (`#DC4BB7`), not green.
- **DaisyUI themes:** `client/src/assets/themes/codx-junior-light.css` and
  `codx-junior-dark.css` carry the same values. They are still not imported by the
  entry point — the audit's phase-1 wiring is still pending.
- **Retired:** `client/src/assets/daisy-override.css` (35 themes, `#CC049C`) is dead
  code and must be deleted, not re-tinted.
- Emit the tokens once, as CSS variables on `:root` / `[data-theme]`, generated from
  `tokens/design-tokens.json`.
- Prefer **OKLCH** definitions: the dark/light relationship then becomes a lightness
  swap instead of a separate palette.
- Opacity is expressed with `color-mix(in oklab, var(--color-base-content) 70%, transparent)`
  — the pattern already used in `base.css`, and it degrades correctly.
- **Do not** add a third theme. Two themes, one brand.
