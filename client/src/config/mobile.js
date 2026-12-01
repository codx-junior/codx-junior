// ─────────────────────────────────────────────────────────────────────────────
// MOBILE INFORMATION ARCHITECTURE
//
// One place that describes what the mobile shell offers:
//
//   • MOBILE_TABS      — the persistent bottom tab bar.
//   • MOBILE_APP_GROUPS — the "Everything" launcher inside the More sheet.
//
// The tab bar is deliberately small: Home, Harness, Assistant (voice), Work
// overview and More. Everything else is one tap away from the More sheet, which
// is searchable and grouped the way people think about the product (work,
// people, build, insights, account).
//
// A tab carries either `icon` (a Font Awesome class) or `image` (a file in
// `public/`, rendered as an <img>); the Assistant tab uses the product logo.
//
// The Assistant entry is the only tab without a route: tapping it starts (or
// resumes) the hands-free voice call, so the voice assistant is reachable in
// one tap from every phone screen instead of only from the More sheet.
//
// Harness mode IS the chat on a phone: a harness session is a normal task chat
// and the composer is where a ticket (a task) is created, so the old "Chats"
// list tab and the quick-chat composer are no longer mobile entry points.
//
// Route → tab mapping lives in the router metadata (`meta.mobile.tab`), not
// here, so a route owns how it highlights the bar (see router/index.ts).
// ─────────────────────────────────────────────────────────────────────────────

export const MOBILE_TABS = [
  {
    key: 'home',
    label: 'Home',
    icon: 'fa-solid fa-house',
    route: { name: 'home' }
  },
  {
    // The main chat: sessions = task chats, composer = new task.
    key: 'harness',
    label: 'Harness',
    icon: 'fa-solid fa-bolt',
    route: { name: 'harness-mode' }
  },
  {
    // Voice assistant in the footer: the same entry the More sheet offers, one
    // tap away from every screen. No route on purpose — `action: 'voice'`
    // starts or resumes the call (see MobileTabBar → openVoiceAssistant).
    // The icon is the product logo (`image`), not a glyph: the footer entry has
    // to look like the assistant in the top bar, the More sheet and the call
    // overlay.
    key: 'assistant',
    label: 'Assistant',
    image: '/assistant-icon.png',
    action: 'voice'
  },
  {
    // Same key (the routes highlight this tab with `meta.mobile.tab: 'tasks'`)
    // but the label is Planning: it is the single planning entry point.
    key: 'tasks',
    label: 'Work overview',
    icon: 'fa-solid fa-chart-column',
    route: { name: 'work-overview' }
  },
  {
    key: 'more',
    label: 'More',
    icon: 'fa-solid fa-grip',
    action: 'menu'
  }
]

// Tone classes are written out in full so Tailwind's scanner can see them.
export const MOBILE_TONES = {
  primary: 'bg-primary/15 text-primary',
  secondary: 'bg-secondary/15 text-secondary',
  accent: 'bg-accent/15 text-accent',
  info: 'bg-info/15 text-info',
  success: 'bg-success/15 text-success',
  warning: 'bg-warning/15 text-warning',
  error: 'bg-error/15 text-error'
}

