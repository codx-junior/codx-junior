# Logo System

**Status:** ⚠️ **gap.** The brand currently has no vector logo and no formal lockup.
This document defines what must be produced, how it is used, and what is forbidden —
so the asset work can be commissioned without further decisions.

---

## 1. Current state (audited)

| Asset | Path | Format | Notes |
| --- | --- | --- | --- |
| **Supplied artwork (authoritative)** | `design/resources/logo.png` | PNG, 267 × 266, alpha | The authentic mark as handed over: folded ribbon, bands at 90°/45°, magenta → violet gradient, hollow transparent centre. The supplied gradient predates the v0.2 palette; re-export it as orchid → violet (`#B95AB7 → #8F008F`) when vectorising. **Raster only — no SVG/AI master.** Embedded by `design/playbook/index.html` |
| App icon / avatar / favicon source | `client/public/only_icon.png` | PNG | Used by `index.html` (`rel="icon"`), `Logo.vue`, `CodxJuniorLogo.vue`, sidebar rail, `content="only_icon.png"` in docs |
| Alternate mark | `client/public/demo_icon.png` | PNG | Not referenced by the app entry point |
| Favicon | `client/public/favicon.ico` | ICO | Present |
| Second icon copy | `client/public/public/icon.png` | PNG | Legacy nested folder |
| "Brand" svg | `client/src/assets/logo.svg` | SVG | ❌ **is the Vue.js logo** (`#41b883` / `#34495e`) — scaffolding leftover |
| Wordmark | rendered as HTML text | — | `DesktopSidebar.vue`: `<span class="text-codx-secondary">codx-</span><span class="text-codx-secondary">junior</span>` |
| Marketing imagery | `docs/public/images/NOV2025/*.png` (banner, avatars, screenshots) | PNG | Raster only |

**Verdict:** the mark is a single raster file. There is no monochrome version, no
horizontal lockup, no clear-space rule, no minimum size, no dark/light variant, and
no source file. Any new surface (deck, README badge, marketplace listing, favicon
at 16px) is currently a guess.

---

## 2. The mark — what it must express

1. **`codx-` is the signature.** The prefix is short, technical, and already lives in
   the UI chrome. The logo must read `codx` before it reads `junior`.
2. **Junior = the teammate.** Not a mascot, not a robot face. If a glyph is used, it
   is abstract: a *node*, a *prompt caret*, a *commit branch*, a *hand-off arrow*.
3. **It must survive 16px.** If it needs more than two shapes, it fails.

### Recommended construction (decision to ratify)

- **Glyph:** the `x` of *codx* treated as a **connection node** — two crossing
  strokes with one dot at the intersection. Geometric, 2 shapes, works at 16px.
- **Wordmark:** lowercase `codx-junior` set in the interface family, `-0.01em`
  tracking, `600` weight, with the hyphen in brand orchid.
- **Lockups:** horizontal (glyph + wordmark), stacked (glyph above wordmark),
  glyph-only (app icon, favicon, avatar).

> Alternative if a purely typographic brand is preferred: keep the wordmark as the
> only logo and use the orchid hyphen as the glyph. Cheaper, still distinctive, and
> it removes the icon problem entirely. **Decide between these two and stop.**

---

## 3. Anatomy & construction rules

| Rule | Value |
| --- | --- |
| Glyph geometry | Strokes on a 4-unit grid; stroke width = 1/8 of glyph height |
| Glyph corner radius | `--radius-field` (6px at 1×) applied optically, rounded joins |
| Wordmark optical size | Cap height equals 0.72 × glyph height in the horizontal lockup |
| Gap glyph → wordmark | 0.5 × glyph width |
| Clear space (all sides) | ≥ 0.5 × glyph height, and never less than the height of the `c` |
| Minimum sizes | Glyph-only: **16px**. Horizontal lockup: **88px wide**. Stacked: **64px wide** |
| Backgrounds | Dark canvas (`#1F2937`) → orchid/pink mark; light canvas → orchid/violet mark; photo → monochrome white mark only if contrast ≥ 4.5:1 |

