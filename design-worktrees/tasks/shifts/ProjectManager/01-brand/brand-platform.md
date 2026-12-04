# Brand Platform

The foundation every other design decision derives from. Approved values live here;
change them here first, then propagate.

**Version:** 0.1 · **Status:** proposed baseline, pending sign-off.

---

## 1. What codx-junior is

**Category:** AI engineering companion — an agentic platform that plans, writes,
reviews and ships software *with* a team, and shows its work while doing it.

**One-line positioning**

> codx-junior is the AI teammate that runs your engineering workstream — boards,
> code, containers, browsers and docs — and lets a human take over at any moment.

**Mission**

> Give every engineering team a senior teammate that never loses context.

**What it is not**

| Not this | Because |
| --- | --- |
| A chatbot | The conversation is only the input surface; the output is commits, cards, containers, deployments |
| A code autocomplete | Most value happens outside the editor: boards, reviews, infra, knowledge |
| A "no-code" tool | The primary user reads diffs and YAML for a living |
| A toy demo | Long sessions, real repositories, multi-hour runs, budget metering |

---

## 2. Who we design for

| Persona | Context | What they need from the UI |
| --- | --- | --- |
| **The operator** (solo dev / solopreneur) | One person, many hats, phone + laptop | Speed. One-tap access, no ceremony, status at a glance |
| **The team lead / manager** | Cross-project view, delivery questions | Aggregation, trends, blockers, "what will be late" |
| **The platform engineer** | Containers, logs, sessions | Density, precision, copy-paste, no hidden state |
| **The reviewer** | Diffs, PRs, risks | Trust signals: what changed, why, by whom, what could break |

**Shared context — design for this, not for the exception:**

- Session length **1–3+ hours**; the interface is a *workplace*, not a landing page.
- Desktop-first, **mobile-adaptive but mobile-complete** (chat, board, review on a phone).
- Screen luminance matters: dark is the default, not an aesthetic choice.
- Users are technical: they tolerate density, they do not tolerate ambiguity.

---

## 3. Brand personality

Five traits, each with a *do* and a *don't* so it is testable.

| Trait | Do | Don't |
| --- | --- | --- |
| **Competent, not boastful** | Show the evidence: file, diff, log, timestamp | "Revolutionary AI superpowers" |
| **Calm under load** | Quiet surfaces, one accent, stable layout while streaming | Flashing skeletons, bouncing badges, rainbow states |
| **Precise** | Exact numbers, units, ranges, monospace for machine values | "A lot faster", "many files" |
| **Present, not chatty** | Speak when there is something to decide | Emojis in errors, mascot interruptions |
| **Transparent** | Always show *who* acted (human vs AI) and *what happens next* | Magic that hides its own steps |

**Emotional target:** *relief*. The user should feel "someone competent is on it,
and I can see everything" — not excitement, not delight, not cuteness.

---

## 4. Brand pillars → design consequences

| Pillar | Design consequence |
| --- | --- |
| **One workplace, many tools** | One shell, one nav model, one place to find an app (fix the two-model split identified in the audit) |
| **The machine shows its work** | Every AI action has a visible trace: step, tool, duration, cost |
| **Handover is a first-class state** | "Human takes over" must be visually distinct (see `02-design-system/components.md` §11) |
| **The orchid thread** | One chromatic family (orchid → pink), used sparsely, always meaning *"this is codx-junior / this is now"* |
| **Density with air** | 8px rhythm, tight type scale, generous gutters between *regions* rather than inside them |

---

## 5. Naming & writing the name

| Context | Form |
| --- | --- |
| Product / UI / prose | **codx-junior** (lowercase, hyphen, no space) |
| Sentence start | "Codx-junior…" — avoid; prefer restructuring |
| Technical identifiers | `codx-junior`, `codx_junior`, `CODX_JUNIOR_*` |
| Short form | **codx** is acceptable in UI chrome only (`codx-` prefix), never in marketing prose |
| Never | CodxJunior, Codx Junior, CODEX junior, codex-junior |

The name is a compound of *code* + *x* + *junior*: the junior member of the team who
does the work and reports back. That is the source of the voice — see
`01-brand/voice-and-tone.md`.

---

## 6. Logo (summary)

The signature is the **`codx-` wordmark plus a single orchid glyph**. Today only a
raster mark exists; a vector logo system is **the single highest-priority brand
deliverable**. Full spec and production checklist: `01-brand/logo-system.md`.

---

## 7. Colour (summary)

An **orchid → pink family on deep blue-slate**, with violet reserved for actions,
in two themes only.

| Role | Token | Value |
| --- | --- | --- |
| Brand primary | `brand.orchid.500` | `#B95AB7` |
| Action / CTA | `brand.action.bg` | `#8F008F` |
| Accent | `brand.pink.500` | `#DC4BB7` |
| Brand text on dark | `brand.pink.300` | `#EF8BD4` |
| Canvas dark | `surface.base` | `#1F2937` |
| Canvas light | `surface.base` | `#FFFFFF` |

Machine values (OKLCH) and contrast ratios: `01-brand/color-system.md`.

**The one rule:** brand colour is a *thread*, not a paint bucket. ≤10% of a screen.

---

## 8. Typography (summary)

- **UI:** system UI stack (`system-ui, -apple-system, "Segoe UI", …`) — zero webfont
  cost, native feel, perfect on every OS.
- **Machine voice:** monospace, always. Anything a machine produced — a command, a
  path, a hash, a token count, a diff — is monospace.
- **Scale:** 9 steps, `15 → 45px`, body at `17.5–20px` (125% of the v0.1 scale).

Full spec: `01-brand/typography.md`.

---

## 9. Imagery & motion principles

- **Screenshots, not illustrations.** The product *is* the visual. When we show
  something, it is a real surface with real data.
- **No stock people, no 3D blobs, no "AI orb".** If an illustration is unavoidable,
  use geometric line work in the orchid–pink family on the dark canvas.
- **Motion explains, never decorates.** 150–300ms, `ease`; nothing loops forever
  except an explicit "working" indicator.
- **Dark first, light supported.** Both themes are first-class, but new surfaces are
  designed on dark and checked on light.

---

## 10. Brand architecture (how the names relate)

```
codx-junior                    ← the product / company signature
├── Harness                    ← the orchestration runtime (a capability)
├── Company                    ← the organisational shell
├── Solopreneur                ← the one-person shell
├── Workspaces                 ← containerised environments
└── <Profiles>                 ← software_developer, analyst, reviewer…
```

Rules:

- Sub-brands are **capabilities of codx-junior**, never standalone brands: they do
  not get their own logo or colour, they get their own *icon* from the shared set.
- Profiles are **human-readable roles**, written lowercase-with-underscore when
  referenced as identifiers (`software_developer`) and Title Case in prose
  ("Software Developer").
- A co-branded/white-label delivery uses the codx-junior lockup plus a partner
  monochrome mark at equal optical weight — never a merged logo.

---

## 11. What "corporate image" means in practice (acceptance criteria)

The brand is coherent when, without a logo, a screenshot is recognisable as
codx-junior. Concretely:

- [ ] Two themes only; brand orchid/pink present on every primary screen but < 10% of pixels.
- [ ] One interface typeface family + one mono family, no third.
- [ ] Every surface uses tokens from `tokens/design-tokens.json`; no inline hex.
- [ ] The vector logo, favicon, app icon and OG image all exist and match.
- [ ] All UI copy follows `voice-and-tone.md` (reviewed in the PR template).
- [ ] A designer can produce a new screen using only this folder.
