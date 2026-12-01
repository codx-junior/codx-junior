# codx-junior for a governed, multi-department enterprise

**Capability review & missing elements · 30 November 2026**

**Scope:** source review of `codx-junior-platform` (`api/`, `client/`, docs, feature manifest and tests), mapped against the customer requirement:

> Every department can build its own apps and connectors, but delivery flows through central IT, integrates with company systems, and is governed by an explicit model for how work is done — with real time roadmap, status, evidence and value.

**Companion prototype:** [`../README.md`](../README.md)

---

## 1. Short answer

**Yes — codx-junior already contains more of the machine than most platforms at this stage.** The agent loop, role profiles, a real coding harness with isolated worktrees, company tickets, CISO detectors and gates, quality guardians, a secrets vault, cost accounting, co-desktops, Docker infrastructure management, logs, MCP and a documented API are all present in the tree. The philosophy is coherent: one company intelligence, many AI teammates, specialists for different roles, evidence rather than claims.

**No — it is not yet the enterprise governance platform the customer is describing.** What exists is a strong, deeply technical **AI delivery toolkit** plus a promising company shell. What the customer is buying is a **control plane**: one place where central IT defines how every department builds, integrates, reviews and releases, with identity, policy, portfolio, evidence, cost and accountability. Today those properties are mostly per-project, advisory, hidden behind feature flags, or absent.

The blunt product statement:

> **codx-junior is ready to be the execution layer for a governed enterprise program. It is not yet ready to be the system of record for that governance.**

That is good news for a prototype and a bounded first sale. It is dangerous if the platform is sold as “enterprise-ready governance” without closing the P0 gaps below.

The default `core` release profile is also important: it enables the developer loop and **hides the governance, company, multi-user and IT surfaces behind the feature manifest** (`api/codx/junior/features.json`). A customer demo must run a full-featured profile, and that profile still contains the gaps in this document.

---

## 2. What is already strong

These are real differentiators and should be preserved, not rebuilt.

| Area | What exists today | Why it matters to this customer | Status |
| --- | --- | --- | --- |
| **Agent delivery loop** | Project-aware chats, tool loop, file edits, commands/tests, streaming, cancellation, background turns | Departments can describe an outcome instead of hand-writing boilerplate | Implemented |
| **Role-based AI team** | Built-in profiles (PM, developer, QA, CISO, analyst, DevOps, …) with their own instructions, tools, model and file matching | Mirrors a real delivery team and lets central IT define specialist behaviour | Implemented |
| **Harness** | Durable session workspace, isolated worktree, branch-aware review, delivery report, audit journal, watchdog | The strongest “coworking with an AI team” primitive in the product | Implemented |
| **Company tickets** | Cross-project workbench, queues, autonomous run, validation gate, human accept/request-changes, delivery record | A real cross-department work intake-to-delivery loop | Implemented, auto-accept by default |
| **CISO engine** | Deterministic detectors, policy ladder, scans, findings, gate journal, pre-commit hook, knowledge-ingestion guard, secret vault, browser-only secret entry | The foundation of a defensible security gate | Implemented but partially wired |
| **Quality guardians** | File-scoped profiles, fast deterministic checks, evidence-bound AI review, verdict ladder, dismiss/suppress/learn, fix-with-verification | Lets central IT define “how code must look” per language and domain | Implemented, not enforced at merge |
| **Evidence & gates** | Test gates, QA policy, delivery contract prompts, CISO verdicts, gate journal | The product already thinks in evidence instead of “trust me” | Partial |
| **Cost & budgets** | Per-call token pricing, cxjcoins, analytics by user/project/model, wallets, company mission budgets, hard stop on mission dispatch | Gives the CFO/CTO a cost signal and the platform a spend envelope | Implemented / partial |
| **Co-working / IT surfaces** | Co-desktops and browser sessions with shared human/AI control, Docker inventory and actions, restricted shell, log explorer, API request metrics | A genuine IT and developer cockpit, not slideware | Implemented (with caveats) |
| **Meetings & calendar** | Live meeting, transcript, recording, AI participants, minutes, decisions and action items → tasks | Makes the executive meeting a first-class source of work | Implemented, project-scoped |
| **Integration surface** | REST + Socket.IO, MCP servers, personal access tokens, OpenAI-compatible endpoint, plugin and agents registry | Can connect to existing company systems and be automated by them | Implemented / partial |
| **Feature registry** | Install-time feature profiles, install modes, single-container deployment, updater | A serious product foundation and a path to packaging by customer tier | Implemented |

