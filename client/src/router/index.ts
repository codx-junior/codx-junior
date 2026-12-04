import { createRouter, createWebHistory } from 'vue-router'
import { $storex } from '../store'
import { API } from '@/api/api'
import Navigate from './navigate'

// ─────────────────────────────────────────────────────────────────────────────
// LAZY ROUTE COMPONENTS
// Each screen is its own chunk: navigating fetches only what the route needs
// instead of evaluating the whole application on first paint.
// ─────────────────────────────────────────────────────────────────────────────
const AppRouteView = () => import('@/views/AppRouteView.vue')
const QuickChatView = () => import('@/views/QuickChatView.vue')
const ChatsView = () => import('@/views/ChatsView.vue')
const WorkspaceView = () => import('@/views/WorkspaceView.vue')
const MessengerView = () => import('@/views/MessengerView.vue')
const ChannelView = () => import('@/views/ChannelView.vue')
const MeetView = () => import('@/views/MeetView.vue')
const MeetSummaryView = () => import('@/views/MeetSummaryView.vue')
const BoardManagementView = () => import('@/views/BoardManagementView.vue')
const TeamView = () => import('@/views/TeamView.vue')
const CompanyView = () => import('@/views/CompanyView.vue')
const LegacyRedirectView = () => import('@/views/LegacyRedirectView.vue')
const MetricsDashboard = () => import('@/components/analytics/MetricsDashboard.vue')
const Desktop = () => import('@/components/desktop/Desktop.vue')
const KanbanBoardView = () => import('@/components/kanban/board/KanbanBoardView.vue')
const BrowsersSessionManager = () => import('@/components/browsers/BrowsersSessionManager.vue')
const ProfileEditorView = () => import('@/views/ProfileEditorView.vue')
const HarnessModeView = () => import('@/views/HarnessModeView.vue')

// ─────────────────────────────────────────────────────────────────────────────
// COMPANY-FIRST URL MODEL
//
//   /                                    → /<default-company-slug>
//   /<companySlug>                       → company home
//   /<companySlug>/<section>             → company section
//   /<companySlug>/workspace/<project>…  → advanced (project) view
//
// The company is the root. Legacy project URLs are resolved by the guard and
// redirected to the canonical company/workspace path.
// ─────────────────────────────────────────────────────────────────────────────
const WELCOME_APP = 'home'

const COMPANY_SECTIONS = [
  'home',
  'work',
  'tickets',
  'team',
  'projects',
  'files',
  'business',
  'activity',
  'security',
  'settings',
  'meet',
  'coworking',
  'calendar'
]

const COMPANY_SECTION_RE = COMPANY_SECTIONS.join('|')

// Mobile metadata helper (same convention as before).
function mobile(title: string, tab = 'more', extra: Record<string, any> = {}) {
  return { mobile: { title, tab, ...extra } }
}

