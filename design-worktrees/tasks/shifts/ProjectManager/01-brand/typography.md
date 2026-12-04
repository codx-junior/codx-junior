# Typography

**Status:** v0.2 — **type scale raised to 125%** of the v0.1 scale and implemented in
the company workspace (`client/src/assets/company.css`); the rest of the app still
uses stock Tailwind sizes until `tokens.css` lands.

The product has **two voices**: the interface speaks in a neutral system UI font, the
machine speaks in monospace. Everything else is scale and rhythm.

---

## 1. The two voices (the core rule)

| Voice | Face | Applies to |
| --- | --- | --- |
| **Interface** | system UI sans (company workspace: Inter first in the stack) | Chrome, buttons, labels, headings, prose, chat messages |
| **Machine** | monospace | Commands, paths, hashes, diffs, logs, token counts, IDs, JSON, YAML, code |

> Test: if a user could copy the string into a terminal and it would mean something,
> it is monospace. This single rule is what makes the product read as *technical and
> calm* instead of *generic SaaS*.

---

## 2. Families

### Interface (in use today)

```css
--font-sans: system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue",
             Arial, "Noto Sans", sans-serif;
```

The company workspace leads with `Inter` (`--cp-font`) because that surface ships its
own density; the fallback chain is the same system stack. Keep the system stack as the
default elsewhere.

Why keep the system stack rather than ship a webfont:

- zero load cost on a product whose critical path is already heavy (Monaco, dockview);
- native feel and correct hinting on every OS;
- no licensing question for a company that has none yet.

**If (and only if) a signature typeface is wanted for marketing/decks**, choose one
variable sans with a wide weight range and a technical personality, and use it
**only** for headings ≥ 30px and marketing surfaces. Never for UI body text — mixing a
webfont into dense tables is where consistency dies.

### Machine (fix required)

Today:

```css
@font-face {
  font-family: Droid Sans Mono;
  src: url("https://fonts.googleapis.com/css?family=Droid Sans Mono"); /* ❌ a stylesheet, not a font */
}
```

A CSS URL cannot be a font `src`, so the face never loads and the browser falls back
to generic `monospace`. Two acceptable outcomes:

| Option | Value | Note |
| --- | --- | --- |
| **A. System mono** (recommended) | `ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace` | Zero cost, no licence, correct everywhere |
| **B. Shipped mono** | Self-host one variable mono (`woff2`, subset Latin) in `client/public/fonts/` | Needed only if brand consistency in code samples across OSes is a requirement |

Either way, **remove the broken `@font-face`** and stop referencing a remote font.

---

## 3. Scale — 125% of v0.1

Nine steps. Body is **17.5px** in dense product surfaces and **20px** in reading
surfaces (chat prose, docs). Never below **15px**, except for the mobile tab-bar label
(**12.5px**, an accepted exception because the label is redundant with a 20px icon).

| Token | Size | Line height | Weight | Tracking | Use |
| --- | --- | --- | --- | --- | --- |
| `text.display` | 45px / 2.8125rem | 50px | 600 | -0.02em | Landing hero, empty states |
| `text.h1` | 30px / 1.875rem | 40px | 600 | -0.01em | View titles, page headers |
| `text.h2` | 25px / 1.5625rem | 35px | 600 | -0.01em | Section headers, modal titles |
| `text.h3` | 20px / 1.25rem | 30px | 600 | 0 | Card titles, group headers |
| `text.body` | 17.5px / 1.09375rem | 25px | 400 | 0 | Default UI text |
| `text.body-lg` | 20px / 1.25rem | 32.5px | 400 | 0 | Chat prose, docs, settings descriptions |
| `text.label` | 15px / 0.9375rem | 20px | 500 | 0.01em | Form labels, metadata, badges |
| `text.mono` | 16.25px / 1.015625rem | 25px | 400 | 0 | Inline code, IDs, counts |
| `text.code` | 17.5px / 1.09375rem | 25px | 400 | 0 | Code blocks (updated in v0.2 — see §5) |

The ratio is deliberate: `17.5 / 14 = 1.25`, the same visual result as browser zoom at
125%, but type-only so layout density does not collapse. Old → new pairs:

```
12 → 15   ·   13 → 16.25   ·   14 → 17.5   ·   16 → 20
18 → 22.5 ·   20 → 25      ·   24 → 30     ·   30 → 37.5   ·   36 → 45
```

### Weight usage

`400` body · `500` labels and interactive text · `600` headings only.
**Never `700+`** (with system UI it turns shouty), **never `300`** on dark
(hairlines disappear on low-DPI).

### Numbers

Any column of numbers (tables, costs, durations, token counts) uses
`font-variant-numeric: tabular-nums` and, where it is a machine value, monospace.
This is already the pattern in `DesktopSidebar.vue` (`font-mono font-semibold tabular-nums`)
and should become a rule, not a lucky habit.

---

## 4. Line length & density

