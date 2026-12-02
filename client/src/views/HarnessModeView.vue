<script setup>
/**
 * Harness mode: the DSH-like full-screen workspace of a project.
 *
 * Layout: a session sidebar (workspaces + sessions) and either the
 * "Into the Unknown" composer or the selected session transcript. The view is
 * a lens over existing data:
 *
 *   • sessions  → `store/harness.js` (GET /api/harness/sessions[/*])
 *   • messages  → the regular chats store, updated by chat socket events
 *   • profiles / models / projects → the existing project stores
 *
 * Creating a session persists the chat + harness brief on the backend and then
 * starts the turn through the SAME `codx-junior-chat` socket event every chat
 * uses, so streaming, cancellation and crash recovery are shared, not cloned.
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { $storex } from '@/store'
import HarnessModeSidebar from '@/components/harness/mode/HarnessModeSidebar.vue'
import HarnessHome from '@/components/harness/mode/HarnessHome.vue'
import HarnessSessionView from '@/components/harness/mode/HarnessSessionView.vue'
import {
  followUpProfiles,
  modeForProfiles,
  normalizeWorkspace,
  tierProfileName as tierProfileForMode
} from '@/utils/harnessMode.js'

const route = useRoute()
const router = useRouter()

const collapsed = ref(false)
const mobileSessions = ref(false)
const mode = ref('standard')
const selectedProfiles = ref([])
const selectedModel = ref('')
const creating = ref(false)
const busy = ref(false)
// A stop in flight: the session header keeps its spinner without disabling the
// only control it has on a phone.
const stopping = ref(false)
const merging = ref(false)
const mergeResult = ref(null)
const actionError = ref('')
const localProfiles = ref([])
const localModels = ref([])
const homeRef = ref(null)
const sessionRef = ref(null)

// Live updates: the harness service broadcasts `codx-junior-harness-sessions`
// when a session is created, updated (a turn started/finished, a follow-up was
// queued) or archived, so this view loads the list ONCE on mount and follows
// the socket from then on. No interval, no idle requests.
const HARNESS_SESSIONS_EVENT = 'codx-junior-harness-sessions'
let socketSubscribed = false
let socketRetryTimer = null

const isMobile = computed(() => $storex.ui.isMobile)
const project = computed(() => $storex.projects.activeProject)

/**
 * Projects the harness works in besides the active one.
 *
 * The composer selector adds a project here instead of switching the active
 * project: the app keeps running in the active workspace and the chosen project
 * (a child project, typically) becomes a node of the left bar and the project
 * the next ticket runs in.
 */
const workingProjects = computed(() => {
  const byId = $storex.projects?.allProjectsById || {}
  return ($storex.harness.workingProjects || [])
    .map(id => byId[id])
    .filter(item => item?.project_id)
})

// Project the NEXT ticket runs in. Empty means "the active project".
const workingProjectId = ref('')
const composerProject = computed(() => {
  const chosen = workingProjects.value.find(
    item => String(item.project_id) === String(workingProjectId.value)
  )
  return chosen || project.value
})
const projects = computed(() => {
  const all = $storex.projects.allProjects || []
  const visible = $storex.company?.visibleProjectIds
  if (!Array.isArray(visible) || !visible.length) return all
  const allowed = new Set(visible.map(String))
  // Keep the active project reachable even while the company snapshot is
  // loading: hiding the current workspace would make the picker useless.
  return all.filter(item =>
    allowed.has(String(item.project_id)) ||
    item.project_id === project.value?.project_id
  )
})

// ── Branch + workspace selector ────────────────────────────────────────────
// The ticket runs on a branch of the project: an isolated task worktree cut
// from it (`worktree`, default) or the project checkout on it (`current`). The
// composer has NO branch selector, so the ticket is bound to the branch checked
// out in the project (a `?branch=` deep link, or the "+" of a branch node, still
// preselects another one). The choice is persisted by the backend and honoured
// by every follow-up turn.
const branches = ref([])
const currentBranch = ref('')
const selectedBranch = ref('')
// The choice belongs to the project, not to the page: it is stored so the
// toggle survives a reload instead of silently falling back to the default
// while the composer keeps saying something else.
const WORKSPACE_STORAGE_KEY = 'codx-junior:harness-workspace'

function workspaceStorageKey(projectId = '') {
  return `${WORKSPACE_STORAGE_KEY}:${String(projectId || 'default')}`
}

