// ─────────────────────────────────────────────────────────────────────────────
// Single source of truth for "how to open an app".
//
// Each entry describes an app that can be opened either:
//   • as a desktop dockview PANEL  (expert view mode / desktop screens), or
//   • as a mobile ROUTE            (mobile screens / router mode).
//
// `openApp(appKey, payload)` (see router/navigate.js) reads this registry and
// picks the right strategy, so the rest of the app never needs to branch on
// isMobile / isDesktopMode again.
// ─────────────────────────────────────────────────────────────────────────────

// Transient payload hand-off for mobile routes. Some apps need rich objects
// (a chat, a team member, a workspace…) that can't be encoded in the URL.
// `openApp` stashes them here and <AppRouteView> reads them back per app.
const PENDING = {}

export function setPendingParams(appId, params) {
  PENDING[appId] = params
}

export function getPendingParams(appId) {
  return PENDING[appId] || null
}

export function clearPendingParams(appId) {
  delete PENDING[appId]
}

// ─────────────────────────────────────────────────────────────────────────────
// MULTI-INSTANCE APPS
//
// By default an app is SINGLE-INSTANCE: opening it again focuses the panel that
// is already open (the UI store de-duplicates by the app's `key`).
//
// Apps that may legitimately live in more than one panel at a time opt in with:
//
//     multiInstance: true
//
// Their per-instance identity is described with the same helpers used by every
// other app — `desktopKey` / `desktopTabId` / `desktopParams`. For example a
// Task Manager instance is a single BOARD, so several boards can be open side by
// side while re-opening the same board just focuses its existing panel.
// ─────────────────────────────────────────────────────────────────────────────

