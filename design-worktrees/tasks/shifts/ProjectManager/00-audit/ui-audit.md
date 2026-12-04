# UI Audit — codx-junior-ui (as shipped)

**Scope:** `client/` (registered as project `codx-junior-ui`).
**Method:** static reading of the entry points, styling pipeline, shells, application
registry and component inventory. No runtime measurement was performed in this pass
(see *Open questions* at the end).

This document is deliberately blunt: its job is to give the brand work a factual base.

---

## 1. Stack

| Layer | Choice | Version |
| --- | --- | --- |
| Framework | Vue 3 (`<script setup>` + Options API mixin) | ^3.5 |
| Router / state | vue-router 5, Vuex 4 (+ `typed-vuex`) | — |
| Styling | **Tailwind CSS v4** with `@tailwindcss/vite` | ^4.2 |
| Component kit | **daisyUI 5** (`@plugin "daisyui" { themes: all }`) | ^5.5 |
| Layout engine | **dockview-vue** (desktop panels) | ^5.2 |
| Editors | Monaco, TipTap, markdown-it, v-code-diff | — |
| Icons | **Font Awesome 6.5.1 Free**, vendored locally (`assets/fontawesome-free-6.5.1-web`) | 6.5.1 |
| Charts | chart.js, mermaid, vue3-calendar-heatmap | — |
| Fonts | `@font-face` "Droid Sans Mono" declared in `main.css`, **no font file shipped** | — |

**Consequence:** the visual language is *daisyUI's defaults, customised ad hoc*, plus
one bespoke accent (`codx-primary`). There is no token layer of our own yet.

---

## 2. Styling pipeline — and the finding that matters most

```
src/main.ts
  └─ import './assets/main.css'
       ├─ @import './base.css'      ← Tailwind + typography + daisyUI(themes:all)
       └─ @import './fontawesome-free-6.5.1-web/css/all.min.css'
```

Nothing else is imported at the entry point. One view imports its own theme:
`views/CompanyView.vue` → `assets/company.css`. Therefore:

| File | Content | Loaded? |
| --- | --- | --- |
| `src/assets/base.css` | Tailwind, daisyUI, mobile shell utilities, touch ergonomics | ✅ **yes** |
| `src/assets/main.css` | `.codx-primary` `#b95ab7`, `.codx-secondary` `#8f008f`, code blocks, dockview sash | ✅ **yes** |
| `src/assets/daisy-override.css` | 35 daisyUI themes re-tinted with `--color-primary: #cc049c` | ❌ **no** |
| `src/assets/themes/codx-junior-dark.css` | Custom `codx-junior-dark` theme (v0.2 palette) | ❌ **no** |
| `src/assets/themes/codx-junior-light.css` | Custom `codx-junior-light` theme (v0.2 palette) | ❌ **no** |

> ⚠️ **The intended brand theming is still not loaded.** A 598-line override
> re-tinting all 35 daisyUI themes, plus two hand-built brand themes (updated to the
> v0.2 palette), never reaches the browser. The app therefore runs on **stock daisyUI
> palettes**, with brand utility classes applied from `main.css` and a **separate,
> live workspace palette** in `assets/company.css` (imported by `CompanyView.vue`).

**Implication for the brand work:** there is no legacy theming to be afraid of
breaking. The company shell is the reference implementation of the v0.2 palette and
125% type scale; the two brand themes now carry the same values and can be wired
without re-authoring. The long-term move is still one generated token file consumed
by Tailwind v4 (`@theme`) — see `02-design-system/foundations.md` §9.

**Verification before acting:** `rg "daisy-override|assets/themes" client/src client/index.html client/vite.config.ts`
must return nothing.

---

## 3. Theme handling

- `store/ui.js` → `state.theme = 'dark'` (default), overridden at `init()` by
  `API.user.theme` (per-user preference).
- `App.vue` mirrors the theme onto the document root and the `theme-color` meta:
  ```js
  document.documentElement.setAttribute('data-theme', theme)
  document.documentElement.style.colorScheme = theme === 'dark' ? 'dark' : 'light'
  meta[theme-color] = theme === 'dark' ? '#1f2937' : '#f3f4f6'
  ```
  with the comment: *teleported surfaces live outside the themed wrapper, so the
  theme must live on `<html>`*.
- `components/ThemeSelector.vue` exposes **all 35 daisyUI themes**. Users can
  therefore run the product in `cupcake`, `cyberpunk` or `acid`.

**Design risk:** 35 themes × brand accents = an unbounded number of visual outcomes.
A corporate image cannot be guaranteed while "bumblebee" is one click away.
**Recommendation:** ship **two** themes (`codx-junior-dark` default,
`codx-junior-light`), keep the rest behind a "experimental" flag at most.

---

## 4. Layout shells

There are **four** distinct shells. The breakpoint that decides between the two main
ones is *not* a CSS breakpoint — it is a JS one: `window.innerWidth <= 1024`.