function storedWorkspaceMode(projectId = '') {
  try {
    return normalizeWorkspace(window.localStorage.getItem(workspaceStorageKey(projectId)), '')
  } catch (error) {
    return ''
  }
}

const workspaceMode = ref(normalizeWorkspace(storedWorkspaceMode()))

async function loadBranches() {
  const api = composerProject.value?.$api || $storex.api
  if (!api?.repo?.branches) return
  try {
    const payload = await api.repo.branches()
    const list = (payload?.branches || payload || [])
      .filter(item => typeof item === 'string' || !item?.type || item.type === 'local')
      .map(item => (typeof item === 'string' ? item : item?.name))
      .filter(Boolean)
    branches.value = [...new Set(list)]
    // `/repo/branches` answers `active_branch` (older payloads: a different
    // key). Without it the `current` toggle would fall back to the generic
    // "Current branch" label, so the project store is the last resort.
    currentBranch.value = String(payload?.active_branch || payload?.current_branch || '').trim()
      || currentBranch.value
      || String($storex.projects?.currentBranch || '').trim()
      || branches.value[0]
      || ''
  } catch (error) {
    branches.value = []
    currentBranch.value = currentBranch.value || String($storex.projects?.currentBranch || '').trim()
  }
  // A deep link (`?branch=`) preselects the branch of the ticket.
  const requested = String(route.query.branch || '').trim()
  if (!selectedBranch.value) {
    selectedBranch.value = branches.value.includes(requested)
      ? requested
      : (currentBranch.value || branches.value[0] || '')
  }
}

/** Where the next chat runs: isolated `worktree` or the project `current` branch. */
function selectWorkspaceMode(value) {
  workspaceMode.value = normalizeWorkspace(value)
  try {
    window.localStorage.setItem(workspaceStorageKey(project.value?.project_id), workspaceMode.value)
  } catch (error) {
    // Storage disabled (private mode): the toggle still applies to this page.
  }
}

watch(() => project.value?.project_id, (projectId) => {
  const stored = storedWorkspaceMode(projectId)
  if (stored) workspaceMode.value = stored
  // The working projects belong to the active project: restore its list and
  // drop a composer target that is no longer part of it.
  $storex.harness.restoreWorkingProjects(projectId)
  if (workingProjectId.value && !($storex.harness.workingProjects || []).includes(workingProjectId.value)) {
    workingProjectId.value = ''
  }
  loadBranches()
}, { immediate: true })

// The composer project changed (the user picked a working project): its
// branches are the ones the ticket will be based on.
watch(() => composerProject.value?.project_id, (current, previous) => {
  if (current === previous) return
  loadBranches()
})
const sessions = computed(() => $storex.harness.sessions || [])
const runningCount = computed(() => $storex.harness.runningCount || 0)
const activeSessionId = computed(() => $storex.harness.activeSessionId || '')
const detail = computed(() =>
  activeSessionId.value ? $storex.harness.details?.[activeSessionId.value] || null : null
)
const session = computed(() =>
  activeSessionId.value ? $storex.harness.sessionById(activeSessionId.value) : null
)
const chat = computed(() => {
  if (!activeSessionId.value) return null
  return $storex.chats.chats?.[activeSessionId.value] || detail.value?.chat || null
})
const isLive = computed(() => String(session.value?.phase || '').toLowerCase() === 'running')
// The list entry is the freshest phase/timing source (the detail's `session`
// is a snapshot taken when it was loaded). Comparing both tells when a turn
// started or finished — pushed by the socket — so the detail (diff/files) is
// reloaded at the right moment and never on a timer.
const listedSession = computed(() =>
  sessions.value.find(item => item.session_id === activeSessionId.value) || null
)

watch(
  () => String(listedSession.value?.phase || ''),
  (phase, previous) => {
    if (!activeSessionId.value || !phase || phase === previous) return
    if (String(detail.value?.session?.phase || '').toLowerCase() === phase) return
    $storex.harness.loadSession({ id: activeSessionId.value, silent: true }).catch(() => {})
  }
)
const loadingSessions = computed(() => $storex.harness.loadingSessions)
const loadingSession = computed(() => $storex.harness.loadingSession)
const harnessError = computed(() => $storex.harness.error || '')
const error = computed(() => actionError.value || harnessError.value)

const allProfiles = computed(() => {
  const stored = $storex.profiles?.profiles || []
  return stored.length ? stored : localProfiles.value
})
const models = computed(() => {
  const stored = $storex.projects.ai?.models || []
  return stored.length ? stored : localModels.value
})
const tierProfileName = computed(() => tierProfileForMode(mode.value))
const tierProfiles = computed(() =>
  allProfiles.value.filter(profile => profile.name === tierProfileName.value)
)