// Project-scoped screens. Each path below is relative to the project root and
// is mounted under /:companySlug/workspace/:projectName.
const PROJECT_ROUTES = [
  {
    path: '',
    name: 'home',
    component: AppRouteView,
    meta: { app: WELCOME_APP, ...mobile('Home', 'home', { hideTopBar: true }) }
  },
  {
    path: '/chats',
    name: 'chats',
    component: ChatsView,
    // The legacy chat list is no longer a tab (Harness replaced it): it is a
    // nested screen reached from the launcher.
    meta: { ...mobile('Chats', 'more', { hideTopBar: true }) }
  },
  {
    path: '/new-chat',
    name: 'new-chat',
    component: QuickChatView,
    meta: { ...mobile('New chat', 'harness') }
  },
  {
    path: '/chats/:chatId/:chatName',
    name: 'chat',
    component: QuickChatView,
    meta: { ...mobile('Chat', 'harness', { hideTopBar: true, hideTabs: true }) }
  },
  {
    path: '/chats/:chatId/:chatName/workspace/:workspaceId/:workspaceName',
    name: 'chat-workspace',
    component: QuickChatView,
    meta: { ...mobile('Chat', 'harness', { hideTopBar: true, hideTabs: true }) }
  },
  { path: '/meet', name: 'meet', component: MeetView, meta: { feature: 'meetings' } },
  {
    path: '/meet/:meetId',
    name: 'meet-session',
    component: MeetView,
    meta: { feature: 'meetings', ...mobile('Meeting', 'more', { hideTabs: true }) }
  },
  {
    path: '/meet/:meetId/summary',
    name: 'meet-summary',
    component: MeetSummaryView,
    meta: { feature: 'meetings', ...mobile('Meeting summary', 'more', { hideTabs: true }) }
  },
  { path: '/workspaces', name: 'workspaces', component: WorkspaceView, meta: { feature: 'workspaces' } },
  {
    path: '/workspaces/:workspaceId/:workspaceName',
    name: 'workspace',
    component: WorkspaceView,
    meta: { feature: 'workspaces', ...mobile('Workspace', 'more', { hideTabs: true }) }
  },
  { path: '/browsers', name: 'browsers', component: BrowsersSessionManager, meta: { feature: 'workspace-shell' } },
  {
    path: '/browsers/:sessionId/:sessionName',
    name: 'browser-session',
    component: BrowsersSessionManager,
    meta: { feature: 'workspace-shell', ...mobile('Computer', 'desktop', { hideTabs: true }) }
  },
  { path: '/computers', name: 'computers', component: BrowsersSessionManager, meta: { feature: 'workspace-shell' } },
  {
    path: '/computers/:sessionId/:sessionName',
    name: 'computer-session',
    component: BrowsersSessionManager,
    meta: { feature: 'workspace-shell', ...mobile('Computer', 'desktop', { hideTabs: true }) }
  },
  // ONE coworking session as an independent view (single/mobile mode). Rendered
  // by the `coworking-session` app: the internal session view only, without the
  // coworking manager wrapper and without its chat pane.
  {
    path: '/coworking/:sessionId/:sessionName?',
    name: 'coworking-session',
    component: AppRouteView,
    meta: { app: 'coworking-session', feature: 'workspace-shell', ...mobile('Coworking', 'desktop', { hideTabs: true }) }
  },
  {
    path: '/board-management',
    name: 'board-management',
    component: BoardManagementView,
    meta: { ...mobile('Board management', 'tasks') }
  },
  {
    path: '/tasks',
    name: 'tasks',
    component: AppRouteView,
    meta: { app: 'task-list', ...mobile('Tasks', 'tasks', { hideTopBar: true }) }
  },
  {
    path: '/planning',
    name: 'planning',
    component: AppRouteView,
    meta: { app: 'planning', ...mobile('Planning', 'tasks', { hideTopBar: true }) }
  },
  {
    path: '/work-overview',
    name: 'work-overview',
    component: AppRouteView,
    meta: { app: 'work-overview', ...mobile('Work overview', 'tasks', { hideTopBar: true }) }
  },
  {
    path: '/kanban/:board?/:boardName?',
    name: 'kanban',
    component: KanbanBoardView,
    meta: { ...mobile('Board', 'tasks', { hideTopBar: true }) }
  },
  {
    path: '/messenger',
    name: 'messenger',
    component: MessengerView,
    meta: { ...mobile('Messenger', 'more', { hideTopBar: true, hideTabs: true }) }
  },
  {
    path: '/team/:teamId?',
    name: 'team',
    component: TeamView,
    meta: { feature: 'profiles' }
  },
  {
    path: '/profiles/:name/edit',
    name: 'profile-edit',
    component: ProfileEditorView,
    meta: { ...mobile('Edit profile', 'more', { hideTabs: true }) }
  },

  // ── Generic app routes ────────────────────────────────────────────────
  { path: '/vibe-coding', name: 'vibe-coding', component: AppRouteView, meta: { app: 'vibe-coding' } },
  { path: '/wiki', name: 'wiki', component: AppRouteView, meta: { app: 'wiki', feature: 'workspace-shell' } },
  {
    path: '/channel',
    name: 'channel',
    component: ChannelView,
    meta: { feature: 'channel-creator', ...mobile('Channel', 'more', { hideTopBar: true, hideTabs: true }) }
  },
  { path: '/docs', name: 'docs', component: AppRouteView, meta: { app: 'docs', feature: 'wiki' } },
  { path: '/calendar', name: 'calendar', component: AppRouteView, meta: { app: 'calendar', feature: 'calendar', ...mobile('Calendar', 'more') } },
  // Harness mode: the DSH-like session workspace. It is a NORMAL app route:
  // it opens as a dockview panel on desktop (like the Git or File Explorer
  // views) and renders inside the regular shell here — it never takes over the
  // window. The read-only diagnostics app stays at /harness.
  {
    path: '/harness-mode',
    name: 'harness-mode',
    component: HarnessModeView,
    // Mobile: the harness IS the chat tab, so it is a tab root — the tab bar
    // stays (no `hideTabs`) and the screen owns the top bar on a phone
    // (`hideTopBar`), which keeps one bar instead of three stacked ones.
    meta: { ...mobile('Harness', 'harness', { hideTopBar: true }) }
  },
  { path: '/harness', name: 'harness', component: AppRouteView, meta: { app: 'harness', ...mobile('Harness', 'more') } },
  // The voice assistant as its own screen: the desktop tab/panel of the
  // assistant (config/apps.js → 'assistant'). Phones never route here — they
  // keep the full-screen overlay of the voice call.
  { path: '/assistant', name: 'assistant', component: AppRouteView, meta: { app: 'assistant' } },
  { path: '/ciso', name: 'ciso', component: AppRouteView, meta: { app: 'ciso', feature: 'company-security', ...mobile('CISO', 'more') } },
  { path: '/qa', name: 'qa', component: AppRouteView, meta: { app: 'qa', feature: 'qa', ...mobile('QA', 'more') } },
  { path: '/knowledge', name: 'knowledge', component: AppRouteView, meta: { app: 'knowledge' } },
  { path: '/knowledge-settings', name: 'knowledge-settings', component: AppRouteView, meta: { app: 'knowledge_settings' } },
  { path: '/projects', name: 'projects', component: AppRouteView, meta: { app: 'projects' } },
  { path: '/settings', name: 'settings', component: AppRouteView, meta: { app: 'settings' } },
  { path: '/global-settings', name: 'global-settings', component: AppRouteView, meta: { app: 'global-settings' } },
  { path: '/account', name: 'account', component: AppRouteView, meta: { app: 'account' } },
  { path: '/file-explorer', name: 'file-explorer', component: AppRouteView, meta: { app: 'file-explorer' } },
  { path: '/file-viewer/:filePath(.*)*', name: 'file-viewer', component: AppRouteView, meta: { app: 'file-viewer', ...mobile('File', 'more', { hideTabs: true }) } },
  { path: '/logs', name: 'log-viewer', component: AppRouteView, meta: { app: 'log-viewer', feature: 'logs' } },
  { path: '/chat-logs', name: 'chat-logs', component: AppRouteView, meta: { app: 'chat-logs', feature: 'analytics' } },
  { path: '/decision-model-logs', name: 'decision-model-logs', component: AppRouteView, meta: { app: 'decision-model-logs', feature: 'analytics' } },
  { path: '/metrics', name: 'metrics', component: AppRouteView, meta: { app: 'metrics', feature: 'analytics' } },
  {
    path: '/management-dashboard',
    redirect: (to: any) => ({
      name: 'tasks',
      params: { companySlug: to.params.companySlug, projectName: to.params.projectName }
    })
  },
  { path: '/api-monitoring', name: 'api-monitoring', component: AppRouteView, meta: { app: 'api-monitoring', feature: 'logs' } },
  { path: '/infra', name: 'infra', component: AppRouteView, meta: { app: 'infra', feature: 'infra' } },
  { path: '/git-view', name: 'git-view', component: AppRouteView, meta: { app: 'git-view' } },
  { path: '/team-channel/:channelId', name: 'team-channel', component: AppRouteView, meta: { app: 'team-channel', feature: 'teams', ...mobile('Channel', 'more', { hideTabs: true }) } },
  { path: '/team-dm/:dmId', name: 'team-dm', component: AppRouteView, meta: { app: 'team-dm', feature: 'teams', ...mobile('Direct message', 'more', { hideTabs: true }) } },
  { path: '/team-media-library/:teamId', name: 'team-media-library', component: AppRouteView, meta: { app: 'team-media-library', feature: 'teams' } },
  {
    path: '/desktop/:pathMatch(.*)*',
    name: 'codx-junior-split',
    component: Desktop,
    meta: { ...mobile('Desktop', 'more', { hideTopBar: true, hideTabs: true }) }
  },
  { path: '/analytics', name: 'analytics', component: MetricsDashboard, meta: { feature: 'analytics' } },
  {
    // The company screens are RE-HOMED on the project: teams, missions, the
    // portfolio and the spaces are the project's own content
    // (``<project>/.codx/company``), so they open inside the project shell.
    // ``/<project>/workspace/company/<section>``; the legacy
    // ``/<project>/teams`` and ``/<project>/missions`` URLs redirect here.
    path: '/company/:section?',
    name: 'project-company',
    component: CompanyView,
    meta: { ...mobile('Teams', 'more', { hideTopBar: true }) }
  }
]

