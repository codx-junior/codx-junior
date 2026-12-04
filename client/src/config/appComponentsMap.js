// Shared app-to-component mapping for desktop views
//
// Every app screen is code-split: `AppRouteView` resolves the component from
// this map at render time, and importing all of them eagerly put the entire
// application (plus the monaco / syntax-highlighting graph behind it) into the
// entry chunk.
import { defineAsyncComponent } from 'vue'

// Small desktop shell helpers stay eager: they are cheap and rendered with the
// first paint of the desktop layout.
import ViewProperties from '../components/main-menu/ViewProperties.vue'
import EmptyStateWelcome from '../components/desktop/EmptyStateWelcome.vue'
import Tab from '../components/desktop/Tab.vue'
import { deferUntilActive } from './panelActivation.js'

// A lazily loaded app is a hashed chunk. Right after a redeploy the browser can
// still ask for the FINAL chunk name of the previous build, which no longer
// exists on the server (the tab then failed forever, because
// `defineAsyncComponent` caches the rejected import for the whole session).
// Retrying the dynamic import heals that transient failure without a reload.
const lazy = (loader) => defineAsyncComponent({
  loader,
  delay: 200,
  timeout: 60000,
  onError(error, retry, fail, attempts) {
    // `attempts` is the number of load attempts so far. Retry twice, then let
    // the error bubble to the desktop panel error handler.
    if (attempts <= 2) {
      retry()
    } else {
      fail()
    }
  }
})

// Component registration map
export const APP_COMPONENTS_MAP = {
  'window': lazy(() => import('../components/desktop/Window.vue')),
  'app-window': lazy(() => import('../components/windowManager/AppWindow.vue')),
  'workspace': lazy(() => import('../components/windowManager/AppWindow.vue')),
  'browser-sessions': lazy(() => import('../components/browsers/BrowsersSessionManager.vue')),
  'browser-viewer': lazy(() => import('../components/browsers/BrowserViewer.vue')),
  // ONE coworking session as its own view/tab (internal view only, no manager
  // wrapper, no chat pane). Opened by the Coworking menu dropdown.
  'coworking-session': lazy(() => import('../components/browsers/CoworkingSessionView.vue')),
  // Application-log explorer (Loki/Graylog style): server-side query, paging,
  // histogram and facets plus a virtualized list. The legacy raw viewer
  // (`components/LogViewer.vue`) stays on disk — the `metrics` app still renders
  // it (components/metrics/MetricsViewer.vue) — but the Logs app now opens the
  // explorer instead.
  'log-viewer': lazy(() => import('../components/logs/explorer/LogExplorer.vue')),
  'knowledge': lazy(() => import('../views/KnowledgeView.vue')),
  'knowledge_settings': lazy(() => import('../views/KnowledgeSettings.vue')),
  'team': lazy(() => import('../views/TeamView.vue')),
  'home': lazy(() => import('../views/HomeView.vue')),
  // The voice assistant as its own desktop tab/panel (config/apps.js →
  // 'assistant'): the SAME panel as the docked/floating surfaces, embedded in
  // the work area.
  'assistant': lazy(() => import('../components/voice/VoiceAssistantTab.vue')),
  'settings': lazy(() => import('../views/ProjectSettings.vue')),
  'wiki': lazy(() => import('../views/WikiView.vue')),
  'docs': lazy(() => import('../views/DocsView.vue')),
  'global-settings': lazy(() => import('../views/GlobalSettings.vue')),
  'tasks': lazy(() => import('../components/kanban/board/KanbanBoardView.vue')),
  // Planning cockpit: roadmap + pace prediction + early alarms of the active
  // project (see config/apps.js → planning).
  'planning': lazy(() => import('../components/kanban/board/PlanningView.vue')),
  // Work overview: the recap of the last X days + the hand-over to Planning
  // (see config/apps.js → work-overview).
  'work-overview': lazy(() => import('../components/kanban/board/WorkOverviewView.vue')),
  // Cross-project task table (see views/GlobalTasksView.vue).
  'global-tasks': lazy(() => import('../views/GlobalTasksView.vue')),
  'board-management': lazy(() => import('../views/BoardManagementView.vue')),
  'calendar': lazy(() => import('../views/CalendarView.vue')),
  'harness': lazy(() => import('../views/HarnessView.vue')),
  'harness-mode': lazy(() => import('../views/HarnessModeView.vue')),
  'ciso': lazy(() => import('../views/CisoView.vue')),
  'qa': lazy(() => import('../views/QaView.vue')),
  'metrics': lazy(() => import('../components/metrics/MetricsViewer.vue')),
  'account': lazy(() => import('../components/security/AccountSettings.vue')),
  'file-explorer': lazy(() => import('../components/filebrowser/FileExplorerPanel.vue')),
  'file-viewer': lazy(() => import('../components/filebrowser/FileViewer.vue')),
  'git-view': lazy(() => import('../components/repo/GitView.vue')),
  'messenger': lazy(() => import('../views/MessengerView.vue')),
  'meet': lazy(() => import('../views/MeetView.vue')),
  'meet-summary': lazy(() => import('../views/MeetSummaryView.vue')),
  'projects': lazy(() => import('../views/ProjectsView.vue')),
  'chat': lazy(() => import('../views/ChatView.vue')),
  'analytics': lazy(() => import('../components/analytics/MetricsDashboard.vue')),
  'api-monitoring': lazy(() => import('../views/api-monitoring/ApiMonitoringView.vue')),
  'chat-logs': lazy(() => import('../components/logs/LogsAnalyzerDashboard.vue')),
  'decision-model-logs': lazy(() => import('../components/DecisionModelLogs.vue')),
  'team-channel': lazy(() => import('../components/teams/TeamChannel.vue')),
  'team-dm': lazy(() => import('../components/teams/TeamDM.vue')),
  'team-media-library': lazy(() => import('../components/teams/TeamMediaLibrary.vue')),
  'vibe-coding': lazy(() => import('../views/VibeCodingView.vue')),
  'workspaces': lazy(() => import('../components/workspaces/WorkspacesManager.vue')),
  'infra': lazy(() => import('../views/infra/InfraView.vue')),
}

// Additional components not mapped to apps
export const ADDITIONAL_COMPONENTS = {
  ViewProperties,
  EmptyStateWelcome,
  tabComponent: Tab
}

// Combined map for Vue component registration
export const ALL_COMPONENTS = {
  ...APP_COMPONENTS_MAP,
  ...ADDITIONAL_COMPONENTS
}

// Map registered by the DESKTOP panels (Desktop.vue).
//
// Dockview creates the content component of a panel as soon as the panel exists
// and the desktop adds panels with `renderer: 'always'`, so registering the raw
// map mounted EVERY restored tab on reload: each screen ran its `onMounted`
// (fetches, sockets, timers) although the user only looks at the active tab of
// a group. Every app component is therefore wrapped in `deferUntilActive`,
// which mounts the real screen the first time its tab becomes active and keeps
// it mounted afterwards. Tab / header components stay eager: they are tiny and
// painted with the first paint of a group.
export const DESKTOP_PANEL_COMPONENTS = {
  ...Object.fromEntries(
    Object.entries(APP_COMPONENTS_MAP).map(([key, component]) => [
      key,
      deferUntilActive(component)
    ])
  ),
  ...ADDITIONAL_COMPONENTS
}

export default APP_COMPONENTS_MAP