watch(
  [tierProfiles, allProfiles],
  () => {
    // Profile catalogues arrive after the first render: seed the tier once they
    // are known. A later tier change goes through `setMode`, which replaces the
    // selection explicitly.
    if (!selectedProfiles.value.length) selectedProfiles.value = [...tierProfiles.value]
  },
  { immediate: true }
)

function setMode(value) {
  mode.value = value === 'deep' ? 'deep' : 'standard'
  const profiles = allProfiles.value.filter(
    profile => profile.name === tierProfileName.value
  )
  if (profiles.length) selectedProfiles.value = [...profiles]
}

/**
 * Reflect the tier a session was created/continued with in the effort control.
 *
 * Only called when the active session changes (never on a poll): a tier the
 * user just picked for the NEXT turn must not be overwritten by the persisted
 * profile list of the previous one.
 */
function syncModeFromSession() {
  const profiles = session.value?.profiles || detail.value?.session?.profiles || []
  if (profiles.length) mode.value = modeForProfiles(profiles)
}

// ── Data loading ────────────────────────────────────────────────────────────

async function ensureProfilesAndModels() {
  const target = project.value
  if (!target?.$api) return
  try {
    if (!($storex.profiles?.profiles || []).length) {
      const loaded = await $storex.profiles.loadProjectProfiles(target)
      if (!loaded?.length) localProfiles.value = await target.$api.profiles.list()
    }
  } catch (ex) {
    console.warn('[HarnessMode] Could not load profiles', ex)
  }
  try {
    if (!($storex.projects.ai?.models || []).length) {
      localModels.value = await target.$api.projects.ai.models.list()
    }
  } catch (ex) {
    console.warn('[HarnessMode] Could not load models', ex)
  }
}

function applyRouteSession() {
  const requested = String(route.query.session || '').trim()
  if (!requested) return
  selectSession(requested, { updateRoute: false })
}

/**
 * "New chat" from any launcher (left bar, sidebar menu, avatar menu, mobile
 * menu) must land on the composer, never on the last visited session.
 *
 * The store already cleared `activeSessionId`, which is what makes an unmounted
 * view render `HarnessHome`; this watcher runs `newSession()` for the view that
 * IS mounted, dropping the `?session=` query as well so a later remount cannot
 * resume the previous session.
 */
watch(
  () => $storex.harness.newSessionRequest,
  (value, previous) => {
    if (!value || value === previous) return
    newSession()
  }
)

function socketManager() {
  return $storex.api?.socket || project.value?.$api?.socket || null
}

/**
 * Apply one harness session socket event to the store.
 *
 * The server ships the changed summary (created/updated) or the ids that left
 * the list (removed), so the cached tree is patched in place; only a coarse
 * `changed` ends in ONE debounced list request.
 */
function onSessionsEvent(data) {
  $storex.harness.onSessionsEvent?.(data)
}

/**
 * Reload the list after a reconnect.
 *
 * Events emitted while the socket was down are lost, so one request is cheaper
 * than a tree that silently stays stale. `SocketManager` keeps one listener
 * per event name and re-attaches them on connect.
 */
function onSocketConnect() {
  $storex.harness.loadSessions?.({ silent: true }).catch(() => {})
}

function subscribeSessionEvents() {
  if (socketSubscribed) return true
  const manager = socketManager()
  if (!manager) return false
  manager.on(HARNESS_SESSIONS_EVENT, onSessionsEvent)
  manager.on('connect', onSocketConnect)
  socketSubscribed = true
  return true
}

function unsubscribeSessionEvents() {
  if (!socketSubscribed) return
  const manager = socketManager()
  if (manager) {
    manager.off(HARNESS_SESSIONS_EVENT)
    manager.off('connect')
  }
  socketSubscribed = false
}

async function refresh({ silent = true } = {}) {
  await $storex.harness.loadSessions({ silent })
  if (!activeSessionId.value) return
  // The detail is expensive (full chat + git diff): refresh it while the
  // session is live, on an explicit request, when it was never loaded, or when
  // the list reports a phase the loaded detail does not know yet (the turn
  // just started/finished, so the branch diff changed).
  const detailPhase = String(detail.value?.session?.phase || '').toLowerCase()
  const listedPhase = String(listedSession.value?.phase || '').toLowerCase()
  const phaseChanged = !!listedPhase && detailPhase !== listedPhase
  if (!detail.value || isLive.value || phaseChanged || !silent) {
    await $storex.harness.loadSession({ id: activeSessionId.value, silent })
  }
}