// The PROJECT is the root of a workspace URL:
//   /<projectName>/workspace/<screen>
// so the first path segment always identifies the project being worked on.
// The company-prefixed form (/<companySlug>/workspace/<projectName>/<screen>)
// stays available as an alias for links and bookmarks created before.
const ADVANCED_ROUTES = PROJECT_ROUTES.map(route => ({
  ...route,
  path: `/:projectName/workspace${route.path}`,
  alias: `/:companySlug/workspace/:projectName${route.path}`
}))

// Return the RAW active project/company segments. vue-router encodes params
// when it builds the URL, so pre-encoding would double-encode names.
function activeProjectSegment() {
  return $storex.projects.activeProject?.project_name || ''
}

// ─────────────────────────────────────────────────────────────────────────────
// LEGACY REDIRECTS
//
// A legacy project URL is /<projectName>/<tail>. The guard resolves the project
// to a company and redirects to /<companySlug>/workspace/<projectName>/<tail>.
// ─────────────────────────────────────────────────────────────────────────────
/**
 * The project a reference names: a project name or a project id.
 *
 * Matched case-insensitively and exactly: a project is never resolved by
 * prefix, so `codx-junior` can never be reached from `codx-junior-it`.
 */
function findProject(reference: string) {
  const wanted = String(reference || '').toLowerCase()
  if (!wanted) return null
  return ($storex.projects.allProjects || []).find((item: any) =>
    String(item.project_name || '').toLowerCase() === wanted ||
    String(item.project_id || '').toLowerCase() === wanted
  ) || null
}