export const MOBILE_APP_GROUPS = [
  {
    id: 'work',
    label: 'Work',
    hint: 'Plan, execute and ship',
    apps: [
      {
        key: 'home',
        title: 'Home',
        description: 'Your command center',
        icon: 'fa-solid fa-house',
        tone: 'primary'
      },
      {
        // One chat surface instead of two: the harness lists the sessions of the
        // project and its composer creates the task, which is what the removed
        // "Chats" list and "New chat" quick composer used to do.
        key: 'harness-mode',
        action: 'new-chat',
        title: 'Harness',
        description: 'The main chat: brief codx-junior and create tasks',
        icon: 'fa-solid fa-bolt',
        tone: 'primary'
      },
      {
        key: 'tasks',
        title: 'Board',
        description: 'Boards, columns and cards',
        icon: 'fa-brands fa-trello',
        tone: 'success'
      },
      {
        key: 'work-overview',
        title: 'Work overview',
        description: 'What the team did in the last days',
        icon: 'fa-solid fa-chart-column',
        tone: 'info'
      },
      {
        // Agenda / Calendar manager — ONE global agenda across every project;
        // the project filter lives inside the screen (decision D1). Opens the
        // "/:projectName/calendar" route (config/apps.js → calendar).
        key: 'calendar',
        title: 'Calendar',
        description: 'Agenda, events and reminders',
        icon: 'fa-regular fa-calendar-days',
        tone: 'warning'
      },
      {
        key: 'company',
        title: 'Company',
        description: 'Teams, people and missions',
        icon: 'fa-solid fa-building-columns',
        tone: 'primary'
      },
      {
        key: 'projects',
        title: 'Projects',
        description: 'Browse every workspace',
        icon: 'fa-solid fa-cubes',
        tone: 'accent'
      }
    ]
  },
  {
    id: 'people',
    label: 'People',
    hint: 'Talk and meet',
    apps: [
      {
        key: 'messenger',
        title: 'Messenger',
        description: 'Channels and direct messages',
        icon: 'fa-regular fa-comments',
        tone: 'info'
      },
      {
        key: 'meet',
        title: 'Meet',
        description: 'Calls and live sessions',
        icon: 'fa-solid fa-video',
        tone: 'error'
      },
      {
        key: 'team',
        title: 'Team',
        description: 'Your people and their work',
        icon: 'fa-solid fa-people-group',
        tone: 'primary'
      }
    ]
  },
  {
    id: 'build',
    label: 'Build',
    hint: 'Code, files and knowledge',
    apps: [
      {
        key: 'file-explorer',
        title: 'Files',
        description: 'Browse the project tree',
        icon: 'fa-solid fa-folder-open',
        tone: 'warning'
      },
      {
        key: 'git-view',
        title: 'Repository',
        description: 'Branches, commits and changes',
        icon: 'fa-solid fa-code-branch',
        tone: 'error'
      },
      {
        key: 'ciso',
        title: 'CISO',
        description: 'Security posture, scans and policy',
        icon: 'fa-solid fa-shield-halved',
        tone: 'error'
      },
      {
        key: 'workspaces',
        title: 'Workspaces',
        description: 'Project apps and environments',
        icon: 'fa-solid fa-server',
        tone: 'info'
      },
      {
        key: 'browser-sessions',
        title: 'Coworking',
        description: 'Sandboxes and shared sessions',
        icon: 'fa-regular fa-compass',
        tone: 'accent'
      },
      {
        key: 'infra',
        title: 'Infrastructure',
        description: 'Containers and services',
        icon: 'fa-solid fa-boxes-stacked',
        tone: 'secondary'
      },
      {
        key: 'wiki',
        title: 'Wiki',
        description: 'Project handbook',
        icon: 'fa-solid fa-graduation-cap',
        tone: 'success'
      },
      {
        key: 'docs',
        title: 'Docs',
        description: 'Long-form documentation',
        icon: 'fa-solid fa-book',
        tone: 'primary'
      },
    ]
  },
  {
    id: 'insights',
    label: 'Insights',
    hint: 'Measure and debug',
    apps: [
      {
        key: 'analytics',
        title: 'Analytics',
        description: 'Delivery and cost trends',
        icon: 'fa-solid fa-chart-area',
        tone: 'success'
      },
      {
        key: 'metrics',
        title: 'Metrics',
        description: 'Project telemetry',
        icon: 'fa-solid fa-gauge-high',
        tone: 'info'
      },
      {
        key: 'api-monitoring',
        title: 'API monitoring',
        description: 'Latency, errors and throughput',
        icon: 'fa-solid fa-heart-pulse',
        tone: 'error'
      },
      {
        key: 'chat-logs',
        title: 'Chat logs',
        description: 'Analyze conversations',
        icon: 'fa-solid fa-magnifying-glass-chart',
        tone: 'warning'
      },
      {
        key: 'decision-model-logs',
        title: 'Decision logs',
        description: 'How the agent decided',
        icon: 'fa-solid fa-code-branch',
        tone: 'secondary'
      },
      {
        key: 'log-viewer',
        title: 'Logs',
        description: 'Raw application output',
        icon: 'fa-solid fa-file-lines',
        tone: 'accent'
      }
    ]
  },
  {
    id: 'account',
    label: 'Account',
    hint: 'Settings and extras',
    apps: [
      {
        key: 'settings',
        title: 'Project settings',
        description: 'This project’s configuration',
        icon: 'fa-solid fa-gear',
        tone: 'info'
      },
      {
        key: 'global-settings',
        title: 'Global settings',
        description: 'Instance-wide configuration',
        icon: 'fa-solid fa-sliders',
        tone: 'secondary'
      },
      {
        key: 'account',
        title: 'My account',
        description: 'Profile, security and wallet',
        icon: 'fa-solid fa-user',
        tone: 'primary'
      },
      {
        key: 'vibe-coding',
        title: 'Vibe coding',
        description: 'Build by describing it',
        icon: 'fa-solid fa-wand-magic-sparkles',
        tone: 'accent'
      },
    ]
  }
]

// Flat lookup used by the launcher search and by tests/quick links.
export const MOBILE_APPS = MOBILE_APP_GROUPS.flatMap(group => group.apps)

// Route title fallbacks. The router sets `meta.mobile.title` for every route;
// this map only covers routes registered elsewhere (or added later) so the
// shell never renders a blank title.
export const MOBILE_ROUTE_TITLES = {
  root: 'codx-junior',
  home: 'Home',
  chats: 'Chats',
  'harness-mode': 'Harness',
  chat: 'Chat',
  'chat-workspace': 'Chat',
  'new-chat': 'New chat',
  tasks: 'Tasks',
  kanban: 'Board',
  calendar: 'Calendar',
  harness: 'Harness',
  ciso: 'CISO',
  messenger: 'Messenger',
  meet: 'Meet',
  'meet-session': 'Meeting',
  'meet-summary': 'Meeting summary',
  'board-management': 'Board management',
  team: 'Team',
  workspaces: 'Workspaces',
  workspace: 'Workspace',
  browsers: 'Computer sessions',
  'browser-session': 'Browser',
  computers: 'Computer sessions',
  'computer-session': 'Computer',
  'file-explorer': 'Files',
  'file-viewer': 'File',
  'git-view': 'Repository',
  wiki: 'Wiki',
  docs: 'Docs',
  knowledge: 'Knowledge',
  'knowledge-settings': 'Knowledge settings',
  projects: 'Projects',
  settings: 'Project settings',
  'global-settings': 'Global settings',
  account: 'Account',
  logs: 'Logs',
  'log-viewer': 'Logs',
  'chat-logs': 'Chat logs',
  'decision-model-logs': 'Decision logs',
  metrics: 'Metrics',
  analytics: 'Analytics',
  'api-monitoring': 'API monitoring',
  infra: 'Infrastructure',
  'team-channel': 'Channel',
  'team-dm': 'Direct message',
  'team-media-library': 'Media library',
  'vibe-coding': 'Vibe coding',
  'codx-junior-split': 'Desktop'
}
