# Feature inventory & mode matrix — codx-junior cloud

**Status:** proposal (target truth). The code remains the current truth.
**Date:** 2026-11-17
**Inputs:** `client/src/config/apps.js` (39 app keys), `client/src/config/mobile.js`
(4 tabs + 5 launcher groups), `client/src/router/index.ts` (50 route records),
`client/src/views/GlobalSettings.vue` (12 tabs), `client/src/views/ProjectSettings.vue`
(8 tabs), `docs/features/*`, `design/00-audit/ui-audit.md`.

This document answers one question: **for each thing codx-junior can do, which of the
three modes should show it, how useful is it, and what has to change for that mode?**

A flat, sortable copy of the same 132 rows is in
[`feature-modes-matrix.csv`](feature-modes-matrix.csv).

---

## 1. The mode model

### 1.1 Three modes, two personas, one form factor

| Mode | Who | Job to be done | Default shell |
| --- | --- | --- | --- |
| **Entrepreneur (E)** | Non-technical business users: founders, support, sales/CRM, managers, operations | "Run my business with an AI team." Converse, delegate, track work, talk to customers, see status. | Single-pane, conversation-first. Company or Today screen. |
| **FullStackDev (F)** | Developers, tech leads, DevOps | "Build and ship software with AI." Everything, dense, multi-panel. | Dockview desktop, all apps, all settings. |
| **Mobile (M)** | The same two personas on a phone | "Answer, approve, capture, check status — one hand." | App shell: 4 tabs + More. |

> **D1 — Mobile is not a third persona.** It is the phone rendering of whichever
> persona is active. There are four real surfaces: **E-desktop, E-mobile, F-desktop,
> F-mobile**. The picker should offer *Entrepreneur* and *FullStackDev*; mobile is
> selected automatically by viewport (≤1024px) with a manual "View as" override for
> tablets and QA. If marketing insists on three labels, "Mobile" must be presented as
> "phone layout of the current mode", never as a separate role.
>
> **D2 — Mode gates navigation, not data.** Switching mode must not hide data from the
> user; it changes the default surface, the vocabulary and what is one tap away. Every
> hidden feature stays reachable through the command palette and a direct URL.
>
> **D3 — FullStackDev is the superset.** F sees everything E sees. If a feature is only
> in E, it is because it is a business-shaped *view* of something F also has (e.g.
> Company). Never maintain two data models.

### 1.2 What each mode promises

| | Entrepreneur | FullStackDev | Mobile |
| --- | --- | --- | --- |
| **Home** | Today: what needs me, what my AI team did | Desktop workspace (last layout) | Today feed |
| **Primary verb** | Ask / delegate / approve | Build / inspect / ship | Reply / approve / capture |
| **Nav size** | 6–8 destinations | All apps + palette | 4 tabs + More |
| **Density** | Comfortable, one thing at a time | Dense, multi-panel | One column, thumb reach |
| **Forbidden by default** | Git, files, containers, logs, model config | — | Code editing, infra, raw logs |
| **Trust posture** | Show what the AI did, ask before external actions | Show everything | Approve in one tap |

---

## 2. How to read the matrix

### 2.1 Mode cells

| Symbol | Meaning |
| --- | --- |
| ● | **Core** — first-class in that mode, in the main navigation or the primary flow |
| ◐ | **Adapted / restricted** — present, but simplified, read-only or secondary |
| ○ | **Hidden by default** — still reachable via palette/URL/advanced setting |
| — | **Not available** in that mode |

### 2.2 Score (1–5)

Value to the **cloud product**, not code quality and not effort:

| Score | Meaning |
| --- | --- |
| 5 | Would fight to keep; daily use by the target persona |
| 4 | Important; weekly use, or a key differentiator |
| 3 | Useful / situational; power users or admins |
| 2 | Niche, admin-once, or dev-only |
| 1 | Low value or duplicate — candidate to fold away |
| 0 | Dead, unreachable or mock — delete |

### 2.3 Verdict

| Verdict | Action |
| --- | --- |
| **Keep** | Ship as-is; mode gating only |
| **Keep·simplify** | Keep the capability, build a mode-specific surface |
| **Merge** | Fold into another feature; do not maintain two |
| **Hide** | Keep in code, remove from a mode's IA (admin/advanced flag) |
| **Remove** | Delete from the product |
| **Build** | Not shipped yet; required for the mode |

### 2.4 Adapted version column

`No` means one implementation serves all modes. Otherwise it names the mode(s) that
need a distinct surface and what that surface is. **F is the baseline**, so "adaptation"
is almost always for E or M. An E adaptation is a *simplification*, not a fork.