onMounted(async () => {
  applyRouteSession()
  await ensureProfilesAndModels()
  await $storex.harness.loadSessions()
  if (activeSessionId.value && !detail.value) {
    await $storex.harness.loadSession({ id: activeSessionId.value })
  }
  // The socket singleton may still be connecting: retry briefly until it
  // exists, so the tree follows its events from the first render on.
  if (!subscribeSessionEvents()) {
    let attempts = 0
    socketRetryTimer = setInterval(() => {
      attempts += 1
      if (subscribeSessionEvents() || attempts >= 10) {
        clearInterval(socketRetryTimer)
        socketRetryTimer = null
      }
    }, 1000)
  }
})

onUnmounted(() => {
  if (socketRetryTimer) clearInterval(socketRetryTimer)
  socketRetryTimer = null
  unsubscribeSessionEvents()
})

// ── Navigation ──────────────────────────────────────────────────────────────

/**
 * Mirror the view state in the URL — but ONLY when this view is hosted by its
 * own route (`/harness-mode`).
 *
 * The view is an ordinary app: on desktop it lives in a dockview panel of the
 * ".../desktop" route, so replacing the route there would close the whole
 * workspace. The panel keeps its state in the harness store instead.
 */
function syncRoute(query = {}, params = route.params) {
  if (route.name !== 'harness-mode') return Promise.resolve()
  return router.replace({
    name: 'harness-mode',
    params,
    query
  }).catch(() => {})
}

async function selectSession(sessionId, { updateRoute = true } = {}) {
  if (!sessionId) return
  mobileSessions.value = false
  actionError.value = ''
  $storex.harness.selectSession(sessionId)
  await $storex.harness.loadSession({ id: sessionId })
  syncModeFromSession()
  if (!detail.value && !session.value) {
    // Deleted/unknown session (a stale deep link): go back to the composer
    // instead of rendering an empty transcript forever.
    newSession()
    return
  }
  if (updateRoute) {
    syncRoute({ ...route.query, session: sessionId })
  }
}

function newSession() {
  $storex.harness.selectSession('')
  mobileSessions.value = false
  actionError.value = ''
  syncRoute({})
}

/**
 * "+" of a sidebar node: a new task, bound to the branch of that node.
 *
 * The composer is the same one the header used to open; only the preselected
 * branch changes, so a chat starts from a project node (no branch) or from a
 * branch node (that branch preselected).
 */
function onNewSession(payload = {}) {
  const branch = String(payload?.branch || '').trim()
  const projectId = String(payload?.project_id || '').trim()
  // "+" of a project node runs the ticket in THAT project: the active one
  // clears the composer target, a working one becomes the target.
  if (projectId) {
    workingProjectId.value = projectId === String(project.value?.project_id || '') ? '' : projectId
  }
  if (branch) selectedBranch.value = branch
  newSession()
}
function closeSession() {
  $storex.harness.selectSession('')
  syncRoute({})
}

async function selectProject(target) {
  if (typeof target === 'string') {
    target = $storex.projects.allProjectsById?.[target] || null
  }
  if (!target?.project_id || target.project_id === project.value?.project_id) return
  mobileSessions.value = false
  actionError.value = ''
  // The ACTIVE project never changes here: the chosen project becomes the
  // WORKING project of the next ticket (its own node in the left bar) while the
  // app keeps running around the current workspace.
  const projectId = String(target.project_id || '').trim()
  if (projectId === String(project.value?.project_id || '')) {
    workingProjectId.value = ''
    return
  }
  mobileSessions.value = false
  actionError.value = ''
  $storex.harness.addWorkingProject(projectId)
  workingProjectId.value = projectId
  try {
    await $storex.harness.loadSessions()
    await loadBranches()
  } catch (ex) {
    actionError.value = errorMessage(ex)
  }
}

function openDiagnostics() {
  $storex.ui.openApp('harness')
}

function openSettings() {
  $storex.ui.openApp('settings')
}

function openChat() {
  if (chat.value?.id) $storex.ui.openChat({ ...chat.value, name: session.value?.name || chat.value.name })
}

/**
 * Open the Git view on the Review tab with the session branch compared to the
 * active branch of the project checkout.
 */
function openGit() {
  const branch = detail.value?.workspace?.branch || ''
  $storex.ui.openGitView({
    tab: 'review',
    compareBranch: branch
  })
}