---

## 4. Colour variants (all four are mandatory deliverables)

| Variant | Glyph | Wordmark | Use |
| --- | --- | --- | --- |
| **Primary** | Orchid → violet gradient `#B95AB7 → #8F008F` (supplied PNG still shows the v0.1 magenta ramp) | `#FFFFFF` (dark bg) / `#111827` (light bg) | Marketing, product chrome, docs header |
| **Monochrome dark** | `#111827` | `#111827` | Invoices, print, fax-grade contexts, partner decks on white |
| **Monochrome light** | `#FFFFFF` | `#FFFFFF` | Photos, video overlays, dark banners |
| **Single-colour brand** | `#B95AB7` | `#B95AB7` | One-colour print, embroidery, favicon fallback |

Gradient direction: **135°** (top-left → bottom-right), always. Never reverse it, never
apply it to the wordmark.

---

## 5. Misuse (hard "no")

- ❌ Stretch, squash, rotate, outline, or add a drop shadow.
- ❌ Recolour outside the four variants (no teal, no indigo, no "AI purple").
- ❌ Place the wordmark on a busy photo without the monochrome-light variant.
- ❌ Re-type the wordmark in a different font, in caps, or with a space (`codx junior`).
- ❌ Put the lockup inside another shape (rounded card, circle) — except the app icon,
  where the canvas is a rounded square.
- ❌ Animate the logo on every page load. One optional reveal on the landing page only.
- ❌ Use the product logotype as a bullet, an avatar, or a spinner.

---

## 6. App icon & favicon

| Size | Content | Notes |
| --- | --- | --- |
| 16 / 32 px | Glyph only, single-colour orchid on transparent | Must be legible; test at 16px before approval |
| 180 px | Glyph on rounded-square `#1F2937`, orchid gradient, radius 22.5% (iOS) | `apple-touch-icon.png` |
| 192 / 512 px | Same as 180 | PWA `manifest.json` (`client/public/public/manifest.json` exists — wire it) |
| 1024 px | Master source | Keep in `design/04-assets/logo/` |

Current favicon is `only_icon.png`; keep that filename until the manifest is updated,
then switch to `favicon.svg` + PNG fallbacks to avoid breaking `index.html`.

---

## 7. File & naming conventions

```
design/04-assets/logo/
  codx-junior-logo-primary.svg
  codx-junior-logo-mono-dark.svg
  codx-junior-logo-mono-light.svg
  codx-junior-logo-single.svg
  codx-junior-logo-horizontal.svg
  codx-junior-logo-stacked.svg
  codx-junior-glyph.svg
  codx-junior-glyph-16.png
  codx-junior-glyph-180.png
  codx-junior-glyph-192.png
  codx-junior-glyph-512.png
  codx-junior-glyph-1024.png
  codx-junior-og-1200x630.png
```

Rules: lowercase, hyphenated, `codx-junior-` prefix, no spaces, no dates in filenames
(version lives in the folder's `CHANGELOG.md`), SVG optimised (SVGO, no embedded
rasters, no `<style>` blocks — inline `fill` only so the file can be recoloured).

---

## 8. Production checklist (Definition of Done)

- [ ] Master vector source exists in an editable format (Figma/Affinity/Illustrator)
      and is exported to `design/04-assets/logo/` as optimised SVG.
- [ ] All four colour variants + three lockups exported.
- [ ] Glyph rendered at 16 / 32 / 180 / 192 / 512 / 1024 px and visually checked.
- [ ] Clear-space and minimum-size rules annotated on a one-page spec sheet (PDF).
- [ ] `favicon.ico` + `apple-touch-icon.png` + PWA manifest icons regenerated.
- [ ] `client/src/assets/logo.svg` (the Vue logo) **deleted**; all references moved to
      the brand glyph. Verify: `rg "assets/logo.svg" client/src`.
- [ ] Wordmark in `DesktopSidebar.vue` replaced by the SVG lockup (or the two spans
      differentiated: `codx-` orchid, `junior` foreground).
- [ ] OG image (1200×630) produced for link previews.