---

## 3. Feature matrix

### 3.1 Shell, navigation & onboarding — 15 features

| # | Feature | What it does today | E | F | M | Score | Verdict | Adapted version needed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| NAV-01 | Login & first-run bootstrap | Username/password, first admin password, project bootstrap | ● | ● | ● | 5 | Keep | M: full-screen, no chrome. E: role picker after first login |
| NAV-02 | Desktop workspace | Dockview tabs, splits, floating panels, saved views, multi-instance apps | ○ | ● | — | 5 | Keep | E: not exposed (single-pane only). M: n/a |
| NAV-03 | Desktop sidebar | Project switcher, pinned projects, apps, workspaces, recents, 64↔256px rail | ◐ | ● | — | 4 | Keep·simplify | E: max 6 items, no app catalogue. F: as-is |
| NAV-04 | App launcher | One unfiltered 39-key catalogue in sidebar + Windows menu | ○ | ● | ◐ | 3 | Keep·simplify | E: persona-filtered 8–10 apps. M: More groups filtered |
| NAV-05 | Command palette / global search | ⌘K over projects, chats and commands | ● | ● | ◐ | 5 | Keep | M: full-screen search sheet, no ⌘ |
| NAV-06 | View-mode toggle | Button flipping between chat home and dockview desktop | ○ | ● | — | 2 | Merge | Fold into one "Open desktop" action in F; delete the toggle |
| NAV-07 | Mobile tab bar | Home · Chats · Tasks · More, 60px + safe area | ● | ● | ● | 5 | Keep | M core. E: labels are Today/Chats/Work/More |
| NAV-08 | Mobile More launcher | Searchable 5-group sheet (Work, People, Build, Insights, Account) | ◐ | ◐ | ● | 4 | Keep·simplify | E: hide Build + Insights groups. F: all groups |
| NAV-09 | Company shell | Conversational manager home; old deep links become assistant prompts | ● | ○ | ◐ | 4 | Keep | E core. F behind flag. M: needs visible nav + back |
| NAV-10 | Solopreneur shell | Full-screen solo dashboard on mock data, own i18n, own wallet | ○ | ○ | ○ | 1 | Remove | Duplicates Company + Management; delete the shell |
| NAV-11 | Theme selector | 35 daisyUI themes, persisted per user | ◐ | ◐ | ◐ | 2 | Keep·simplify | Ship 2 brand themes; move the rest behind an experimental flag |
| NAV-12 | Notifications | Two competing UIs (bell card + typed panels) plus toasts | ● | ● | ● | 4 | Merge | One notification inbox; M adds push (Build) |
| NAV-13 | Onboarding / new project | New-project dialog; no persona onboarding | ● | ● | ◐ | 4 | Keep·simplify | E: "create a workspace", business templates, 3 steps |
| NAV-14 | Account menu | Profile, theme, wallet, logout | ● | ● | ● | 4 | Keep | No |
| NAV-15 | Projects overview | Browse every project, create and open | ◐ | ● | ◐ | 3 | Keep·simplify | E: workspace cards, no git/branch metadata |

### 3.2 Chat & assistant — 18 features