function errorMessage(ex) {
  return ex?.response?.data?.detail || ex?.message || String(ex)
}

// ── Start / continue a session ─────────────────────────────────────────────
// The backend starts every turn (POST /api/harness/sessions[/{id}/prompt])
// through the same `CODXJuniorSession.chat_with_project` the chat socket uses.
// The client only reads the resulting chat via the normal chat events, so a
// closed tab cannot leave a session idle.

function selectedProfileNames() {
  const names = selectedProfiles.value.map(profile => profile.name || profile).filter(Boolean)
  if (!names.length) return [tierProfileName.value]
  if (!names.includes(tierProfileName.value)) names.unshift(tierProfileName.value)
  return names
}

async function submit(payload) {
  // Accepts both the composer payload (`{ text, attachments }`) and a plain
  // string, so the view keeps working with any host that sends only text.
  const text = String((payload && payload.text) || (typeof payload === 'string' ? payload : '') || '').trim()
  const attachments = (payload && payload.attachments) || []
  if ((!text && !attachments.length) || creating.value) return
  creating.value = true
  actionError.value = ''
  try {
    const created = await $storex.harness.createSession({
      prompt: text,
      profiles: selectedProfileNames(),
      model: selectedModel.value || undefined,
      branch: selectedBranch.value || undefined,
      workspace: workspaceMode.value,
      // The ticket runs in the composer project: a working (child) project or
      // the active one. The active project itself is never switched.
      project_id: composerProject.value?.project_id || undefined,
      attachments
    })
    homeRef.value?.clear?.()
    await selectSession(created.session_id)
    if (created.started === false) {
      actionError.value = 'The session was created, but the background turn could not start.'
    }
  } catch (ex) {
    actionError.value = errorMessage(ex)
  } finally {
    creating.value = false
  }
}

async function sendFollowUp({ text, model, attachments = [], profiles } = {}) {
  // A running turn does not block the composer: the API queues the message
  // and processes it when the current turn finishes.
  if ((!text && !attachments.length) || !activeSessionId.value) return
  busy.value = true
  actionError.value = ''
  // The effort selected in the composer/header is sent with the message: the
  // engine resolves the turn's profile from `message.profiles`, so switching
  // Standard/Deep while continuing a session takes effect on this turn.
  const nextProfiles = Array.isArray(profiles) && profiles.length
    ? profiles
    : followUpProfiles(session.value?.profiles || [], mode.value)
  try {
    const updated = await $storex.harness.promptSession({
      id: activeSessionId.value,
      content: text,
      model: model || undefined,
      attachments,
      profiles: nextProfiles
    })
    sessionRef.value?.clearComposer?.()
    if (updated?.started === false) {
      actionError.value = 'The message was saved, but the background turn could not start.'
    }
    await $storex.harness.loadSession({ id: activeSessionId.value, silent: true })
    sessionRef.value?.scrollToBottom?.()
  } catch (ex) {
    actionError.value = errorMessage(ex)
  } finally {
    busy.value = false
  }
}

/** Merge the session worktree: merges the task branch and drops the worktree. */
async function mergeSession() {
  if (!activeSessionId.value || merging.value) return
  merging.value = true
  mergeResult.value = null
  actionError.value = ''
  try {
    const result = await $storex.harness.mergeSession({ id: activeSessionId.value })
    mergeResult.value = result
    if (result?.status && result.status !== 'merged') {
      $storex.ui?.addNotification?.({ text: result.message, type: 'warning' })
    }
    await $storex.harness.loadSession({ id: activeSessionId.value, silent: true })
  } catch (ex) {
    actionError.value = errorMessage(ex)
  } finally {
    merging.value = false
  }
}

async function stopSession() {
  // Stop ALWAYS goes through, even when a follow-up send is in flight: the
  // session may be stuck on a turn nobody is running, and that is exactly the
  // case the button exists for.
  if (!activeSessionId.value || stopping.value) return
  stopping.value = true
  actionError.value = ''
  try {
    // The harness endpoint cancels the turn AND closes the stuck one, so the
    // row stops saying "Working" and the next message starts a fresh turn. A
    // plain chat cancel could not rescue a session with no turn to cancel.
    await $storex.harness.stopSession({ id: activeSessionId.value })
    await $storex.harness.loadSession({ id: activeSessionId.value, silent: true })
    await refresh({ silent: true })
    $storex.ui?.addNotification?.({
      text: 'Task stopped. Send a new message to restart it.',
      type: 'success'
    })
  } catch (ex) {
    actionError.value = errorMessage(ex)
  } finally {
    stopping.value = false
  }
}

