<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch, watchEffect } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { $storex } from '@/store'
import { API } from '@/api/api'
import Login from './components/user/Login.vue'
import WorkspaceWizard from './components/setup/WorkspaceWizard.vue'
import SetupAssistantLauncher from './components/setup/SetupAssistantLauncher.vue'
import SandboxWizard from './components/setup/SandboxWizard.vue'
import Toast from './components/Toast.vue'
import DesktopSidebar from './components/layout/DesktopSidebar.vue'
import NewProject from './components/project/NewProject.vue'
import MobileShell from './components/mobile/MobileShell.vue'
import NewTaskDialog from './components/kanban/NewTaskDialog.vue'
import BoardQuickChat from './components/kanban/board/BoardQuickChat.vue'
import NewMeetingModal from './components/meet/NewMeetingModal.vue'
import IncomingMeetInvitation from './components/meet/IncomingMeetInvitation.vue'
import VoiceCallOverlay from './components/voice/VoiceCallOverlay.vue'
import FileViewerModal from './components/filebrowser/FileViewerModal.vue'
import BootScreen from './components/boot/BootScreen.vue'
import { bootHoldDelay } from './components/boot/bootHold.js'

const route = useRoute()
const router = useRouter()

// Legacy codx-junior assistant chat modal (still used by board/task screens to
// create a scheduled chat). The left-bar "New chat" now opens harness mode
// instead; this modal remains for the task-creation flow.
const ASSISTANT_CHAT_COLUMNS = [{ title: 'tasks', value: 'tasks' }]
function onAssistantChatCreated(chat) {
  $storex.ui.showNewAssistantChat(false)
  if (chat?.id) $storex.ui.openApp({ appKey: 'chat', payload: { chat } })
}

const uiReady = computed(() => $storex.ui.uiReady)

// The boot screen is a designed moment, not a flash: a warm start can have the
// store ready in 40 ms, and dropping the scene that fast reads as a glitch. It
// is gated by the LATER of two things — the store being ready, and the floor
// measured from page load (`./components/boot/bootHold.js`).
const bootStartedAt = Date.now()
const bootHoldDone = ref(false)
let bootHoldTimer = null
const bootHoldLeft = bootHoldDelay(bootStartedAt)
if (bootHoldLeft <= 0) bootHoldDone.value = true
else bootHoldTimer = setTimeout(() => { bootHoldDone.value = true }, bootHoldLeft)

/** The product shell may paint: the store is ready AND the splash had its time. */
const shellReady = computed(() => uiReady.value && bootHoldDone.value)

const isLogin = computed(() => !$storex.users.user)
// Install-time feature profile. 0.0.1 installs default to `core`: the company
// shell (and this wizard) is hidden and the app starts in the project workspace.
const companyEnabled = computed(() => $storex.features?.companyEnabled !== false)

// ── Setup assistant surfaces ───────────────────────────────────────────────
// The setup/settings assistant is a CONFIGURATION guide: it belongs to the
// settings screens only (project settings, global settings, account/user
// settings, knowledge settings). It used to float over every workspace screen,
// where it looked like a global chat and answered things it cannot do. The app
// key rendered by AppRouteView is in `route.meta.app` (kept in sync with
// config/apps.js); the names cover the same screens on nested project routes.
const SETTINGS_SURFACE_APPS = new Set([
  'settings',
  'global-settings',
  'account',
  'knowledge-settings',
  'wiki-settings'
])
const isSettingsSurface = computed(() => {
  const appKey = String(route.meta?.app || '').replace(/_/g, '-')
  const routeName = String(route.name || '')
  return SETTINGS_SURFACE_APPS.has(appKey) || SETTINGS_SURFACE_APPS.has(routeName)
})

// ── First-run gate ─────────────────────────────────────────────────────────
// The PROJECT is the root of the product, so the only hard requirement is a
// project. A company is optional content: it is never read here and never
// blocks the shell, which is what lets a project-rooted installation unlock
// without being asked for a company name. Until the installation has a project
// every route (including a deep link opened directly) is replaced by the
// workspace wizard; the state comes from the server, so a reload cannot bypass
// it.
const onboardingChecked = ref(false)
const workspaceSetupRequired = ref(false)
let setupCheck = null

/**
 * Read the installation setup state.
 *
 * @returns {Promise<void>}
 */
function checkSetup() {
  if (isLogin.value) return Promise.resolve()
  if (setupCheck) return setupCheck
  // While the state is being read the shell stays hidden instead of flashing
  // the product.
  onboardingChecked.value = false
  setupCheck = (async () => {
    try {
      // A fresh install starts in the workspace wizard instead of an empty
      // project list; the setup assistant stays available afterwards.
      const projects = await API.projects.list(false)
      workspaceSetupRequired.value = !(Array.isArray(projects) && projects.length > 0)
    } catch (ex) {
      // Fail toward the guided flow: the wizard can retry and explain.
      workspaceSetupRequired.value = true
    } finally {
      onboardingChecked.value = true
      setupCheck = null
    }
  })()
  return setupCheck
}