| # | Feature | What it does today | E | F | M | Score | Verdict | Adapted version needed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| CHAT-01 | Chat | Project-aware conversation with streaming and multi-user support | ● | ● | ● | 5 | Keep | E: hide model/profile internals. M: full-screen, thumb actions |
| CHAT-02 | Chat modes | 9 modes: chat, task, agent, vibe, topic, prview, browser, slides, tutorial | ◐ | ● | ◐ | 5 | Keep·simplify | E: expose 3 (chat, task, agent). F: all 9. M: 3 |
| CHAT-03 | Profiles | Reusable assistants: model, tools, knowledge, voice, API, autonomy | ◐ | ● | ○ | 5 | Keep·simplify | E: "assistants gallery" with no tool editing. M: read-only |
| CHAT-04 | Model selector | Per-chat LLM choice | ○ | ● | ○ | 3 | Hide | E: auto-routed, admin sets defaults. F: as-is |
| CHAT-05 | Attachments | Files, images, voice notes, other chats as context | ● | ● | ● | 5 | Keep | M: camera + OS share sheet (Build) |
| CHAT-06 | Sub-chats & threads | Nested chats inherit parent context; message threads | ◐ | ● | ◐ | 4 | Keep | E: sub-tasks only. M: push navigation per level |
| CHAT-07 | Message actions | Edit, delete, hide, pin, mark read, export; selection menu | ◐ | ● | ◐ | 4 | Keep | M: long-press action sheet |
| CHAT-08 | Chat search & navigator | In-chat search, minimap, sub-chat navigator | ◐ | ● | ◐ | 3 | Keep | M: search sheet; hide minimap |
| CHAT-09 | Turn timeline | DevTools-style waterfall of every processing event of a message | ○ | ● | ○ | 3 | Keep | F only; never in E/M |
| CHAT-10 | Quick chat / floating assistant | Quick-chat panel and an always-available assistant button | ● | ● | ● | 5 | Keep | E: primary entry point. M: FAB |
| CHAT-11 | Agent tools & tool cards | Tool loop with project, web, image, Docker and task tools | ◐ | ● | ◐ | 5 | Keep·simplify | E: "steps" in plain language, no raw payloads |
| CHAT-12 | Guardrails & cancel | Max iterations, tool-call caps, loop detection, stop button | ● | ● | ● | 5 | Keep | No |
| CHAT-13 | @codx mentions | In-file comments picked up by the worker and answered in place | ○ | ● | ○ | 2 | Hide | F only; remove from E IA |
| CHAT-14 | Global chat prompts | Admin-managed prompt snippets | ○ | ● | ○ | 2 | Hide | Admin/F only |
| CHAT-15 | Chat status, tags, checklists | Work metadata on a conversation | ◐ | ● | ◐ | 3 | Keep·simplify | E: status + tags only (no checklists) |
| CHAT-16 | Chat export | Export a conversation | ◐ | ● | ◐ | 2 | Keep | M: OS share/export sheet |
| CHAT-17 | Knowledge topics on chats | Make a chat searchable as project knowledge | ◐ | ● | ○ | 3 | Keep·simplify | E: on by default, no settings |
| CHAT-18 | Company assistant | Always-present assistant in the company shell | ● | ○ | ◐ | 4 | Keep | M: full-screen sheet, voice-first |

### 3.3 Work management — 14 features

| # | Feature | What it does today | E | F | M | Score | Verdict | Adapted version needed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| WORK-01 | Kanban boards | Several boards per project, columns, remote URL, bookmarks | ● | ● | ● | 5 | Keep | E: one "Work" queue; board switching hidden. M: list-first |
| WORK-02 | Task = chat | Every card opens its conversation | ● | ● | ● | 5 | Keep | No |
| WORK-03 | Sub-tasks | Manual or AI-generated sub-tasks | ● | ● | ● | 4 | Keep | M: collapsed tree |
| WORK-04 | Task metadata | Assignees, tags, checklists, status | ● | ● | ● | 4 | Keep | E: person picker (humans first), no profile/model |
| WORK-05 | Board manager & templates | Create/edit boards and task templates | ◐ | ● | ○ | 3 | Keep·simplify | E: templates by department (Support, Sales, Ops) |
| WORK-06 | Planning / sprints | Global plan and follow-up | ● | ● | ◐ | 4 | Keep·simplify | E: "this week" plan, no points/velocity. M: list |
| WORK-07 | Global task search | Search tasks across boards and projects | ● | ● | ● | 5 | Keep | No |
| WORK-08 | Archive & restore tasks | Compress tasks out of listings; restore byte for byte | ◐ | ● | ○ | 3 | Keep | E: auto-archive, no UI |
| WORK-09 | Calendar / agenda | One global agenda, projects as filter, events, reminders, snooze | ● | ● | ● | 5 | Keep | E: default landing candidate. M: agenda list, not grid |
| WORK-10 | Calendar reminders & snooze | Event reminders, snooze, notification centre | ● | ● | ● | 4 | Keep | M: push notifications (Build) |
| WORK-11 | Home activity wall | Social feed (For you / Following) with composer and post cards | ◐ | ◐ | ◐ | 2 | Merge | Duplicates Management + Messenger; fold the feed into Today |
| WORK-12 | Management dashboard | Pulse, Work, Blockers, Delivery, Team, Cost & AI across projects + AI assistant | ● | ◐ | ◐ | 5 | Keep | E: 4 sections, plain language. M: one-section scroll, no table |
| WORK-13 | Agent plan view | Rendered plan shown inside Knowledge | ○ | ● | ○ | 2 | Merge | Fold into the chat timeline or the task |
| WORK-14 | Quick ticket | One-shot "new task" dialog from anywhere | ● | ● | ● | 4 | Keep | M: bottom sheet |

### 3.4 Knowledge & content — 10 features