watch(
  () => route.query.session,
  (value) => {
    const requested = String(value || '').trim()
    if (requested && requested !== activeSessionId.value) {
      selectSession(requested, { updateRoute: false })
    }
  }
)
</script>

<template>
  <div class="h-full w-full flex overflow-hidden bg-base-300 text-base-content">
    <!-- Desktop sidebar / mobile drawer -->
    <template v-if="!isMobile">
      <HarnessModeSidebar
        :sessions="sessions"
        :active-session-id="activeSessionId"
        :projects="projects"
        :active-project="project"
        :loading="loadingSessions"
        :collapsed="collapsed"
        :running-count="runningCount"
        @select-session="selectSession"
        @new-session="onNewSession"
        @select-project="selectProject"
        @toggle-collapse="collapsed = !collapsed"
        @diagnostics="openDiagnostics"
        @refresh="refresh({ silent: false })"
      />
    </template>
    <template v-else>
      <div
        v-if="mobileSessions"
        class="fixed inset-0 z-40 bg-base-300/60 backdrop-blur-sm"
        @click="mobileSessions = false"
      ></div>
      <div
        v-if="mobileSessions"
        class="fixed left-0 top-0 bottom-0 z-50"
      >
        <HarnessModeSidebar
          :sessions="sessions"
          :active-session-id="activeSessionId"
          :projects="projects"
          :active-project="project"
          :loading="loadingSessions"
          :collapsed="false"
          :running-count="runningCount"
          @select-session="selectSession"
          @new-session="onNewSession"
          @select-project="selectProject"
          @toggle-collapse="mobileSessions = false"
          @diagnostics="openDiagnostics"
          @refresh="refresh({ silent: false })"
        />
      </div>
    </template>

    <!-- Main pane -->
    <main class="flex-1 min-w-0 h-full relative">
      <!-- Mobile top bar. Only the COMPOSER shows it: an open session owns the
           top bar itself (HarnessSessionView), so the two bars never stack and
           the header cannot eat a third of the screen. -->
      <div
        v-if="isMobile && !activeSessionId"
        class="absolute top-0 left-0 right-0 z-20 flex items-center gap-2 px-2 py-1.5 bg-base-200/80 backdrop-blur border-b border-base-content/10"
      >
        <button
          type="button"
          class="btn btn-ghost btn-xs btn-square"
          title="Sessions"
          @click="mobileSessions = true"
        >
          <i class="fa-solid fa-bars"></i>
        </button>
        <span class="text-xs font-semibold truncate">codx-junior HARNESS</span>
        <span v-if="runningCount" class="badge badge-success badge-xs">{{ runningCount }}</span>
        <!-- The composer is on screen here, so this bar only opens the sessions
             drawer: "New" would be a no-op. -->
        <span class="grow"></span>
      </div>

      <!-- Only the composer keeps room for the bar above. -->
      <div class="h-full" :class="isMobile && !activeSessionId && 'pt-9'">
        <HarnessSessionView
          v-if="activeSessionId"
          ref="sessionRef"
          :session="session"
          :detail="detail"
          :chat="chat"
          :loading="loadingSession"
          :busy="busy || stopping"
          :merging="merging"
          :merge-result="mergeResult"
          @merge="mergeSession"
          :error="error"
          :models="models"
          :mode="mode"
          @back="closeSession"
          @open-sessions="mobileSessions = true"
          @open-chat="openChat"
          @open-git="openGit"
          @open-diagnostics="openDiagnostics"
          @open-project="openSettings"
          @stop="stopSession"
          @send="sendFollowUp"
          @refresh="refresh({ silent: false })"
          @update:mode="setMode"
        />
        <HarnessHome
          v-else
          ref="homeRef"
          :project="composerProject"
          :mode="mode"
          :profiles="allProfiles"
          :selected-profiles="selectedProfiles"
          :models="models"
          :selected-model="selectedModel"
          :creating="creating"
          :error="error"
          :branch="selectedBranch"
          :current-branch="currentBranch"
          :workspace-mode="workspaceMode"
          @select-project="selectProject"
          @update:workspace-mode="selectWorkspaceMode"
          @update:mode="setMode"
          @update:profiles="selectedProfiles = $event"
          @update:model="selectedModel = $event"
          @submit="submit"
        />
      </div>
    </main>
  </div>
</template>