### The existing product thesis is right

The docs already articulate the right target: the company is the root, the company AI is the primary contact, every AI teammate works on the same work items, autonomy is bounded by policy and budget, and every outcome must carry evidence (`docs/transformation/ai-company.md`, `docs/transformation/ai-cofounder-product.md`).

The gap is not imagination. It is **productisation and enforcement**.

---

## 3. Missing elements, grouped by what the customer will ask

Status meaning:

- **Absent** — no runtime capability.
- **Partial** — some code exists, but a material piece is missing or it is not reliable end to end.
- **Code-only / hidden** — the capability exists but is not enabled or not reachable in the shipped profile.
- **Advisory** — it can be inspected or prompted, but it does not stop anything.

### 3.1 Governance control plane

| Missing element | What exists today | Why it is a blocker | Priority |
| --- | --- | --- | --- |
| **Organisation-wide policy control** | Policy is per-project JSON (`ciso_policy`, QA policy, guardian policy). No tenant/company policy object, inheritance, mandatory floor or drift report. | Central IT cannot say “all departments block X” once and prove it. Every project can diverge. | P0 |
| **Non-bypassable release gate** | CISO gate is advisory or fails open by default; only a subset of boundary call sites are wired. Guardian and QA verdicts are not consumed by merge. `--no-verify` can waive the pre-commit scan. | A department can bypass security through another tool path. A gate that is optional is not governance. | P0 |
| **Approval matrix & separation of duties** | A single boolean mission approval; the approver can be the author; no 4-eyes, role threshold, quorum, timeout or break-glass. | Enterprise change control and audit require independent approval by risk tier. | P0 |
| **Finding & exception lifecycle** | Scan findings, suppress/learn for guardians, but CISO has no triage, owner, remediation SLA, risk acceptance, expiry or central exception register. Scans are retained only briefly. | Exceptions are how large enterprises actually operate. Without an expiring, evidence-backed register they become permanent risk. | P0 |
| **Tamper-evident, complete audit** | Append-only project JSONL; company journal capped; no hash chain, signature, WORM export or retention. User/role, grant, policy, plugin/MCP and approval changes are not centrally audited. The harness audit endpoint has no authentication dependency. | Auditors need completeness and integrity. This is not yet audit-grade. | P0 |
| **Compliance evidence** | None. No SOC 2 / ISO 27001 control mapping, evidence collection, retention or DSR workflow. | The customer’s security team will ask for a control matrix before pilot. | P1 |
| **SBOM & supply-chain scanning** | CISO’s “supply chain” rules are heuristics over text; no SBOM, dependency CVE scan or container/image scan. | A release gate without dependency and image evidence is incomplete. | P1 |
| **Tenant-wide autonomy switch** | Per-actor budgets, per-run pause and stop. No company-wide freeze, propose-only mode or global spend kill switch; interactive chat budgets are advisory. | CISO/CEO need one control to stop the AI workforce without killing the platform. | P0 |

### 3.2 Identity, access and isolation

| Missing element | What exists today | Why it is a blocker | Priority |
| --- | --- | --- | --- |
| **Enterprise SSO / SCIM / MFA** | Local users, passwords and GitHub OAuth only. No SAML/OIDC/LDAP, group mapping, SCIM provisioning or MFA. | Central IT will not run department apps on local accounts. | P0 |
| **API-boundary authorisation** | Session middleware resolves `codx_path` without checking the user’s project grants; file routes rely on that session. Company writes are checked; file reads/writes are not consistently. | A department user who knows a path can potentially read or edit another department’s project. | P0 |
| **Tenant / data isolation** | Project permission model, but no tenant boundary, per-project encryption, residency control or separate data planes. Global configs and secrets are instance-wide. | A multi-department deployment requires enforceable separation, not convention. | P0 |
| **Working proxy authentication** | `/api/forward-auth` returns `"ok"` unconditionally. | Any published workspace app behind Traefik can be unauthenticated. This alone blocks a security review. | P0 |
| **Per-user quotas and sandbox limits** | Co-desktops are globally capped (10 sessions), no per-user quota, no DLP/recording, no resource budget per workspace. | A shared enterprise platform needs fair use and blast-radius controls. | P1 |
| **Role model for approvals / guardians** | Admin, manager, user, company and project roles exist; no approval authority, release manager, risk owner or auditor roles. | Governance roles need identities distinct from “can edit project”. | P1 |