| Shell | Trigger | Root component |
| --- | --- | --- |
| Desktop (dockview panels) | `!isMobile`, normal route | `App.vue` → `DesktopSidebar` + `RouterView` |
| Mobile app shell | `isMobile` (`width <= 1024`) | `App.vue` → `MobileShell` |
| Full-screen route | `route.name === 'solopreneur'` | `RouterView` only |
| Company mode | `users.isCompanyMode` (role driven) | `CompanyView` (+ its own mobile tab bar) |

Consequences to keep in mind when designing:

- **Tablets (≤1024px) get the phone UI**, not a compact desktop. Any design tested
  only at 1280px and 390px is untested at 820px.
- `DesktopSidebar` is a **two-width rail**: `w-16` (collapsed, 64px) ⇄ `w-64`
  (expanded, 256px), `200ms` transition, persisted in `ui.sidebarCollapsed`.
  Expansion is always explicit (no hover-expand).
- Mobile `MobileTabBar` is a fixed `3.75rem` (60px) grid + `safe-area-inset-bottom`,
  icon `1.15rem`, label `10px`, active state = `text-primary` + a `0.5 × 8` px
  primary bar on top.
- Mobile content is an app shell: `100dvh`, `overscroll-behavior: none`, 44px+ targets,
  `font-size: 16px` forced on inputs below 1024px (iOS zoom guard).

---

## 5. Information architecture (verified from the registries)

`src/config/apps.js` (365 lines) is the *single source of truth* for "how to open an
app": the same key becomes a dockview panel on desktop or a route on mobile.
29 app keys are registered, `multiInstance` marks the ones that may own several
panels (Task Manager → one per board, Browser → one per session, File → one per path,
Workspace → one per workspace, Team channel → one per channel).

`src/config/mobile.js` defines the mobile IA:

- **Bottom bar (4):** Home · Chats · Tasks · *More*
- **Launcher groups (5):** Work (9 apps) · People (3) · Build (8) · Insights (6) · Account (6)
- Company mode replaces the bar with: Company · Ask · Add person · New team · More

**Observation:** the desktop sidebar only exposes `AppsSection` +
`WorkspacesSection`; the full app list is behind `WindowsMenu`. On mobile the full
list is behind *More*. Two different "find an app" models for the same catalogue —
a consistency debt worth designing away.

---

## 6. Component inventory

**412 `.vue` components** under `client/src/components/` + `client/src/views/`.
They cluster into 30 domain folders:

| Domain | Examples | Notes |
| --- | --- | --- |
| `chat/` (60) | `Chat`, `ChatInputBox`, `ChatMessageList`, `ChatEntry*`, `ChatSidebar*` | The heart of the product; highest visual complexity |
| `kanban/` (35) | `Kanban`, `TaskCard`, `board/SprintBoard*`, `board/PlanningView` | Board + sprint + planning + table views |
| `repo/` (18) | `GitView`, `GitGraph`, `PRView`, `PRFile`, `GitConflictResolver` | Diff/code-review surfaces |
| `workspaces/` (17) | `Workspaces`, `WorkspaceCard`, `WorkspaceSettings` | Containerised environments |
| `team-view/`, `teams/` (23) | `TeamMemberCard`, `TeamChannelsSidebar`, `MemberAvatar` | People + channels + DMs |
| `browsers/` (11) | `BrowserViewer`, `DesktopViewer`, `ComputerImageLibrary` | Live CDP/VNC screens |
| `logs/` (7), `analytics/` (3), `metrics/` (3) | `LogsTable`, `MetricsDashboard`, `HeatMap` | Observability: dense tables |
| `global_settings/`, `ai_settings/` (15) | `AIProviders`, `AIModels`, `Plugins`, `EnvVariablesEditor` | Configuration |
| `mobile/` (8) | `MobileShell`, `MobileTopBar`, `MobileTabBar`, `MobileChatsView` | Purpose-built, not responsive CSS of desktop |
| primitives (root) | `Modal`, `Toast`, `Markdown`, `Splitter`, `Collapsible`, `TreeView`, `TabNavigation`, `ThemeSelector` | The closest thing to a design system today |

**Assessment:** the *primitives* are few and reusable; the *domain components* are
many and each carries its own spacing choices. A design system should formalise the
primitives first (they are used everywhere) and let domain components inherit.

---

## 7. Established interaction patterns (good ones — keep them)

These are consistently implemented and should be codified rather than replaced:

1. **Overlay contract** — `Modal.vue`: `fixed inset-0 z-50`, `bg-base-100/60
   backdrop-blur-sm`, box `bg-base-300 rounded-lg shadow-2xl border
   border-base-content/10 max-h-[90vh] md:max-w-2xl`, header rendered *only* when
   there is a title/slot, floating close button when there is no header,
   `Escape` closes, `@close` event, `fullscreen` variant for mobile (`100dvh`,
   no radius/shadow).
