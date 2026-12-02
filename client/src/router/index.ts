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
  { path: '/analytics', name: 'analytics', component: MetricsDashboard, meta: { feature: 'analytics' } }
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

function activeCompanySlug() {
  return $storex.company?.activeSlug || ''
}

// ─────────────────────────────────────────────────────────────────────────────
// LEGACY REDIRECTS
//
// A legacy project URL is /<projectName>/<tail>. The guard resolves the project
// to a company and redirects to /<companySlug>/workspace/<projectName>/<tail>.
// ─────────────────────────────────────────────────────────────────────────────
function defaultCompanyHome() {
  const company = $storex.company?.defaultCompany
  return company?.slug ? `/${company.slug}` : '/'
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

/**
 * The workspace landing target for workspace mode.
 *
 * A workspace URL still needs the company slug (projects belong to the default
 * company even when its UI is hidden) and one project. When no project exists
 * yet, `/projects` is the bootstrap screen that lets the user add the first
 * repository.
 */
function workspaceTarget() {
  const company = $storex.company?.defaultCompany || $storex.company?.activeCompany
  if (!company?.slug) return null
  const all = $storex.projects?.allProjects || []
  const visibleIds = new Set(
    ($storex.company?.visibleProjectIds || []).map((id: any) => String(id))
  )
  const pool = visibleIds.size
    ? all.filter((project: any) => visibleIds.has(String(project.project_id)))
    : all
  const active = $storex.projects?.activeProject
  const project = (active && pool.some(
    (item: any) => String(item.project_id) === String(active.project_id)
  ))
    ? active
    : pool[0]
  if (!project?.project_name) return null
  return {
    companySlug: company.slug,
    projectName: project.project_name
  }
}

function defaultWorkspaceHome(): any {
  const target = workspaceTarget()
  return target
    ? { name: 'home', params: target }
    : { name: 'workspace-projects' }
}

/** Landing route for the current feature profile. */
function defaultHome(): any {
  return companyModeEnabled() ? defaultCompanyHome() : defaultWorkspaceHome()
}

async function resolveLegacy(to: any) {
  if (!$storex.api.user) return true
  await $storex.company.ensureLoaded().catch(() => {})
  await ensureProjectsLoaded()
  const segments = String(to.path || '')
    .split('/')
    .filter(Boolean)
    .map(segment => decodeURIComponent(segment))

  if (!segments.length) return defaultHome()

  // Old /company[/<id>] routes.
  if (segments[0] === 'company') {
    const byId = $storex.company.companies.find(item => item.id === segments[1])
    if (byId && companyModeEnabled()) return withQuery(`/${byId.slug}`, to.query)
    return defaultHome()
  }

  const first = segments[0]
  const company = $storex.company.companies.find(item => item.slug === first)
  if (company) {
    // A company slug with an unknown tail: go to its home rather than 404.
    return companyModeEnabled()
      ? withQuery(`/${company.slug}`, to.query)
      : defaultHome()
  }

  const project = ($storex.projects.allProjects || []).find(item =>
    item.project_name === first || item.project_id === first
  )
  if (!project) return defaultHome()

  let target = null
  try {
    const owners = await API.companies.lookup(project.project_id)
    target = (owners || []).find(item => item.is_default) || (owners || [])[0] || null
  } catch {
    target = null
  }
  target = target || $storex.company.defaultCompany
  // A project-first URL (/<projectName>/workspace) no longer needs a company
  // slug: the guard resolves the company FROM the project. Bailing out here
  // was what sent "/codx-junior-it" back to "/" and asked to pick a project.
  if (!project?.project_name) return defaultHome()

  try {
    if ($storex.projects.activeProject?.project_id !== project.project_id) {
      await $storex.projects.activeProjectChanged(project)
    }
  } catch {
    // The redirect is still useful; project loading reports its own error.
  }

  // /<project>/company is the old company entry point.
  if (segments[1] === 'company') {
    return defaultHome()
  }

  let tail = segments.slice(1).join('/')
  if (tail.startsWith('management-dashboard')) tail = 'tasks'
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
      // Bootstrap home. The guard replaces it with /<default-company-slug> when
      // a company exists; when there is none yet the COMPANY SHELL renders here
      // so codx-junior is company-first from the very first visit: the shell
      // opens the onboarding wizard instead of the old project welcome screen.
      path: '/',
      name: 'root',
      component: CompanyView,
      meta: { ...mobile('Company', 'more', { hideTopBar: true }), company: true }
    },
    { path: '/company', redirect: () => defaultHome() },
    { path: '/solopreneur/:pathMatch(.*)*', redirect: () => defaultHome() },
    {
      path: '/channel',
      redirect: () => {
        const companySlug = activeCompanySlug()
        const projectName = activeProjectSegment()
        return companySlug && projectName
          ? { name: 'channel', params: { companySlug, projectName } }
          : defaultHome()
      }
    },
    {
      // Harness mode without the project prefix (a shared link / bookmark):
      // resolve the active company/project and continue to the canonical
      // `/<company>/workspace/<project>/harness-mode` route.
      path: '/harness-mode',
      name: 'harness-mode-boot',
      redirect: () => {
        const companySlug = activeCompanySlug()
        const projectName = activeProjectSegment()
        return companySlug && projectName
          ? { name: 'harness-mode', params: { companySlug, projectName } }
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
    if (!params.companySlug) params.companySlug = activeCompanySlug()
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
    await $storex.company.ensureLoaded().catch(() => {})
    await ensureProjectsLoaded()
    const home = defaultHome()
    // No company and no project (fresh bootstrap / API unavailable): let the
    // shell render instead of redirecting to "/" in a loop.
    return home === '/' ? true : home
  }

  // Workspace mode (0.0.1 default): the company shell is hidden. Send company
  // URLs to the project workspace, and send the company-first `/projects`
  // bootstrap back to the company home when the company shell is enabled.
  if (to.name === 'workspace-projects') {
    if (companyModeEnabled()) return defaultCompanyHome()
    // 0.0.1 workspace mode: the project list is a real landing screen. Do not
    // bounce a reload to a company workspace route while a project exists —
    // that redirect loop left a fresh install on a blank page.
    return true
  }
  if (to.meta?.company && !companyModeEnabled()) {
    return defaultWorkspaceHome()
  }

  if (to.params.companySlug) {
    await $storex.company.ensureLoaded().catch(() => {})
    const slug = String(to.params.companySlug)
    const company = $storex.company.companies.find(item => item.slug === slug)
    if (!company) return resolveLegacy(to)

    if ($storex.company.activeId !== company.id) {
      await $storex.company.select(company.id, { skipList: true })
    }

    if (to.params.projectName) {
      await ensureProjectsLoaded()
      const projectName = decodeURIComponent(String(to.params.projectName))
      const project = ($storex.projects.allProjects || []).find(item =>
        item.project_name === projectName || item.project_id === projectName
      )
      const visible = new Set(
        ($storex.company.visibleProjectIds || []).map((id: any) => String(id))
      )
      if (!project || !visible.has(String(project.project_id))) {
        $storex.ui?.addNotification?.({
          text: `Project "${projectName}" is not available in this company`,
          type: 'error'
        })
        return companyModeEnabled()
          ? `/${company.slug}`
          : defaultWorkspaceHome()
      }
      if ($storex.projects.activeProject?.project_id !== project.project_id) {
        try {
          await $storex.projects.activeProjectChanged(project)
        } catch {
          // The screen reports its own loading error.
        }
      }
    }
  }

  // Project-first URL (/<projectName>/workspace...): the project IS the URL
  // root, so the company is resolved from the project instead of prefixing it.
  if (!to.params.companySlug && to.params.projectName) {
    await ensureProjectsLoaded()
    const projectName = decodeURIComponent(String(to.params.projectName))
    const project = ($storex.projects.allProjects || []).find(item =>
      item.project_name === projectName || item.project_id === projectName
    )
    if (!project) return resolveLegacy(to)
    await $storex.company.ensureLoaded().catch(() => {})
    const visible = new Set(
      ($storex.company.visibleProjectIds || []).map((id: any) => String(id))
    )
    if (visible.size && !visible.has(String(project.project_id))) {
      $storex.ui?.addNotification?.({
        text: `Project "${projectName}" is not available in this company`,
        type: 'error'
      })
      return defaultHome()
    }
    const companies = $storex.company.companies || []
    const company =
      companies.find((item: any) =>
        item.id === $storex.company.activeId && visible.has(String(project.project_id))
      ) ||
      companies.find((item: any) => item.is_default) ||
      $storex.company.defaultCompany ||
      companies[0]
    if (company && $storex.company.activeId !== company.id) {
      await $storex.company.select(company.id, { skipList: true })
    }
    if ($storex.projects.activeProject?.project_id !== project.project_id) {
      try {
        await $storex.projects.activeProjectChanged(project)
      } catch {
        // The screen reports its own loading error.
      }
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