### 3.3 Portfolio, planning and real-time company state

| Missing element | What exists today | Why it is a blocker | Priority |
| --- | --- | --- | --- |
| **Portfolio / programme hierarchy** | Projects, company links, missions and boards. No portfolio, programme, initiative, owner, stage, budget, health rollup or investment case object. | Department roadmaps cannot roll into one executive portfolio. | P0 for the buyer |
| **Roadmap, milestones and baselines** | Task due dates and a derived Gantt marker. No milestones, baselines, phase gates or committed dates. | A CEO cannot govern a roadmap made of task dates. | P0 |
| **Cross-project dependencies** | Step dependencies inside a run; board parent links. No dependency graph, critical path, blocker propagation or release impact. | Helix/Atlas-type cross-team blockers are exactly what the customer needs to see. | P1 |
| **Department intake and triage** | Board columns and company tickets, but no department inbox, intake form, scoring, WIP limits, approval threshold or SLA. | “Departments build their own apps” needs a governed request path, not a blank board. | P0 |
| **Incidents & SLA** | No incident model, severity, on-call, response/resolution clock, breach escalation, timeline or postmortem. | CEO requirement explicitly includes incidents; this is absent, not partial. | P0 |
| **Risk register & decision log** | Security posture and meeting notes; no enterprise risk with likelihood/impact/owner/mitigation; decisions captured as meeting text only. | The decision queue in the prototype is currently a mock because there is no general decision object. | P1 |
| **Real-time portfolio health** | Task-level Socket.IO is live; mission/company snapshot can lag one autopilot cycle; dashboard is request-refresh based. | “View in real time the roadmap, advances, status” needs streaming plus alert rules. | P1 |
| **Executive reports / digests** | Dashboard widgets and assistant prompts. No generated, stored, scheduled or exported board/exec report. | The CEO/CTO wants a repeatable board pack, not a chat answer. | P1 |
| **Business KPI engine** | Free-form business metrics, manual cockpit, task counts and a client-side “health” heuristic. | ROI, KPI and value need definitions, baselines, ownership and history. | P1 |

### 3.4 ROI, cost and finance

| Missing element | What exists today | Why it is a blocker | Priority |
| --- | --- | --- | --- |
| **Value realisation / ROI** | Mission result text and manually entered business plan. No benefit baseline, value per initiative, payback, NPV or cost-to-value. | The first CEO question — “what did this return?” — cannot be answered from the platform. | P0 for the buyer |
| **Department/team budgets and chargeback** | Mission budgets, project/team spend views, user wallets. No department budget, recurring cost baseline, variance or finance export. Ordinary project/chat spend is not rolled into portfolio budgets. | Central IT cannot run showback, and Finance cannot reconcile. | P0 |
| **Real-currency cost** | cxjcoins are internal, editable prices. No provider invoice reconciliation or currency mapping. | “Cost” must survive a CFO’s scrutiny. | P1 |
| **Cost per outcome / ticket** | Ticket has an autonomy budget but no spent field or cost rollup per ticket/deliverable. | Enables prioritisation and pricing of the internal platform. | P1 |
| **Forecast and alerts** | Budget remaining, manual review. No burn forecast, anomaly alerts or reallocation workflow. | Cost governance needs anticipation, not a monthly report. | P2 |

### 3.5 IT operations, CI/CD and enterprise integration