2. **Feedback contract** — `Toast.vue`: `alert alert-<type>` with icon + message +
   dismiss, auto-dismiss `3000ms` **paused on hover**, `z-[130]`, mobile offset
   `bottom-[calc(env(safe-area-inset-bottom)+4.75rem)]` so it clears the tab bar.
3. **Split panes** — `Splitter` / `VerticalSplitter` / dockview sashes; sash
   recoloured to a `color-mix(base-content 30%)` seam with a primary grip on hover
   and `120ms` feedback (documented in `main.css` as a VS Code-inspired fix).
4. **Focus ring** — `focus:outline-none focus:ring-2 focus:ring-primary/50` appears
   on modal close buttons and other controls: the right instinct, applied unevenly.
5. **Decorative icons are `aria-hidden`**, tab bars use `role="tablist"/"tab"` +
   `aria-selected` + `aria-label`.
6. **Reduced motion** — `base.css` disables all mobile shell transitions under
   `prefers-reduced-motion: reduce`.

---

## 8. Known inconsistencies (fix list for the design system)

| # | Issue | Evidence | Severity |
| --- | --- | --- | --- |
| 1 | **Three brand palettes.** `#cc0099` (v0.1 main.css) vs `#cc049c` (daisy-override, 35×) vs `#6366f1` indigo (Designer profile). v0.2 replaces the live one with orchid `#b95ab7`; the other two must still be retired. | `main.css`, `daisy-override.css:8`, `client/.codx/profiles/Designer/Designer.md` | High — undermines "one company" |
| 2 | Brand themes never loaded (§2) | pipeline above | High |
| 3 | **z-index ladder is unordered.** Modal `50`, desktop sidebar `50`, mobile backdrop `100`, toast `130`, mobile panel `150`, reka poppers `200` → a modal can paint *under* the mobile sidebar. | `Modal.vue:7`, `App.vue`, `main.css:44` | High |
| 4 | `logo.svg` in `src/assets` is **the Vue.js logo**, not the brand. | `client/src/assets/logo.svg` (`#41b883`) | High (asset hygiene) |
| 5 | Brand mark exists only as **PNG** (`only_icon.png`, `demo_icon.png`, `favicon.ico`). No vector, no monochrome, no lockup. | `client/public/` | High |
| 6 | Wordmark is **HTML text**, not a logo (`<span class="text-codx-secondary">codx-</span><span>junior</span>`), so it renders with two identical colours. | `DesktopSidebar.vue:41-44` | Medium |
| 7 | `hover:bg-white/8` used in `Modal.vue`, `DesktopSidebar.vue` — a non-standard opacity step: verify it is generated, otherwise the hover state is invisible. | `Modal.vue:26` | Medium |
| 8 | Mono font declared with a **stylesheet URL as `src`** (`url("https://fonts.googleapis.com/css?family=Droid Sans Mono")`), which cannot load; code falls back to generic `monospace`. | `main.css:4-7` | Medium |
| 9 | Avatars point at third-party generators (`api.dicebear.com`) in profile defaults and placeholder project icons at `gstatic.com` — off-brand and an external dependency. | `Designer.profile`, `client/.codx/project.json` | Low |
| 10 | Inline colour literals bypass tokens: `text-green-600` in the loading screen, `bg-admin`-style literals in places. | `App.vue:135` | Low |
| 11 | Onboarding/empty state vocabulary is ad-hoc ("Wake up, codx-junior..."). | `App.vue:135` | Low (copy) |

---

## 9. Accessibility snapshot

Good: semantic roles on the tab bar, `aria-label` on icon-only buttons, ESC on
modals, reduced-motion support, 44px mobile targets, visible focus ring pattern.

Gaps (detailed in `03-ux/accessibility.md`):

- **No focus trap** in `Modal.vue` (only `Escape`), and focus is not returned to the
  trigger on close.
- Contrast: brand orchid `#b95ab7` on the dark canvas `#1f2937` is **≈3.6:1** —
  fails AA for body text; brand text on dark must be `#ef8bd4` (see `01-brand/color-system.md` §5).
- Inactive mobile tab label uses `text-base-content/50` on `bg-base-200/95` —
  borderline for small text.
- No documented keyboard map for the board (kanban) views.
- `aria-live` is not used for streaming assistant output.

---

## 10. Open questions (need runtime confirmation)

1. Which daisyUI theme do users actually pick most? (`ui.theme` is persisted per user;
   `API.user.theme` is the server default.)
2. Real contrast of the *rendered* `dark` theme values (daisyUI 5 defaults) vs the
   hex assumptions above.
3. Do users on 768–1024px devices accept the phone shell? (Design risk #3.)
4. Is `hover:bg-white/8` emitted in the built CSS bundle?

Answering these needs the app running — schedule a browser pass
(screenshots of the 6 primary surfaces in both themes) before freezing v1.0 of
this documentation.