| # | Feature | What it does today | E | F | M | Score | Verdict | Adapted version needed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| KNOW-01 | Knowledge (RAG) search | Similarity + AI search over the indexed project | ● | ● | ◐ | 5 | Keep | E: "Ask your company" vocabulary, no scores/cutoffs |
| KNOW-02 | Knowledge settings | Stats, reload, delete sources, ignore patterns, cutoffs | ○ | ● | ○ | 3 | Hide | Admin only |
| KNOW-03 | External folders & sub-projects | Add sources outside the repo | ◐ | ● | ○ | 3 | Hide | E: connectors (Drive, Notion) instead of paths (Build) |
| KNOW-04 | Wiki site | Generated, searchable docs site with sections and diagrams | ◐ | ● | ◐ | 4 | Keep·simplify | E: "Handbook". M: read + search only |
| KNOW-05 | Wiki assistant | Chat grounded in the wiki with citations | ● | ● | ◐ | 4 | Keep | No |
| KNOW-06 | Docs view | Iframe to docs.codx-junior.com | ○ | ○ | ○ | 1 | Remove | External link in the help menu |
| KNOW-07 | Channel / TV | Video library, episodes, shorts, learn, podcast | ◐ | ◐ | ◐ | 3 | Hide | Marketing artefact; not core to the cloud product |
| KNOW-08 | Channel creator | One sentence to video, short, podcast, wiki, slides or doc | ◐ | ◐ | ○ | 2 | Hide | Keep for marketing admins only |
| KNOW-09 | Slides | Produce a presentation in chat | ◐ | ◐ | ○ | 3 | Keep·simplify | E: "make a deck" is a first-class starter |
| KNOW-10 | Tutorials | Chaptered tutorial authoring | ○ | ● | ○ | 2 | Hide | F only |

### 3.5 Build & code — 15 features

| # | Feature | What it does today | E | F | M | Score | Verdict | Adapted version needed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BUILD-01 | File explorer | Browse, search, upload, download, move, copy, delete files | ○ | ● | ◐ | 4 | Keep | M: read-only browse and share |
| BUILD-02 | File viewer / editor | Monaco editor, diff view, HTML preview | ○ | ● | ○ | 4 | Keep | F only |
| BUILD-03 | Git view | Changes, branches, commits, graph, conflict resolver | ○ | ● | ○ | 5 | Keep | F only |
| BUILD-04 | PR review | Compare branches, file-by-file review, AI report, prview chat | ○ | ● | ○ | 4 | Keep | F only |
| BUILD-05 | GitHub issues | Read an issue, summarise, find code, propose sub-tasks | ◐ | ● | ○ | 3 | Keep·simplify | E: paste a ticket link into chat; no issue browser |
| BUILD-06 | Vibe coding | Chat, changes, preview and optional board side by side | ○ | ● | ○ | 5 | Keep | F only |
| BUILD-07 | Workspaces | Docker Compose dev containers, start/stop, logs, apps via Traefik | ○ | ● | ◐ | 5 | Keep | M: status + restart only |
| BUILD-08 | Workspace settings & apps | Projects, users, apps, env, resources, Sysbox, compose editing | ○ | ● | ○ | 4 | Keep | F/admin only |
| BUILD-09 | Coder | VS Code in the browser inside a workspace | ○ | ● | ○ | 4 | Keep | F only |
| BUILD-10 | Virtual desktop & preview | noVNC/Kasm view and the project preview URL beside the chat | ◐ | ● | ○ | 4 | Keep | E: "preview" only, no VNC controls |
| BUILD-11 | Project scripts | Named bash scripts, background run, auto-restart | ○ | ● | ○ | 4 | Keep | F only |
| BUILD-12 | Live edit | Raw URL editor view | ○ | ○ | ○ | 0 | Remove | Unrouted dead view |
| BUILD-13 | Split view | Unrouted splitter wrapper | ○ | ○ | ○ | 0 | Remove | Dead view; dockview covers it |
| BUILD-14 | Shared view | Unrouted browser monitor | ○ | ○ | ○ | 0 | Remove | Dead view |
| BUILD-15 | Status / About | Stub screens ("This is an about page", "CODX GPT-ENGINEER - INFO") | ○ | ○ | ○ | 0 | Remove | Dead views |

### 3.6 Coworking (browsers, desktops, VMs) — 8 features