| Missing element | What exists today | Why it is a blocker | Priority |
| --- | --- | --- | --- |
| **CI/CD integration** | No GitHub Actions/GitLab/Jenkins/Argo CD pipeline integration, pipeline execution, artifact record or deployment gate. The repo’s own workflows only publish codx-junior images. | Central IT already has a CI/CD estate. codx-junior must plug in, not become a parallel silo. | P0 |
| **Environment promotion** | No staging/production model, config diff, promotion approval or deployment record. | “From requirement to production” is not true without environments and promotion. | P0 |
| **Source hosting / real PRs** | Local git and a local “PR” concept; GitHub client is repository metadata only. No GitLab/Bitbucket/Azure DevOps, webhooks, branch protection or real PR checks. | Enterprise approvals live in the SCM/PR. | P0 |
| **ITSM / ticketing integration** | Internal ticket system only; no Jira/ServiceNow sync, CMDB, change records or SLA fields. | The customer already has a ticketing system and central IT processes. | P0 |
| **Observability export** | In-app log explorer and API metrics; no OpenTelemetry/Prometheus/Grafana/Sentry/Datadog export, log shipping, tracing or alerting. | Central monitoring cannot see codx-junior or its workloads. | P1 |
| **Fleet / cloud / Kubernetes** | Docker Engine panel. Multi-host UI calls endpoints that do not exist; no Kubernetes backend, host onboarding, SSH key management or cloud provisioning. | A large enterprise is not a single Docker host. | P1 |
| **Backup / DR / HA** | Single container, one web worker, no backup/restore, HA, rolling deployment or DR runbook. | Not sellable as a production system of record. | P1 |
| **Secrets / KMS** | Local Fernet vault; no Vault/KMS/HSM, rotation, leases, dynamic credentials or per-environment secret scopes. | Enterprise security will require external secret management. | P1 |
| **Connector governance** | MCP project scopes and allowlists; connector certification only as concept. No central catalog with owner, version, data contract, review, deprecation, egress policy or marketplace. | “Departments build connectors” ends in sprawl without a registry. | P0 |
| **Plugin / MCP sandboxing** | Plugins are imported in-process with admin rights; MCP keys can be plaintext; no signature, sandbox, per-profile grant or egress control. | Cannot safely let departments extend the platform. | P1 |
| **Native IDE integration** | Code-server/VSCodium image options and an “open in editor” shell command. No IntelliJ/JetBrains gateway, no native VS Code extension, no persistent user home. | Developer requirement explicitly includes IntelliJ. This is not yet a real coworking IDE platform. | P1 |
| **Working workspace runtime** | Workspace creation path is incomplete (constructor call and missing method); lifecycle APIs absent; storage not on the mounted volume by default. | The co-working demo can fail at the first click. Must be fixed/validated before a pilot. | P0 |

### 3.6 Product, UX and packaging

| Missing element | What exists today | Why it matters | Priority |
| --- | --- | --- | --- |
| **One role-aware experience** | 60+ client routes, 13 company sections and a dockview desktop. The same navigation is shown to every role. | A CEO, department lead, IT operator and developer cannot all succeed in an IDE-like shell. The new prototype proposes four lenses. | P0 UX |
| **One interaction layer for the company AI** | Project chats, company assistant, harness, meeting AI and agent profiles are separate entry points. | The customer asked for **one** HAL-like company intelligence. Multiple chat windows dilute the value and the accountability. | P0 UX |
| **Narrative-first executive surface** | Dashboards of cards; business data partly manual; no “what matters, why, what I would do” briefing. | Executives buy decisions and outcomes, not panels. | P0 UX |
| **Portfolio / roadmap / ticketing as first-class surfaces** | Boards and tasks, company tickets; no initiative roadmap or portfolio view. | Departments and the CEO need one time-based view. | P0 UX |
| **Governance as a top-level control plane** | CISO is a project app; quality is a Git tab; policies are settings. | Central IT cannot define standards from a tab buried inside one project. | P0 UX |
| **IT operations and developer coworking as coherent workspaces** | Infra, desktop, logs and harness exist as separate apps. | The IT/developer experience is a collection of tools, not a workplace. | P1 UX |
| **Demo honesty / packaging** | A `core` install hides governance; the full profile mixes implemented, partial and design-only surfaces. | Customer demos need a labelled, deterministic demo mode and a clear “what is real” matrix. | P0 |

---

## 4. The ten gaps that will block an enterprise pilot

1. **Proxy auth is a stub.** `/api/forward-auth` accepts everything; do not expose workspaces or apps until it validates sessions and groups.
2. **Workspace/dev-container runtime is not reliable.** The create path is broken, lifecycle routes are missing and storage is ephemeral. “Coworking” is the developer promise; it must work.
3. **No enterprise identity.** SSO/OIDC/SAML, SCIM, MFA and group mapping are table stakes for central IT.
4. **No enforceable release control.** CISO/QA/guardian verdicts do not consistently gate merge or deployment; a waiver is still possible. The gate must be server-enforced, not agent-invoked.
5. **No org-wide audit and policy plane.** Per-project policies and project-local journals cannot be audited centrally; user, role and policy changes are not all logged.
6. **No real CI/CD, ITSM or environment promotion.** The platform is a parallel island rather than the connective tissue between department work and enterprise systems.
7. **No portfolio, roadmap, milestone or incident model.** The executive views can be mocked beautifully, but the data model must exist for them to be real.
8. **No value/ROI model.** Costs are visible; value is not. Without benefit baselines and allocation, “ROI” is a slide.
9. **No tenant isolation / API-boundary authorisation.** A multi-department deployment cannot rely on path boundaries and project settings as its security boundary.
10. **The UX does not organise itself around roles.** The new prototype is a proposal for this, not a reskin; the information architecture must change with it.