/**
 * Load the context of the active project.
 *
 * The PROJECT is the root of the product, so its context (the project plus the
 * projects it owns) is what tells the router which projects are reachable.
 * There is no company round-trip: a project that owns linked projects already
 * behaves like a company did.
 */
async function ensureWorkspaceContext() {
  try {
    return await $storex.workspace?.ensureLoaded?.()
  } catch {
    return null
  }
}

/**
 * Projects this workspace may open: the project's isolation scope.
 *
 * While no context is loaded the answer is the active project alone, never the
 * whole catalogue: a missing payload must not widen the scope.
 */
function scopedProjectIds(): string[] {
  const scoped = ($storex.workspace?.visibleProjectIds || []).map((id: any) => String(id))
  if (scoped.length) return scoped
  const active = $storex.projects?.activeProject?.project_id
  return active ? [String(active)] : []
}

/**
 * The workspace landing target.
 *
 * No company slug: the project IS the URL root (`/<projectName>/workspace`).
 * When no project exists yet, `/projects` is the bootstrap screen that lets the
 * user add the first repository.
 */
function workspaceTarget() {
  const allowed = new Set(scopedProjectIds())
  const active = $storex.projects?.activeProject
  const project = active && allowed.has(String(active.project_id))
    ? active
    : $storex.projects?.allProjects?.find((item: any) =>
      allowed.has(String(item.project_id))
    )
  if (!project?.project_name) return null
  return { projectName: project.project_name }
}