| # | Feature | What it does today | E | F | M | Score | Verdict | Adapted version needed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| COWK-01 | Co-desktop sessions | One machine shared by human and AI: browser, Linux, Windows, macOS, remote | ◐ | ● | ○ | 3 | Keep | E: browser kind only. F: all kinds |
| COWK-02 | Browser live view | Watch, click and type in the shared Chromium; AI sees the same page | ● | ● | ◐ | 5 | Keep | E: "shared browser" for demos and support. M: view + handoff |
| COWK-03 | Control handoff | Explicit give/take control; AI pauses on human input; MFA/captcha | ● | ● | ◐ | 5 | Keep | E: take-over button always visible. M: one-tap |
| COWK-04 | Saved computers | Reuse a customised desktop | ◐ | ● | ○ | 2 | Hide | F/admin |
| COWK-05 | Image library | Kasmweb + LinuxServer.io image catalogue | ○ | ● | ○ | 2 | Hide | Admin |
| COWK-06 | Session grid | Grid of live sessions with preview modes | ◐ | ● | ◐ | 3 | Keep | M: list |
| COWK-07 | Browser scripts | Save and replay per-site scripts in one tool call | ○ | ● | ○ | 2 | Hide | F only |
| COWK-08 | VNC viewer | noVNC / RFB viewer | ○ | ● | ◐ | 3 | Keep | M: view-only, no keyboard chrome |

### 3.7 Collaboration — 10 features

| # | Feature | What it does today | E | F | M | Score | Verdict | Adapted version needed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| COLL-01 | Team | People and AI members, categories, channels, DMs | ● | ● | ● | 5 | Keep | E: "your team" including AI coworkers |
| COLL-02 | Channels | Topic-mode chats, agents read and answer with project knowledge | ● | ● | ● | 5 | Keep | M: chat list, unread first |
| COLL-03 | Direct messages | One-to-one conversations between members | ● | ● | ● | 5 | Keep | No |
| COLL-04 | Media library | Shared files and images per team | ◐ | ● | ◐ | 3 | Keep | M: gallery |
| COLL-05 | Meet | Video calls, participants, invites, settings | ● | ● | ◐ | 3 | Keep·simplify | E: "Call" entry. M: join only |
| COLL-06 | Team generation from need | Plain-language need becomes a team of profiles | ● | ◐ | ◐ | 4 | Keep | E: core onboarding step |
| COLL-07 | External actors / outreach | Ask people outside via email or manual relay; directory; project links | ● | ◐ | ◐ | 4 | Keep·simplify | E: "ask a customer". M: reply + approve |
| COLL-08 | Slack / WhatsApp bridge | Mirror external conversations into codx-junior channels | ● | ◐ | ◐ | 4 | Build | E: primary channel strategy; M: notifications |
| COLL-09 | Share chat / view link | Link sharing for a conversation or a saved view | ● | ● | ● | 3 | Keep | M: native share sheet |
| COLL-10 | Invites | Invite members and meeting participants | ● | ● | ◐ | 3 | Keep | No |

### 3.8 Business & autonomy — 7 features

| # | Feature | What it does today | E | F | M | Score | Verdict | Adapted version needed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BIZ-01 | Company | Org chart, human + AI teams, linked projects, missions, autopilot | ● | ◐ | ◐ | 5 | Keep | E core. F behind flag. M: org + missions |
| BIZ-02 | Company templates | Blank company or SaaS template with 5 departments | ● | ◐ | ○ | 3 | Keep·simplify | E: add Support, Commerce, Agency templates |
| BIZ-03 | Autonomous actors | Profiles with initiative: shifts, wake_at, quiet hours, roles, guardrails | ● | ◐ | ◐ | 4 | Keep·simplify | E: "AI employee" with approvals; M: status + pause |
| BIZ-04 | Actor scheduling | Self-scheduled follow-ups and a weekly availability window | ◐ | ● | ○ | 3 | Hide | Advanced; F/admin |
| BIZ-05 | Guardrails & accountability | Manager/coworker roles, limits, per-actor cost | ● | ● | ○ | 4 | Keep | E: on/off + budget only |
| BIZ-06 | MCP connections | Business tools (CRM, helpdesk, billing) discovered and granted to profiles | ● | ● | ○ | 5 | Keep·simplify | E: "Connect HubSpot / Zendesk" wizard. F: JSON editor |
| BIZ-07 | CRM workspace | CRM exposed as a coworking space with board-only actors | ● | ○ | ◐ | 4 | Build | E: productise the MCP CRM example |
| BIZ-08 | Billing & subscription | Plans, credits, invoices — only mocked inside Solopreneur | ● | ● | ◐ | 5 | Build | Cloud needs real billing, EU VAT, invoices |