---

## 5. Recommended product packaging

Do not try to build all of this before the first customer conversation. Package the platform as three layers:

### A. Control plane (central IT owns it)

- Identity: SSO/SCIM, roles, approval authority.
- Company policy: versioned, inherited, mandatory floors, exceptions with expiry.
- Portfolio and investment: departments, initiatives, milestones, dependencies, value cases.
- Evidence ledger: tamper-evident, exportable, tied to release decisions.
- Connector registry: owner, data contract, certification, version, egress.
- Finance: budgets, showback/chargeback, value realization.
- Approvals inbox and risk register.

### B. Execution plane (departments and AI teams use it)

- Company AI (Junior) as the single entry point.
- Agent team profiles + harness + isolated worktrees.
- Governed intake → sandbox → build → verify → release.
- Coworking studio with VSCodium/IntelliJ, logs, tests, previews.
- MCP/connectors through the registry only.
- Existing company tickets and meetings as work sources.

### C. Experience plane (role lenses on one truth)

- **Executive** — value, risk, decisions, cost, incidents, meetings.
- **Department** — portfolio, roadmap, capacity, intake, tickets.
- **Central IT** — governance, standards, environments, releases, operations.
- **Developer** — coworking studio, ticket, IDE, logs, checks, evidence.

This is exactly what the prototype demonstrates.

---

## 6. Suggested sequencing

### P0 — Make the promise true (weeks 0–6)

- Fix forward-auth and workspace creation/persistence; add per-user workspace quotas.
- Make the release gate server-enforced at PR/merge/deploy; remove the silent `--no-verify` path; require expiring approvals.
- Add SSO/OIDC (even a single IdP) + group mapping + MFA.
- Enforce project/tenant authorisation at the API boundary.
- Add org policy inheritance with a mandatory floor and a drift report.
- Add a finding/exception lifecycle with owner, expiry and evidence.
- Complete audit events for identity, grants, policy, approvals and connector changes; protect the audit endpoint.
- Label the demo: “implemented / preview / mocked”.

### P1 — Make it enterprise-operable (weeks 6–14)

- GitHub/GitLab PR checks, Argo CD / Jenkins/Actions integration, environment promotion and deployment records.
- Jira/ServiceNow bidirectional sync and SLA/change records.
- OpenTelemetry/Prometheus/log export.
- Department intake, approval matrix, WIP limits, SLA.
- Portfolio/programme/initiative model, milestones, dependencies, exec report export.
- Cost allocation by department/initiative, real-currency mapping and finance export.
- Incident/on-call model.

### P2 — Make it a company OS (weeks 14–24)

- Value realization: benefit baseline, value per deliverable, payback, cost-to-value.
- Risk register, decision log, compliance packs (SOC 2/ISO 27001 evidence mapping).
- SBOM/dependency/image scanning.
- Connector catalogue with certification and egress policy; MCP OAuth and per-profile grants.
- Kubernetes/fleet backend, HA, backup/restore, external KMS.
- Native JetBrains Gateway / VS Code extension.

---

## 7. How the UI prototype addresses the experience gaps

| Customer need | Prototype surface | Design decision |
| --- | --- | --- |
| CEO/CTO: ROI, KPI, status, cost, incidents, meetings | **Briefing** (`/`) | Narrative “Junior's read” first, then KPI strip, value-vs-cost chart, decision queue, incidents and meeting week. Decisions are the primary action, not charts. |
| Departments: roadmap, status, tickets | **Portfolio** (`/portfolio`) and **Delivery** (`/delivery`) | A visible five-quarter roadmap by department; initiative detail with value, gate, risks and workstreams; governed app request; delivery board with evidence/gate chips. |
| IT: coworking, infrastructure, CI/CD, ticketing | **Governance** (`/governance`) and **IT operations** (`/operations`) | Central policy and approval queue; finding/guardian and audit ledger; environments, release trains, service health, toolchain and incident room. |
| Developers: coworking, IDEs, logs, ticketing | **Coworking studio** (`/studio`) | Live session with VSCodium/IntelliJ actions, code, logs, preview, checks, Junior timeline and the ticket in one surface. |
| Company AI (HAL) | Persistent **Junior** rail | One always-present intelligence, context-aware, proactive, with decisions and evidence; not a floating chat bubble or a separate app. |
| Different altitudes | **Perspective** switcher | Same company truth, four lenses; route + navigation adapt to the role. |
| Governance “how it must work” | **Governance** page | Standards as code, autonomy ladder, human boundary, exceptions, audit, guardian verdicts. |