function withQuery(path: string, query: Record<string, any>) {
  const params = new URLSearchParams()
  Object.entries(query || {}).forEach(([key, value]) => {
    if (value === undefined || value === null || value === '') return
    if (Array.isArray(value)) value.forEach(item => params.append(key, String(item)))
    else params.set(key, String(value))
  })
  const search = params.toString()
  return search ? `${path}?${search}` : path
}

async function ensureProjectsLoaded() {
  if (($storex.projects.allProjects || []).length) return
  try {
    await $storex.projects.loadAllProjects?.()
  } catch {
    // The screens report their own loading errors.
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// INSTALL-TIME FEATURE PROFILE
//
// The image is the same for every deployment. `core` (the 0.0.1 installer
// default) hides the company OS, so the app starts in the project workspace;
// `all` keeps the company-first product. The profile is read once from
// `/api/features` before the first route resolves.
// ─────────────────────────────────────────────────────────────────────────────
async function ensureFeatureProfile() {
  if (!$storex.api?.user) return
  if ($storex.features?.loaded) return
  try {
    await $storex.features.ensureLoaded?.()
  } catch {
    // The store keeps the legacy company-first product on failure.
  }
}

/** True when the company shell is exposed by this installation. */
function companyModeEnabled() {
  return $storex.features?.companyEnabled !== false
}

function defaultWorkspaceHome(): any {
  const target = workspaceTarget()
  return target
    ? { name: 'home', params: target }
    : { name: 'workspace-projects' }
}

/**
 * Landing route: the PROJECT is the product root.
 *
 * `/` lands on the project workspace, never on a company dashboard. The company
 * shell stays reachable by its slug while its screens are migrated.
 */
function defaultHome(): any {
  return defaultWorkspaceHome()
}

async function resolveLegacy(to: any) {
  if (!$storex.api.user) return true
  // A company document is only needed while its screens are migrated: the
  // landing, the workspace and every project URL resolve from the project.
  await ensureProjectsLoaded()
  await ensureWorkspaceContext()
  const segments = String(to.path || '')
    .split('/')
    .filter(Boolean)
    .map(segment => decodeURIComponent(segment))

  if (!segments.length) return defaultHome()

  // Old /company[/<id>] routes.
  if (segments[0] === 'company') {
    return defaultHome()
  }

  const first = segments[0]

  // The project is the URL root, so it is resolved FIRST: a project named like
  // a company must never fall through to the installation catalogue.
  const project = ($storex.projects.allProjects || []).find(item =>
    item.project_name === first || item.project_id === first
  )
  if (!project) {
    // A company slug is the only legacy entry point that remains: it is read
    // from the catalogue ONLY when no project matches the first segment.
    await $storex.company.ensureLoaded().catch(() => {})
    const company = $storex.company.companies.find(item => item.slug === first)
    if (company) {
      return companyModeEnabled()
        ? withQuery(`/${company.slug}`, to.query)
        : defaultHome()
    }
    return defaultHome()
  }

  if (!project?.project_name) return defaultHome()

  try {
    if ($storex.projects.activeProject?.project_id !== project.project_id) {
      await $storex.projects.activeProjectChanged(project)
    }
  } catch {
    // The redirect is still useful; project loading reports its own error.
  }

  let tail = segments.slice(1).join('/')
  if (tail.startsWith('management-dashboard')) tail = 'tasks'
  // The company screens are re-homed on the project: `/<project>/teams`,
  // `/<project>/missions`, `/<project>/portfolio` and `/<project>/company`
  // are sections of the project's own content, not a top-level entity.
  if (COMPANY_SECTIONS.includes(tail.split('/')[0])) {
    tail = `company/${tail}`
  } else if (tail === 'company') {
    tail = 'company'
  }
  // The project is the URL root: /<projectName>/workspace[/<tail>].
  const path = `/${encodeURIComponent(project.project_name)}/workspace${
    tail ? `/${tail}` : ''
  }`
  return withQuery(path, to.query)
}

// ─────────────────────────────────────────────────────────────────────────────
// ROUTES
// ─────────────────────────────────────────────────────────────────────────────
const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      // Root landing. The guard replaces it with the project workspace; a fresh
      // installation without a project lands on `/projects`, the bootstrap
      // screen that lets the user add the first repository. The PROJECT is the
      // root of the product, so the company shell is never the entry point.
      path: '/',
      name: 'root',
      component: AppRouteView,
      meta: { app: 'projects', ...mobile('Projects', 'more') }
    },
    { path: '/company', redirect: () => defaultHome() },
    { path: '/solopreneur/:pathMatch(.*)*', redirect: () => defaultHome() },
    {
      path: '/channel',
      redirect: () => {
        const projectName = activeProjectSegment()
        return projectName
          ? { name: 'channel', params: { projectName } }
          : defaultHome()
      }
    },
    {
      // Harness mode without the project prefix (a shared link / bookmark):
      // resolve the active project and continue to the canonical
      // `/<project>/workspace/harness-mode` route.
      path: '/harness-mode',
      name: 'harness-mode-boot',
      redirect: () => {
        const projectName = activeProjectSegment()
        return projectName
          ? { name: 'harness-mode', params: { projectName } }
          : defaultHome()
      }
    },
    {
      // Workspace bootstrap. In workspace mode a fresh installation has no
      // project yet, so the project-scoped routes cannot render. This static
      // route lists the discovered projects and opens the New Project dialog;
      // the guard sends a user with a project straight to its home instead.
      // In company mode the guard redirects it to the company home.
      path: '/projects',
      name: 'workspace-projects',
      component: AppRouteView,
      meta: { app: 'projects', ...mobile('Projects', 'more') }
    },

    {
      // Company shell and sections: /<slug> and /<slug>/<section>.
      path: `/:companySlug/:section(${COMPANY_SECTION_RE})?`,
      name: 'company-home',
      component: CompanyView,
      meta: { ...mobile('Company', 'more', { hideTopBar: true }), company: true }
    },

    ...ADVANCED_ROUTES,

    {
      // Legacy / unknown URL: the guard redirects to the canonical path.
      path: '/:pathMatch(.*)*',
      name: 'legacy',
      component: LegacyRedirectView
    }
  ]
})