### 3.9 Cost & billing — 7 features

| # | Feature | What it does today | E | F | M | Score | Verdict | Adapted version needed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| COST-01 | cxjcoins | Internal cost unit per 1K tokens, provider/model prices | ◐ | ● | ◐ | 4 | Keep | E: show currency first, coins never |
| COST-02 | Wallet | Balance and transaction list | ● | ● | ◐ | 4 | Keep | E: prepaid credits, top-up CTA |
| COST-03 | Spending limits | Daily, weekly, monthly caps | ● | ● | ◐ | 4 | Keep | No |
| COST-04 | Token limit rules | Admin limits per user, provider or model | ○ | ● | ○ | 3 | Hide | Admin |
| COST-05 | Extension requests | Ask for more tokens; admin approves or rejects | ◐ | ● | ◐ | 3 | Keep | E: approval inbox with one-tap approve |
| COST-06 | Analytics dashboard | Tokens/coins over time, by model, user, project; price editor | ◐ | ● | ◐ | 4 | Keep·simplify | E: "Usage & spend" with 3 cards. M: totals only |
| COST-07 | Model price editor | Set price per 1K tokens per model | ○ | ● | ○ | 2 | Hide | Admin |

### 3.10 Admin, users & security — 14 features

| # | Feature | What it does today | E | F | M | Score | Verdict | Adapted version needed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ADM-01 | Users | Create, disable, avatar, theme, wallet | ○ | ● | ○ | 4 | Keep | Admin |
| ADM-02 | Roles & project permissions | admin/user, per-project, inherited by sub-projects | ○ | ● | ○ | 4 | Keep | Admin; E sees "who has access" read-only |
| ADM-03 | App access control | Per-user access to workspace apps | ○ | ● | ○ | 3 | Keep | Admin |
| ADM-04 | Personal env vars | Per-user environment variables | ○ | ● | ○ | 2 | Hide | Advanced |
| ADM-05 | GitHub OAuth | OAuth provider, admin mapping, GitHub-only login | ○ | ● | ○ | 3 | Keep | Build Google/SSO for E |
| ADM-06 | Forward auth | Protect every Traefik-routed app behind the login | ○ | ● | ○ | 3 | Keep | Admin |
| ADM-07 | Settings history & rollback | Versioned global settings per section | ○ | ● | ○ | 2 | Hide | Admin |
| ADM-08 | Global settings shell | 12 tabs: General, AI, Agents, Chat, Plugins, Workspaces, Traefik, DSH, Users, Scripts, OAuth, ENV | ○ | ● | ○ | 3 | Keep·simplify | E: 3 tabs (Workspace, People, Billing); F: all 12 |
| ADM-09 | Project settings | 8 tabs: General, Git, AI, MCP, Knowledge, Traefik, Misc, Danger | ○ | ● | ○ | 4 | Keep·simplify | E: 3 tabs (General, Assistants, Connections) |
| ADM-10 | AI providers & models | Any OpenAI-compatible provider; models by purpose (LLM, RAG, embeddings, wiki, vision, image) | ○ | ● | ○ | 3 | Keep | E: one default provider pre-wired at signup |
| ADM-11 | ENV editor | Raw environment variables | ○ | ● | ○ | 2 | Hide | Admin |
| ADM-12 | Plugins | Load, edit, run, remove Python plugins | ○ | ● | ○ | 2 | Hide | Admin |
| ADM-13 | Traefik rules | Custom routes at global and project scope | ○ | ● | ○ | 2 | Hide | Admin |
| ADM-14 | Danger zone | Purge project data | ○ | ● | ○ | 3 | Keep | Admin; typed confirmation |

### 3.11 Platform & observability — 13 features