The visual direction is deliberately different from the current product: warm paper, ink and a signal coral, with a dark “instrument rail” for Junior. The goal is a **company cockpit**, not another code IDE. The current large dockview desktop is powerful for a technical operator but unreadable for a CEO; the prototype keeps technical density only where the developer/IT lens needs it.

---

## 8. What not to do

- **Do not rebuild the agent engine.** The harness, profiles, tool loop and company tickets are the strongest asset.
- **Do not build every missing thing for the demo.** The prototype is honest about mock data; the product plan should focus on P0 proof points.
- **Do not sell “governance” as a dashboard.** The value is enforcement and evidence. If the gate can be bypassed, the UI is theatre.
- **Do not add another assistant.** One company AI, grounded in the same company state, is the differentiator. Multiple chat entry points cause the exact confusion the current product suffers from.
- **Do not assume the UI can fix a missing domain model.** Roadmap, decisions, incidents and value need first-class objects before they can be live.

---

## 9. Questions to validate with the customer

1. Which identity provider and which groups define department, IT, approver and auditor roles?
2. Is central IT the release authority for every environment, or only tier 0/1 services?
3. Which systems must be integrated for the pilot: SCM, CI/CD, ITSM, ERP/CRM, observability, data catalogue?
4. What does “ROI” mean for them: hard savings, avoided cost, revenue influence or hours saved? Who signs off the baseline?
5. Which data classes and residency rules apply to department apps and connectors?
6. Does the pilot need production deployment, or a governed staging environment with a manual promotion to an existing pipeline?
7. What evidence does their audit/security team accept today (SOC 2, ISO 27001, internal control framework)?
8. How many departments, projects, concurrent developers and co-desktops in the first 90 days?
9. Is the desired operating model a central platform team with department autonomy, or a fully federated model with central standards?
10. What would make the first 30 days a success: one governed connector in production, a portfolio review pack, or a measurable cycle-time reduction?

---

## 10. Evidence notes

The audit was based on source-level review of the current tree, not marketing documentation. Key paths:

- **Feature packaging:** `api/codx/junior/features.json`, `api/codx/junior/features.py`, `codx-junior-installer/install.sh`
- **CISO / gates / vault:** `api/codx/junior/security/ciso/`, `api/codx/junior/api/ciso.py`
- **Guardians / QA:** `api/codx/junior/quality/`, `api/codx/junior/tools/qa_tools.py`
- **Harness / audit:** `api/codx/junior/harness/`, `api/codx/junior/api/harness.py`
- **Company / portfolio / cost:** `api/codx/junior/company/`, `api/codx/junior/analytics/`, `api/codx/junior/ticketing/`
- **Identity / authorisation:** `api/codx/junior/model/user.py`, `api/codx/junior/security/user_management.py`, `api/codx/junior/app.py`, `api/codx/junior/api/files.py`
- **Forward auth:** `api/codx/junior/api/users.py`
- **Workspaces / coworking:** `api/codx/junior/api/workspaces.py`, `api/codx/junior/workspaces/`, `api/codx/junior/browser/`, `api/codx/junior/api/computer.py`
- **Infra / logs:** `api/codx/junior/api/infra.py`, `api/codx/junior/logs/`, `api/codx/junior/api_logs/`
- **Client shell:** `client/src/router/index.ts`, `client/src/views/CompanyView.vue`, `client/src/components/company/`, `client/src/components/layout/`
- **Roadmap/capability docs:** `docs/transformation/ai-company.md`, `docs/transformation/ai-cofounder-product.md`, `docs/features/`, `docs/product/v0.0.1-feature-matrix.md`

Some capabilities cited as implemented are hidden in the default `core` profile. Some are implemented but have critical stubs. Those distinctions are the point of this document.