export const APPS = {
  // ── Primary apps ──────────────────────────────────────────────────────────
  home: {
    id: 'home', title: 'Home', component: 'home', icon: 'fa-solid fa-home',
    route: () => ({ name: 'home' })
  },

  // Voice assistant as its own desktop TAB/PANEL. The assistant is a
  // workspace-level surface, so it can be docked in the left bar (default),
  // undocked to float over the workspace, or parked in a tab of its own: this
  // entry is the tab (components/voice/VoiceAssistantTab.vue). Opened by the
  // panel chrome and by the left bar launcher while the placement is `tab`.
  assistant: {
    id: 'assistant', title: 'Assistant', component: 'assistant',
    icon: 'fa-solid fa-wave-square',
    route: () => ({ name: 'assistant' })
  },

  // Tasks — the general task table of the installation. It is the screen the
  // "Tasks" item opens: the latest tasks of every board/project, paged, with
  // the board and column as columns. From a row the user opens the board (the
  // `tasks` app below), which is why both entries exist: `task-list` is the
  // table, `tasks` is the board canvas.
  'task-list': {
    id: 'task-list', title: 'Tasks', component: 'global-tasks',
    icon: 'fa-solid fa-list-check',
    route: () => ({ name: 'tasks' })
  },

  // Board management: every board with its flow and responsible. The board
  // responsible also manages descendant boards without an explicit one.
  'board-management': {
    id: 'board-management', title: 'Board management', component: 'board-management',
    icon: 'fa-solid fa-table-columns',
    route: () => ({ name: 'board-management' })
  },

  // Board canvas. Kept under the historical 'tasks' key so existing links,
  // saved layouts and internal openers keep working; it is no longer the
  // target of the "Tasks" menu.
  tasks: {
    id: 'tasks', title: 'Board', component: 'tasks', icon: 'fa-brands fa-trello',
    // Several Task Managers can be open at once — one per board. The board is
    // what identifies each instance, so different boards become independent
    // panels while re-opening the same board (or opening with no board at all)
    // just focuses the panel that is already showing it.
    multiInstance: true,
    desktopKey: p => (p.board ? `tasks-${p.board}` : 'tasks'),
    desktopTabId: p => (p.board ? `tasks-${p.board}` : undefined),
    desktopParams: p => ({
      board: p.board,
      // The requested board view travels with the panel params: a manager
      // opening a sprint from Planning wants its timeline, not the default one.
      ...(p.view ? { view: p.view } : {})
    }),
    // Single (non-desktop) mode keeps the open board in the ROUTE (id + name), so
    // refreshing the page or coming back from another route reopens that board
    // (see router/index.ts: "/:projectName/kanban/:board?/:boardName?").
    route: p => ({
      name: 'kanban',
      params: {
        ...(p.board ? { board: p.board } : {}),
        ...(p.boardName ? { boardName: p.boardName } : {})
      },
      ...(p.view ? { query: { view: p.view } } : {})
    })
  },

  // Planning — the roadmap of the CURRENT project: real-time buckets around the
  // deadlines, the pace prediction and the early alarms (PlanningView.vue). It
  // used to be an alias of the board panel with `view: 'planning'`, a view the
  // board never implemented, so "Planning" actually opened the task table.
  planning: {
    id: 'planning', title: 'Planning', component: 'planning',
    icon: 'fa-solid fa-diagram-project',
    route: () => ({ name: 'planning' })
  },

  // Work overview — the ENTRY POINT of the work area (WorkOverviewView.vue):
  // the recap of the last X days (filter, default 3) — completed, created, open,
  // blocked, the status distribution, the boards that moved and the period
  // rows — plus the hand-over to Planning, which owns the roadmap, the
  // prediction and the early alarms and is in turn the door to every board and
  // sprint. Planning stays its own app: the overview looks back, Planning looks
  // forward.
  'work-overview': {
    id: 'work-overview', title: 'Work overview', component: 'work-overview',
    icon: 'fa-solid fa-chart-column',
    route: () => ({ name: 'work-overview' })
  },

  // Agenda / Calendar manager — ONE global agenda across every project
  // (design/06-calendar/01-analysis.md, decision D1): the projects are a FILTER
  // of the view, never a data root. Desktop mode → dockview panel; single/mobile
  // mode → "/:projectName/calendar" (see router/index.ts + views/CalendarView.vue).
  calendar: {
    id: 'calendar', title: 'Calendar', component: 'calendar', icon: 'fa-regular fa-calendar-days',
    route: () => ({ name: 'calendar' })
  },

  // Harness mode: the DSH-like workspace (workspaces + sessions, "Into the
  // Unknown" composer, collapsible run steps and delivery report).
  // It is an ORDINARY app: a dockview panel on desktop — exactly like the Git
  // or File Explorer views — and the "/harness-mode" route in single / mobile
  // mode. It must never take the whole window away from the workspace.
  'harness-mode': {
    id: 'harness-mode', title: 'Harness mode', component: 'harness-mode', icon: 'fa-solid fa-bolt',
    route: () => ({ name: 'harness-mode' })
  },

  // Native harness observability: runs, worker/watchdog health and the
  // append-only audit journal of every piece of work handled by the
  // @codx-junior profile. Read-only view over /api/harness/*.
  harness: {
    id: 'harness', title: 'Harness diagnostics', component: 'harness', icon: 'fa-solid fa-heart-pulse',
    route: () => ({ name: 'harness' })
  },

  // CISO security view: posture, background scans, findings, detector rules,
  // policy and the gate journal of the active project. Desktop mode → dockview
  // panel; single/mobile mode → "/:projectName/ciso". The backend is the
  // deterministic security engine (`/api/ciso/*`), not an LLM opinion.
  ciso: {
    id: 'ciso', title: 'CISO', component: 'ciso', icon: 'fa-solid fa-shield-halved',
    route: () => ({ name: 'ciso' })
  },

  // QA view: the quality control room of the project (status, KPIs, every
  // test, runs, policy and the rules of the qa/file profiles). The backend is
  // the deterministic QA engine (`/api/qa/*`), shared with the agent tools.
  qa: {
    id: 'qa', title: 'QA', component: 'qa', icon: 'fa-solid fa-vial-circle-check',
    route: () => ({ name: 'qa' })
  },

  chat: {
    id: 'chat', title: 'Chat', component: 'chat', icon: 'fa-regular fa-comments',
    desktopKey: p => (p.chat?.id ? `chat-${p.chat.id}` : undefined),
    desktopTabId: p => p.chat?.id,
    desktopParams: p => ({ chat: p.chat, ...(p.workspace ? { workspace: p.workspace } : {}) }),
    route: p => p.workspace
      ? { name: 'chat-workspace', params: { chatId: p.chat?.id, chatName: p.chat?.name, workspaceId: p.workspace.id, workspaceName: p.workspace.name } }
      : { name: 'chat', params: { chatId: p.chat?.id, chatName: p.chat?.name || `chat-${p.chat?.id}` } }
  },

  messenger: {
    id: 'messenger', title: 'Messenger', component: 'messenger', icon: 'fa-regular fa-comments',
    route: () => ({ name: 'messenger' })
  },

  meet: {
    id: 'meet', title: 'Meet', component: 'meet', icon: 'fa-solid fa-video',
    desktopParams: p => ({ meetId: p.meetId }),
    route: p => p.meetId
      ? { name: 'meet-session', params: { meetId: p.meetId } }
      : { name: 'meet' }
  },

  // Meeting recap: transcript, minutes, recording and the "create tasks from
  // the action items" workflow. It is a normal app so it opens as a panel in
  // the desktop workspace and as a route on mobile.
  'meet-summary': {
    id: 'meet-summary', title: 'Meeting summary', component: 'meet-summary',
    icon: 'fa-solid fa-pen-to-square',
    desktopParams: p => ({ meetId: p.meetId }),
    route: p => ({ name: 'meet-summary', params: { meetId: p.meetId } })
  },

  team: {
    id: 'team', title: 'Team', component: 'team', icon: 'fa-solid fa-people-group',
    // A single, project-scoped screen. When a team id is supplied it becomes
    // part of the URL ("/:projectName/team/<teamId>") so the selected team
    // survives a refresh / back-navigation (see router/index.ts + TeamView).
    desktopParams: p => ({ teamId: p.teamId }),
    route: p => (p.teamId
      ? { name: 'team', params: { teamId: p.teamId } }
      : { name: 'team' })
  },

  // ── Workspaces & browsers ─────────────────────────────────────────────────
  workspaces: {
    id: 'workspaces', title: 'Workspaces', component: 'workspaces', icon: 'fa-solid fa-server',
    route: () => ({ name: 'workspaces' })
  },

  workspace: {
    id: 'workspace', title: 'Workspace', component: 'workspace', icon: 'fa-regular fa-window-maximize',
    desktopKey: p => `workspace-${p.workspace?.key}`,
    desktopTabId: p => `workspace-${p.workspace?.key}`,
    // Expose the workspace under the semantic `workspace` key (same convention
    // as `chat`) so name / path reach the Tab and AppWindow readers, which look
    // up `params.params.workspace` directly.
    desktopParams: p => ({ workspace: p.workspace }),
    route: p => ({ name: 'workspace', params: { workspaceId: p.workspace?.key, workspaceName: p.workspace?.name } })
  },

  'browser-sessions': {
    id: 'browser-sessions', title: 'Computer Sessions', component: 'browser-sessions', icon: 'fa-solid fa-desktop',
    route: () => ({ name: 'browsers' })
  },

  'browser-viewer': {
    id: 'browser-viewer', title: 'Browser', component: 'browser-viewer', icon: 'fa-regular fa-compass',
    multiInstance: true,
    desktopKey: p => (p.sessionId ? `browser-${p.sessionId}` : undefined),
    desktopTabId: p => (p.sessionId ? `browser-${p.sessionId}` : undefined),
    desktopParams: p => ({ sessionId: p.sessionId }),
    route: p => ({
      name: 'browser-session',
      params: { sessionId: p.sessionId, sessionName: p.name || p.sessionName }
    })
  },

  // ONE coworking session rendered as an independent VIEW/TAB: the internal
  // session view (live co-desktop) only, without the coworking manager wrapper
  // and without its chat pane. Opened from the chevron of the Coworking menu
  // entry (components/main-menu/CoworkingMenu.vue). One panel per session —
  // re-opening the same session focuses its existing panel.
  'coworking-session': {
    id: 'coworking-session', title: 'Coworking', component: 'coworking-session', icon: 'fa-regular fa-window-maximize',
    multiInstance: true,
    desktopKey: p => (p.sessionId ? `coworking-${p.sessionId}` : undefined),
    desktopTabId: p => (p.sessionId ? `coworking-${p.sessionId}` : undefined),
    desktopParams: p => ({ sessionId: p.sessionId }),
    route: p => ({
      name: 'coworking-session',
      params: { sessionId: p.sessionId, sessionName: p.sessionName || p.name }
    })
  },

  // ── Infrastructure (Docker) ───────────────────────────────────────────────
  // Deployed containers, compose stacks, images, volumes, networks and daemon
  // events for the active host. Desktop mode → dockview panel; single/mobile
  // mode → "/:projectName/infra". Data comes from API.infra (see
  // src/api/modules/infra.js), which is mock-backed until the backend lands.
  infra: {
    id: 'infra', title: 'Infrastructure', component: 'infra', icon: 'fa-solid fa-server',
    route: () => ({ name: 'infra' })
  },

  // ── Files ─────────────────────────────────────────────────────────────────
  'file-explorer': {
    id: 'file-explorer', title: 'File Explorer', component: 'file-explorer', icon: 'fa-solid fa-folder-open',
    route: () => ({ name: 'file-explorer' })
  },

  'file-viewer': {
    id: 'file-viewer', title: 'File', component: 'file-viewer', icon: 'fa-regular fa-file',
    desktopKey: p => (p.filePath ? `file-viewer-${p.filePath}` : undefined),
    desktopTabId: p => (p.filePath ? `file-viewer-${p.filePath}` : undefined),
    desktopParams: p => ({ filePath: p.filePath }),
    route: p => ({ name: 'file-viewer', params: { filePath: p.filePath } })
  },

  // ── Git ───────────────────────────────────────────────────────────────────
  'git-view': {
    // Displayed as "Repository" (panel/tab title); the app key, the route and
    // GitView.vue keep their Git names.
    id: 'git-view', title: 'Repository', component: 'git-view', icon: 'fa-solid fa-code-branch',
    // A caller can land on a tab and on an explicit comparison (the harness
    // header opens Review on the task branch vs the active branch). Both modes
    // receive the same param names: desktop via `desktopParams`, route via the
    // query string (read back by AppRouteView).
    desktopParams: p => ({
      ...(p.params || {}),
      ...(p.tab ? { tab: p.tab } : {}),
      ...(p.compareBranch ? { compareBranch: p.compareBranch } : {}),
      ...(p.compareTo ? { compareTo: p.compareTo } : {})
    }),
    route: p => ({
      name: 'git-view',
      query: {
        ...(p.tab ? { tab: p.tab } : {}),
        ...(p.compareBranch ? { compareBranch: p.compareBranch } : {}),
        ...(p.compareTo ? { compareTo: p.compareTo } : {})
      }
    })
  },

  // ── Knowledge / docs ──────────────────────────────────────────────────────
  wiki: {
    id: 'wiki', title: 'Wiki', component: 'wiki', icon: 'fa-solid fa-graduation-cap',
    route: () => ({ name: 'wiki' })
  },

  docs: {
    id: 'docs', title: 'Docs', component: 'docs', icon: 'fa-solid fa-book',
    route: () => ({ name: 'docs' })
  },

  knowledge: {
    id: 'knowledge', title: 'Knowledge', component: 'knowledge', icon: 'fa-solid fa-magnifying-glass',
    desktopParams: p => ({ ...(p.params || {}) }),
    route: () => ({ name: 'knowledge' })
  },

  knowledge_settings: {
    id: 'knowledge_settings', title: 'Knowledge Settings', component: 'knowledge_settings', icon: 'fa-solid fa-sliders',
    route: () => ({ name: 'knowledge-settings' })
  },

  // Alias used by the wiki UI. It opens the existing Knowledge Settings panel
  // directly on its Wiki tab instead of pointing at a non-existent app (which
  // used to show an empty panel).
  wiki_settings: {
    id: 'wiki_settings', title: 'Wiki Settings', component: 'knowledge_settings', icon: 'fa-solid fa-sliders',
    desktopParams: p => ({ ...(p.params || {}), tab: 'wiki' }),
    route: () => ({ name: 'knowledge-settings', query: { tab: 'wiki' } })
  },

  // ── Project & user ────────────────────────────────────────────────────────
  projects: {
    id: 'projects', title: 'Projects', component: 'projects', icon: 'fa-solid fa-cubes',
    route: () => ({ name: 'projects' })
  },

  settings: {
    id: 'settings', title: 'Project Settings', component: 'settings', icon: 'fa-solid fa-gear',
    route: () => ({ name: 'settings' })
  },

  'global-settings': {
    id: 'global-settings', title: 'Global Settings', component: 'global-settings', icon: 'fa-solid fa-gear',
    route: () => ({ name: 'global-settings' })
  },

  account: {
    id: 'account', title: 'Account', component: 'account', icon: 'fa-solid fa-user',
    route: () => ({ name: 'account' })
  },

  // ── Logs & analytics ──────────────────────────────────────────────────────
  'log-viewer': {
    id: 'log-viewer', title: 'Logs', component: 'log-viewer', icon: 'fa-solid fa-file-lines',
    route: () => ({ name: 'log-viewer' })
  },

  'chat-logs': {
    id: 'chat-logs', title: 'Chat logs', component: 'chat-logs', icon: 'fa-solid fa-magnifying-glass-chart',
    route: () => ({ name: 'chat-logs' })
  },

  'decision-model-logs': {
    id: 'decision-model-logs', title: 'Decision model logs', component: 'decision-model-logs', icon: 'fa-solid fa-diagram-project',
    // Desktop mode → opens as a tab (dockview panel) next to the other panels;
    // single mode → the project-scoped route "/:projectName/decision-model-logs"
    // (see router/index.ts + store/ui.openDecisionModelLogs).
    route: () => ({ name: 'decision-model-logs' })
  },

  metrics: {
    id: 'metrics', title: 'Metrics', component: 'metrics', icon: 'fa-solid fa-chart-area',
    route: () => ({ name: 'metrics' })
  },

  analytics: {
    id: 'analytics', title: 'Analytics', component: 'analytics', icon: 'fa-solid fa-chart-area',
    route: () => ({ name: 'analytics' })
  },

  // Per-request API performance (latency / throughput / errors) recorded by the
  // backend and exposed at /api/api-logs/*. Desktop mode → dockview panel;
  // single/mobile mode → "/:projectName/api-monitoring".
  // Data comes from src/api/modules/apiLogs.js.
  'api-monitoring': {
    id: 'api-monitoring', title: 'API monitoring', component: 'api-monitoring', icon: 'fa-solid fa-gauge-high',
    route: () => ({ name: 'api-monitoring' })
  },

  // ── Team ──────────────────────────────────────────────────────────────────
  'team-channel': {
    id: 'team-channel', title: 'Channel', component: 'team-channel', icon: 'fa-solid fa-hashtag',
    desktopKey: p => `team-channel-${p.channel?.id}`,
    desktopTabId: p => `team-channel-${p.channel?.id}`,
    desktopParams: p => ({ team: p.team, channel: p.channel }),
    route: p => ({ name: 'team-channel', params: { channelId: p.channel?.id } })
  },

  'team-dm': {
    id: 'team-dm', title: 'Direct message', component: 'team-dm', icon: 'fa-solid fa-user',
    desktopKey: p => `team-dm-${p.team?.id}-${p.member?.id}`,
    desktopTabId: p => `team-dm-${p.team?.id}-${p.member?.id}`,
    desktopParams: p => ({ team: p.team, member: p.member, chatId: p.chatId }),
    route: p => ({ name: 'team-dm', params: { dmId: `${p.team?.id}-${p.member?.id}` } })
  },

  'team-media-library': {
    id: 'team-media-library', title: 'Media Library', component: 'team-media-library', icon: 'fa-solid fa-image',
    desktopKey: p => `team-media-${p.team?.id}`,
    desktopTabId: p => `team-media-${p.team?.id}`,
    desktopParams: p => ({ team: p.team }),
    route: p => ({ name: 'team-media-library', params: { teamId: p.team?.id } })
  },

  // ── Vibe ──────────────────────────────────────────────────────────────────
  'vibe-coding': {
    id: 'vibe-coding', title: 'Vibe Coding', component: 'vibe-coding', icon: 'fa-solid fa-wand-magic-sparkles',
    route: () => ({ name: 'vibe-coding' })
  }
}

export function isKnownApp(appKey) {
  return !!APPS[appKey]
}

// Whether an app may be open in more than one place at a time (several panels /
// instances). Apps opt in with `multiInstance: true` (see the note above) and
// derive each instance's identity from `desktopKey`/`desktopTabId`/`desktopParams`
// — e.g. one Task Manager per board. Accepts an app key, a registry id or a full
// app object, and matches per-instance keys such as "tasks-My board" through
// their component.
export function isMultiInstance(appOrKey) {
  if (!appOrKey) return false
  const def = typeof appOrKey === 'string'
    ? (APPS[appOrKey] || Object.values(APPS).find(app => app.component === appOrKey))
    : (APPS[appOrKey.id] || Object.values(APPS).find(app => app.component === appOrKey.component))
  return !!def?.multiInstance
}

export default APPS