| # | Feature | What it does today | E | F | M | Score | Verdict | Adapted version needed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PLAT-01 | REST API + docs | FastAPI under /api with Swagger, ReDoc and OpenAPI | ○ | ● | ○ | 3 | Keep | No |
| PLAT-02 | OpenAI-compatible endpoint | Profiles exposed as models at /api/v1 | ○ | ● | ○ | 3 | Keep | No |
| PLAT-03 | Socket.IO events | Streaming, notifications and progress | ● | ● | ● | 5 | Keep | Invisible; no adaptation |
| PLAT-04 | DSH task sync | Sync board tasks to a DeepSeek Harness dashboard | ○ | ● | ○ | 2 | Hide | Dev only |
| PLAT-05 | Harness | Runs, worker/watchdog health, append-only audit journal | ○ | ● | ○ | 3 | Hide | Admin/dev |
| PLAT-06 | Infrastructure | Docker hosts, containers, images, volumes, networks, SSH keys, cloud provisioning | ○ | ● | ○ | 3 | Hide | Admin/F |
| PLAT-07 | Logs explorer | Server-side query, histogram, facets, virtualised list | ○ | ● | ○ | 3 | Hide | Admin |
| PLAT-08 | AI raw logs | Raw AI request/response logs | ○ | ● | ○ | 2 | Hide | Admin |
| PLAT-09 | Chat logs analyser | Analyse conversations across projects | ○ | ● | ○ | 3 | Keep | E: support quality review (read-only) |
| PLAT-10 | Decision model logs | How the agent decided | ○ | ● | ○ | 2 | Hide | Dev |
| PLAT-11 | Metrics | Project telemetry | ◐ | ● | ○ | 3 | Keep·simplify | E: uptime + usage only |
| PLAT-12 | API monitoring | Latency, throughput, errors per request | ○ | ● | ○ | 2 | Hide | Admin |
| PLAT-13 | Console viewer | Raw console / log viewer | ○ | ● | ○ | 2 | Hide | Dev |

---

## 4. Summary

### 4.1 Counts by verdict

| Verdict | Count | Share |
| --- | --- | --- |
| Keep | 67 | 51% |
| Keep·simplify | 25 | 19% |
| Merge | 4 | 3% |
| Hide | 27 | 20% |
| Remove | 6 | 5% |
| Build | 3 | 2% |
| **Total** | **132** | **100%** |

Average score across all 132 features: **3.4 / 5**.

### 4.2 Scores by group (average)

| Group | Features | Avg score | Read |
| --- | --- | --- | --- |
| Business & autonomy | 8 | 4.1 | Highest-value, least mature — where cloud differentiation lives. |
| Work management | 14 | 3.9 | Second pillar; Calendar and Management are the E wins. |
| Collaboration | 10 | 3.9 | Team + channels + external actors is the business wedge. |
| Chat & assistant | 18 | 3.8 | The product. Everything else supports it. |
| Shell & navigation | 15 | 3.7 | Too many ways to find an app; consolidation pays. |
| Cost & billing | 7 | 3.4 | Required for cloud; mostly hidden today. |
| Build & code | 15 | 3.1 | Excellent for F, irrelevant for E, 5 dead screens. |
| Coworking | 8 | 3.1 | Browser is a business tool; VMs are a dev tool. |
| Knowledge & content | 10 | 3.0 | RAG + wiki strong; channel/docs weak. |
| Admin & security | 14 | 2.9 | Correct but far too technical for E. |
| Platform & observability | 13 | 2.8 | Mostly F/admin; hide from E. |

### 4.3 Top removal / consolidation candidates

| Rank | Feature | Score | Action | Evidence |
| --- | --- | --- | --- | --- |
| 1 | Solopreneur shell | 1 | **Remove** | `useSolopreneur.js` is a seeded mock (plans, credits, messages, i18n); duplicates Company + Management |
| 2 | Status / About / LiveEdit / SharedView | 0 | **Remove** | Views exist; no route or import references them |
| 3 | Split view | 0 | **Remove** | Unrouted; dockview already provides splits |
| 4 | Docs view | 1 | **Remove** | `DocsView.vue` iframes `docs.codx-junior.com`; an external link is enough |
| 5 | Home activity wall | 2 | **Merge** | Second home concept; overlaps Management Pulse and Messenger |
| 6 | View-mode toggle | 2 | **Merge** | A button that only swaps routes; belongs in the layout menu |
| 7 | Notifications (two UIs) | 4 | **Merge** | `NotificationControl.vue` and `Notifications.vue` coexist |
| 8 | Theme selector (35 themes) | 2 | **Simplify** | `ThemeSelector.vue` exposes every daisyUI theme; brand cannot be guaranteed |
| 9 | Duplicate "home" app | — | **Merge** | `apps.js` maps `home` to the wall while the router's `WELCOME_APP` is `management-dashboard` |
| 10 | Channel / TV + creator | 3 / 2 | **Hide** | Content studio for marketing, not a daily business tool |

---

## 5. What is missing (Build list)

These are **not** in the matrix because they do not exist yet. They are the price of
entry for the modes, in dependency order.