| Context | Measure | Notes |
| --- | --- | --- |
| Chat message | 62–78 characters (`max-width: 800px`) | Centred column on wide screens |
| Documentation / wiki | 70 characters (`max-width: 68ch`) | — |
| Tables & logs | no limit — horizontal scroll allowed | Density wins; never wrap a hash |
| Forms | `max-width: 480px` per field group | Labels above, hints below |
| Modal body | `max-width: 672px` (`md:max-w-2xl`, as today) | — |

**Paragraph spacing** `15px` (`text.body`) between blocks, `0` between list items.
Line height grows with the type, not with spacing: the 4px/8px spacing grid is
unchanged, so 125% type does not turn the product into an airy marketing page.

---

## 5. Code typography (current vs target)

In `client/src/assets/main.css` (v0.2 sizes applied; the family is still the broken
Droid declaration):

```css
.view-code pre, .view-code code.hljs {
  font-family: "Droid Sans Mono", "monospace", monospace !important;  /* ❌ fix below */
  font-size: 17.5px !important;
  line-height: 25px !important;
  letter-spacing: 0px !important;
  font-feature-settings: "liga" 0, "calt" 0 !important;   /* ✅ keep: no ligature confusion */
  max-height: 600px !important;
}
```

Target:

```css
font-family: var(--font-mono);
font-size: 17.5px;        /* 125% scale; 20px is too large for side-by-side diffs */
line-height: 25px;        /* ratio 1.43 — must stay fixed, never em-based */
letter-spacing: 0;
font-feature-settings: "liga" 0, "calt" 0;  /* keep */
tab-size: 2;                                 /* add: 4 spaces breaks diff alignment */
```

Monospace line height must be an **absolute px value**, not relative: diff rows are
aligned by pixel, and any rounding drifts the gutter.

---

## 6. Headings semantics

- One `h1` per view (the view title in the header bar).
- Modal titles are `h2`; card titles inside a view are `h3`.
- The visual size never decides the heading level — use the tag the document outline
  needs and style separately (avoids the `h3`-styled-as-`h1` accessibility smell that
  exists in several dialogs today).

---

## 7. Truncation & overflow

| Content | Rule |
| --- | --- |
| Chat title / project name in a rail | Single line, `truncate`, tooltip with full value |
| File path | Truncate in the middle (`foo/…/bar.ts`), never at the end |
| Commit subject | Single line truncate; full text in the detail panel |
| Command / log line | No truncation. Wrap with hanging indent, or scroll horizontally |
| Table cell with a hash | No wrap; `overflow-x: auto` on the container |

---

## 8. Copy-in-code guidelines

```
✅ "Saved"                        ❌ "Successfully saved!"
✅ "12 files changed"             ❌ "12 file(s) changed"
✅ "3m 12s"                       ❌ "3 minutes and 12 seconds"
✅ "claude-sonnet-4-5"            ❌ "Claude Sonnet 4.5" (in a machine field)
✅ "codx-junior"                  ❌ "CodxJunior"
```

Capitalisation: sentence case for everything (`Save changes`, not `Save Changes`).
Exception: product/feature proper nouns (`Task Manager`, `Global Settings` — as already
used in `config/apps.js` titles).

---

## 9. Implementation — the company workspace scale

The company dashboard is the reference implementation because it is the densest
surface. `client/src/assets/company.css` defines the 125% scale once:

- named Tailwind utilities are remapped (`.text-xs` → 15px, `.text-sm` → 17.5px,
  `.text-base` → 20px, … `.text-3xl` → 37.5px);
- arbitrary `text-[Npx]` utilities are remapped to `1.25 × N` (rounded to the nearest
  half pixel), including the `!text-[Npx]` variants;
- the `.cp-*` helpers (`cp-eyebrow`, `cp-title`, `cp-display`, inputs, chart labels)
  carry the same scale;
- daisyUI controls are scaled through `--fontsize` (`.btn-xs` 13.75px, `.btn-sm`
  15px, `.btn` 17.5px) so stock buttons follow the workspace type;
- controls grow only where the text would clip (CTA 40px, chip 32px, input 38px).

Mobile keeps a higher floor than desktop: the 7–8.5px buckets resolve to 13px, the
9–9.5px buckets to 14.5px and the 10–10.5px buckets to 15.5px on phones. Inputs stay
at 16px to avoid iOS focus zoom.

When `tokens.css` is generated, this map is replaced by the same values from
`tokens/design-tokens.json`; until then the workspace CSS is the source of truth for
the shipped scale.

---

## 10. Checklist for a new surface

- [ ] Only the two voices (UI sans / mono); no third family.
- [ ] Type sizes come from the scale above; no one-off `text-[17px]`.
- [ ] Body ≥ 17.5px; nothing below 15px; the mobile tab label (12.5px) is the only exception.
- [ ] Numbers in columns are tabular (and mono if machine-generated).
- [ ] Line length within the measure for the context.
- [ ] Heading tags match the outline, not the visual size.
- [ ] Truncation rule applied per content type.