// ─────────────────────────────────────────────────────────────────────────────
// BASE-PATH ENFORCEMENT
// Any navigation by *name* to an advanced route gets the active company slug
// and project name injected. Company shell routes are not injected.
// ─────────────────────────────────────────────────────────────────────────────
let scopedRouteNames = new Set<string>()

function refreshScopedRouteNames() {
  scopedRouteNames = new Set(
    router.getRoutes()
      .filter(route => typeof route.name === 'string' && route.path.includes(':projectName'))
      .map(route => route.name as string)
  )
}

function withContext(location: any): any {
  if (!location || typeof location === 'string') return location
  const loc = { ...location }
  if (scopedRouteNames.has(loc.name)) {
    const params = { ...(loc.params || {}) }
    if (!params.projectName) params.projectName = activeProjectSegment()
    loc.params = params
  }
  return loc
}

refreshScopedRouteNames()

const _push = router.push.bind(router)
const _replace = router.replace.bind(router)
;(router as any).push = (to: any) => _push(withContext(to))
;(router as any).replace = (to: any) => _replace(withContext(to))

router.$navigation = Navigate({ $router: router, $storex })
router.$navigation.$storex = $storex
router.$navigation.init()

router.beforeEach(async (to, _from) => {
  if (to.path.startsWith('/auth')) return true
  if ($storex.api.user) await ensureFeatureProfile()
  if (to.path.startsWith('/solopreneur')) return defaultHome()
  if (to.name === 'legacy') return resolveLegacy(to)
  if (!$storex.api.user) return true

  // Install-time feature gate: a hidden surface is not reachable by URL either.
  // `isActive` fails open when the profile could not be loaded.
  const requiredFeature = (to.meta as any)?.feature
  if (requiredFeature && $storex.features?.isActive?.(requiredFeature) === false) {
    return defaultHome()
  }

  if (to.name === 'root') {
    await ensureProjectsLoaded()
    await ensureWorkspaceContext()
    const home = defaultHome()
    // No project yet (fresh bootstrap): let the projects screen render instead
    // of redirecting to "/" in a loop.
    return home?.name === 'workspace-projects' ? true : home
  }

  // Workspace mode (0.0.1 default): the company shell is hidden. Send company
  // URLs to the project workspace, and send the company-first `/projects`
  // bootstrap back to the company home when the company shell is enabled.
  if (to.name === 'workspace-projects') {
    // A user who already has a project does not need the bootstrap screen: the
    // project workspace is the product root. Without a project it stays, so a
    // fresh install can add its first repository.
    await ensureProjectsLoaded()
    await ensureWorkspaceContext()
    const target = workspaceTarget()
    return target ? { name: 'home', params: target } : true
  }
  // A company slug is a deprecated entry point and a project name IS the URL
  // root, so both share one rule: if the first segment names a project, open
  // its workspace. Only a real company slug renders the company shell.
  if (to.name === 'company-home') {
    await ensureProjectsLoaded()
    const slug = decodeURIComponent(String(to.params.companySlug || ''))
    const project = findProject(slug)
    if (project) {
      return withQuery(`/${encodeURIComponent(project.project_name)}/workspace`, to.query)
    }
    // The install-time feature profile can hide the company shell: a company
    // URL must then land on the project workspace instead of rendering it.
    if (!companyModeEnabled()) return defaultHome()
    await $storex.company.ensureLoaded().catch(() => {})
    const company = $storex.company.companies.find(item => item.slug === slug)
    if (!company) return defaultHome()
    if ($storex.company.activeId !== company.id) {
      await $storex.company.select(company.id, { skipList: true })
    }
    return true
  }

  // Project-first URL (/<projectName>/workspace...): the project IS the URL
  // root. No company is resolved — the project context is the scope.
  if (to.params.projectName) {
    await ensureProjectsLoaded()
    const projectName = decodeURIComponent(String(to.params.projectName))
    const project = findProject(projectName)
    if (!project) return resolveLegacy(to)
    if ($storex.projects.activeProject?.project_id !== project.project_id) {
      try {
        await $storex.projects.activeProjectChanged(project)
      } catch {
        // The screen reports its own loading error.
      }
    }
    await ensureWorkspaceContext()
    // The re-homed company screens edit the PROJECT's own document: binding
    // here keeps every company component reading project-scoped content and
    // never the installation-wide catalogue.
    if (to.name === 'project-company') {
      await $storex
        .company.bindToProject({ projectId: project.project_id })
        .catch(() => null)
    }
    const allowed = scopedProjectIds()
    if (allowed.length && !allowed.includes(String(project.project_id))) {
      $storex.ui?.addNotification?.({
        text: `Project "${projectName}" is outside this project's scope`,
        type: 'error'
      })
      return defaultHome()
    }
  }

  return true
})

// The dockview desktop is not a mobile screen; keep the existing fallback.
router.beforeEach((to) => {
  if ($storex.ui.isMobile && to.name === 'codx-junior-split') {
    const companySlug = activeCompanySlug()
    const projectName = activeProjectSegment()
    return companySlug && projectName
      ? { name: 'home', params: { companySlug, projectName }, replace: true }
      : defaultHome()
  }
  return true
})

router.beforeEach((to, from) => {
  return router.$navigation.onRouteChanged({ from, to })
})

$storex.$router = router
$storex.$navigation = router.$navigation

export default router