/** Workspace setup finished: unlock the project shell. */
function onWorkspaceSetupDone() {
  workspaceSetupRequired.value = false
  onboardingChecked.value = true
}


watch(isLogin, value => {
  if (value) {
    onboardingChecked.value = false
    workspaceSetupRequired.value = false
    return
  }
  checkSetup()
}, { immediate: true })
const isMobile = computed(() => $storex.ui.isMobile)
// The router resolves / and legacy URLs; this watcher covers the login
// transition (before the feature/company stores were allowed to load) and keeps
// a logged-in user on the right landing: the company home for `all` installs,
// or the project workspace for the 0.0.1 `core` profile. Both `root` and the
// company shell are full screen.
const isCompanyRoute = computed(() => route.name === 'company-home')
const isFullScreenRoute = computed(() => isCompanyRoute.value || route.meta?.fullScreen === true)

/**
 * Landing target in workspace mode: the first/active project of the default
 * company, or the `/projects` bootstrap while the installation has no project.
 */
function workspaceTarget() {
  const all = $storex.workspace?.projectsInScope?.length
    ? $storex.workspace.projectsInScope
    : $storex.projects?.allProjects || []
  const active = $storex.projects?.activeProject
  const project = (active && all.some(
    item => String(item.project_id) === String(active.project_id)
  ))
    ? active
    : all[0]
  if (!project?.project_name) return null
  return { projectName: project.project_name }
}

async function enterDefaultHome() {
  if (isLogin.value) return
  await $storex.features?.ensureLoaded?.().catch(() => {})
  await $storex.workspace?.ensureLoaded?.().catch(() => {})
  if (route.name === 'legacy') {
    // Re-run the guard now that the user is known, so a legacy project URL
    // resolves to its workspace home instead of being dropped.
    router.replace({
      path: route.path,
      query: route.query,
      hash: route.hash,
      force: true
    }).catch(() => {})
    return
  }
  // The PROJECT is the product root: `/` and `/projects` always land in the
  // project workspace. Only a legacy `company-home` URL is re-resolved here.
  if (!companyEnabled.value && route.name === 'company-home') {
    const target = workspaceTarget()
    router.replace(
      target
        ? { name: 'home', params: target }
        : { name: 'workspace-projects' }
    ).catch(() => {})
    return
  }
  if (route.name !== 'root') return
  const target = workspaceTarget()
  router.replace(
    target
      ? { name: 'home', params: target }
      : { name: 'workspace-projects' }
  ).catch(() => {})
}

watch(
  [isLogin, () => $storex.company.loaded, () => $storex.features?.loaded],
  () => enterDefaultHome(),
  { immediate: true }
)

function openAccountSettings() {
  $storex.ui.openApp({ appKey: 'account' })
}

// Teleported surfaces (the mobile launcher, action sheets, Reka poppers) live
// outside the themed wrapper. DaisyUI resolves `data-theme` from the document
// root, so mirror the active theme there — otherwise every overlay renders in
// the default light theme.
watchEffect(() => {
  const theme = $storex.ui.theme || 'codx-junior-dark'
  document.documentElement.setAttribute('data-theme', theme)
  // Resolve the scheme from the registered daisyUI theme instead of guessing
  // from the theme name: custom themes (codx-junior-dark) are dark too.
  const scheme = getComputedStyle(document.documentElement).colorScheme || ''
  const dark = scheme.includes('dark')
  document.documentElement.style.colorScheme = dark ? 'dark' : 'light'
  document.querySelector('meta[name="theme-color"]')
    ?.setAttribute('content', dark ? '#1f2937' : '#f3f4f6')
})

onBeforeUnmount(() => {
  clearTimeout(bootHoldTimer)
})

onMounted(() => {
  // The launcher must never survive a reload.
  if (isMobile.value) $storex.ui.closeMobileMenu()
  enterDefaultHome()
})
</script>