| # | Capability | Mode | Why it is required | Effort |
| --- | --- | --- | --- | --- |
| B-01 | Real billing: plans, seats, credits, invoices, VAT | E | Cloud cannot launch on the Solopreneur mock | L |
| B-02 | Business connectors: Google Drive, Notion, HubSpot, Zendesk, Stripe | E | Knowledge + MCP are only useful if business data is reachable | L |
| B-03 | Unified customer inbox (email, WhatsApp, Slack, web chat) | E | Support/commercial users live in one inbox, not five screens | L |
| B-04 | Approval gates for external actions | E | "AI sent an email to a customer" must be opt-in | M |
| B-05 | Google / Microsoft SSO | E | Business buyers will not use GitHub OAuth | S |
| B-06 | Role-based onboarding with templates | E | First 10 minutes decide retention; today it is a project dialog | M |
| B-07 | Push notifications (web + PWA) | M | Without them mobile is a bookmark | M |
| B-08 | Offline shell + outbox for messages | M | Mobile use happens in lifts and on trains | L |
| B-09 | Camera / document capture | M | Invoices, receipts, whiteboards, business cards | S |
| B-10 | One-tap approvals from a notification | M | The main mobile job for a manager | M |
| B-11 | Voice-first assistant | M | Faster than typing on a phone; voice notes already exist | M |
| B-12 | Data retention & export policy per tenant | E | Cloud procurement requirement | M |

---

## 6. Target information architecture per mode

### 6.1 Entrepreneur — desktop (single pane)

```
Today · Chats · Work · Calendar · People · Knowledge · Company · Money
                                      └─ Settings (3 tabs) · Assistant (persistent)
```

Hidden but palette-reachable: Projects, Files (read-only), Analytics, Billing detail.
Never shown: Git, Workspaces, Infra, Logs, API monitoring, Model config.

### 6.2 FullStackDev — desktop (dockview)

Keep today's workspace, with three fixes:
1. Replace the sidebar app catalogue + Windows menu with **one searchable launcher**
   (promote `MOBILE_APP_GROUPS` to the desktop).
2. Delete the view-mode toggle; make "Desktop" and "Chat" two saved views.
3. Group admin surfaces (Infra, Logs, Metrics, API monitoring, Harness) under one
   **Operations** entry instead of six sidebar items.

### 6.3 Entrepreneur — mobile

```
Today · Chats · Work · More
More: People · Calendar · Knowledge · Company · Money · Settings
```
Home = Today feed (not the 6-section dashboard). Every card is one line + one action:
reply, approve, or open.

### 6.4 FullStackDev — mobile

```
Today · Chats · Work · More
More: Files (read-only) · Git (read-only) · Workspaces (status/restart) · Browsers · Settings
```
Code editing, terminal and infra are explicitly out of scope on phones; deep links open
a "use desktop" state rather than a broken editor.

---

## 7. Rollout order

| Phase | Scope | Exit criterion |
| --- | --- | --- |
| **P0 — Delete** | 7 surfaces: Solopreneur, 5 dead screens, Docs iframe; collapse 35 themes to 2 | No route or import references them |
| **P1 — Modes** | Persona switch (E/F), persona-filtered launcher, E navigation shell | An E user never sees Git/Infra/Logs in any menu |
| **P2 — Mobile** | Persona-aware More groups, Today feed, push + approvals | An E user can run a day from the phone |
| **P3 — Business** | Billing, connectors, unified inbox, approval gates | First paying tenant can onboard without an engineer |
| **P4 — Polish** | One notification inbox, one launcher, one theme pair | Design-system audit passes |

---

## Appendix — code evidence

| Claim | Source |
| --- | --- |
| 39 app keys, multi-instance rules | `client/src/config/apps.js` |
| 4 mobile tabs, 5 launcher groups | `client/src/config/mobile.js` |
| 50 route records, `WELCOME_APP = management-dashboard` | `client/src/router/index.ts` |
| 12 global settings tabs | `client/src/views/GlobalSettings.vue` |
| 8 project settings tabs | `client/src/views/ProjectSettings.vue` |
| 9 chat modes | `docs/features/chats-and-agents.md` |
| Solopreneur is mock data | `client/src/components/solopreneur/useSolopreneur.js` |
| Dead views | `client/src/views/StatusView.vue`, `AboutView.vue`, `LiveEdit.vue`, `SharedView.vue`, `SplitView.vue` — no route references |
| Two notification UIs | `client/src/components/NotificationControl.vue`, `client/src/components/Notifications.vue` |
| 35-theme selector | `client/src/components/ThemeSelector.vue`; unused `assets/daisy-override.css` |
| Docs iframe | `client/src/views/DocsView.vue` |