<template>
  <div
    v-if="shellReady"
    class="relative h-full w-full bg-base-100"
    :data-theme="$ui.theme"
  >
    <Login v-if="isLogin" />

    <!-- First-run gate: no product shell before the installation has a project.
         A company is optional content and never gates the workspace. -->
    <div v-else-if="!onboardingChecked" class="grid h-full w-full place-items-center bg-base-100" aria-busy="true">
      <p class="flex items-center gap-2 text-sm text-base-content/60">
        <span class="loading loading-spinner loading-sm"></span>Checking the installation…
      </p>
    </div>

    <template v-else-if="workspaceSetupRequired">
      <div class="h-full w-full bg-base-100">
        <WorkspaceWizard :open="true" mandatory @done="onWorkspaceSetupDone" />
      </div>
    </template>

    <template v-else>
      <!-- Phones and tablets (<= 1024px): one purpose-built app shell. The
           desktop sidebar is not rendered at all — the mobile experience lives
           in components/mobile (top bar, tab bar, launcher). -->
      <MobileShell v-if="isMobile && !isFullScreenRoute" />

      <div v-else-if="isFullScreenRoute" class="h-full w-full">
        <RouterView />
      </div>

      <!-- Desktop / dockview shell -->
      <div v-else class="flex h-full w-full flex-row">
        <DesktopSidebar
          :user-name="$user?.username || 'User'"
          :user-subtitle="'Pro'"
          @settings="openAccountSettings"
        />

        <!-- Voice assistant (desktop). Docked by default: it renders as its own
             column of the left bar, so the work area SHRINKS instead of being
             covered. Undocked it floats over a still usable workspace; in tab
             mode it renders nothing here (the tab owns the panel). -->
        <VoiceCallOverlay />

        <div class="flex min-h-0 min-w-0 grow flex-col">
          <RouterView />
        </div>
      </div>

      <Toast />

      <!-- Meeting invitations are global: a channel or a person can call you
           while you are on another screen, and the call must be one click away. -->
      <IncomingMeetInvitation />

      <!-- Voice conversation mode: global because a call survives navigation
           between chats/panels (and can move the conversation to another chat
           while it keeps running). Phones and full-screen routes keep the
           full-screen overlay they always had; the desktop shell mounts the
           assistant inside the left bar column instead (see above). -->
      <VoiceCallOverlay v-if="isMobile || isFullScreenRoute" />

      <!-- Global "New task" dialog, opened from the single-mode "New" entry
           (see components/kanban/NewTaskDialog.vue). -->
      <NewTaskDialog />

      <!-- New chat (left bar): codx-junior assistant chat in a modal, with the
           task schedule selector (now / non-working hours / concrete instant). -->
      <BoardQuickChat
        v-if="$ui.newAssistantChat"
        board-id="codx-junior"
        board-name="codx-junior"
        :columns="ASSISTANT_CHAT_COLUMNS"
        :default-profiles="['codx-junior']"
        mode="chat"
        schedule-enabled
        @close="$ui.showNewAssistantChat(false)"
        @created="onAssistantChatCreated"
      />

      <!-- Global "New meeting" dialog — opened from the main menu, the channel
           header and the team view; participants are chosen before the call. -->
      <modal v-if="$ui.meetingSetup" close="true" @close="$ui.closeMeetingSetup()">
        <NewMeetingModal />
      </modal>

      <!-- Global "New project" modal — opened from any launcher
           (mobile menu, sidebar AppsSection, WindowsMenu, QuickBar) through the
           ui store flag `newProject`, and from the file explorer with
           `$ui.showNewProject({ path })` so the dialog starts on that folder. -->
      <modal
        v-if="$ui.newProject"
        close="true"
        @close="$ui.showNewProject(false)"
      >
        <!-- Keyed by the requested folder, so a new request re-initialises the
             form (and its prefilled path) instead of reusing the previous one. -->
        <NewProject :key="String($ui.newProject?.path || 'new-project')" />
      </modal>

      <!-- File references in markdown messages (utils/markdownFileLinks.js)
           open here in single mode: the chat/board underneath stays in place.
           Desktop mode opens a `file-viewer` panel instead — the decision is
           made by $ui.openFileViewer. -->
      <FileViewerModal
        v-if="$ui.filePreview"
        :key="$ui.filePreview.filePath"
        :file-path="$ui.filePreview.filePath"
        @close="$ui.closeFileViewer()"
      />

      <!-- Settings screens only: the launcher owns both the button and the
           floating card, and it is mounted while a settings surface is on
           screen (project settings, global settings, account, knowledge).
           Elsewhere it would be a global chat the restricted assistant cannot
           serve (see SETTINGS_SURFACE_APPS above). -->
      <SetupAssistantLauncher v-if="!companyEnabled && isSettingsSurface" />

      <SandboxWizard
        v-if="$ui.sandboxProject"
        :open="true"
        :project="$ui.sandboxProject"
        @close="$ui.closeSandbox()"
        @done="$ui.closeSandbox()"
      />
    </template>
  </div>

  <!-- Boot: the splash owns the screen on every device until the store is
       ready AND `BOOT_MIN_MS` has passed (`components/boot/bootHold.js`). The
       scene is generated markup plus the cached favicon, so it paints with no
       download and nothing to preload. -->
  <BootScreen v-else />
</template>
