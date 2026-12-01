<script setup>
import NavItem from './NavItem.vue'
import AssistantNavItem from './AssistantNavItem.vue'
import CoworkingNavItem from './CoworkingNavItem.vue'
import PinnedProjectsSwitcher from './PinnedProjectsSwitcher.vue';
import { isMultiInstance } from '@/config/apps'
import { isOpenInNewTabEvent, openProjectInNewTab } from '@/utils/projectLinks'
</script>

<template>
  <div class="px-2 py-3 shrink-0 border-b border-base-content/5">
    <!-- There is NO project selector here: the sidebar is the launcher, and
         switching project happens in the Home view, which owns the picker
         (views/HomeView.vue renders the same ProjectDetailt component). The
         pinned quick switcher below stays: it is a fast jump to a favourite,
         not a replacement for the picker. -->

    <!-- Pinned projects quick switcher (icons only while the rail is collapsed) -->
    <PinnedProjectsSwitcher 
      v-if="!isCollapsed"
      @select="onProjectSelected"
    />

    <!-- Single, unfiltered application launcher: every option is always
         visible, whatever the user's workspace mode is. -->
    <div class="flex flex-col gap-1">
      
      <!-- Company is the top-level element of the full product. The 0.0.1
           `core` feature profile hides it (workspace mode): no company shell,
           no company wizard, no company launcher. -->
      <NavItem
        icon="fas fa-home"
        label="Home"
        :is-collapsed="isCollapsed"
        @click="handleNavigateToHome"
      />

      <!-- Assistant: the workspace-level voice entry, like the top-bar mic but
           permanent and visible from every view. It uses the product artwork,
           not a generic FontAwesome icon. -->
      <AssistantNavItem :is-collapsed="isCollapsed" />

      <!-- Home stays alone at the top: it is the entry point of the whole
           product. The rest of the launcher is grouped the way people think
           about the product (work, communication, build). -->
      <div v-if="!isCollapsed" class="mx-2 my-1 border-t border-base-content/10"></div>

      <div v-if="!isCollapsed" class="px-3 pt-2 pb-0.5 text-[10px] font-semibold uppercase tracking-widest text-base-content/30 select-none">
        Work
      </div>

      <NavItem
        v-if="companyEnabled"
        icon="fas fa-building-columns"
        label="Company"
        :is-collapsed="isCollapsed"
        @click="handleNavigateToCompany"
      />

      <NavItem
        icon="fas fa-plus"
        label="New chat"
        :is-collapsed="isCollapsed"
        @click="handleNavigateToNewChat"
      />

      <NavItem
        v-if="appEnabled('team')"
        icon="fas fa-people-group"
        label="Team"
        :is-collapsed="isCollapsed"
        @click="handleNavigateToTeam"
      />

      <!-- Coworking: the label opens the MANAGER; the chevron right after it
           lists the sessions so one can be opened as its own view/tab
           (`coworking-session`, no manager wrapper, no chat pane). -->
      <CoworkingNavItem
        :is-collapsed="isCollapsed"
        @open-manager="handleNavigateToCoworking"
        @open-session="handleOpenCoworkingSession"
      />

      <NavItem
        icon="fas fa-graduation-cap"
        label="Wiki"
        :is-collapsed="isCollapsed"
        @click="handleNavigateToWiki"
      />

      <!-- New company: a company is the top-level element ABOVE projects, so
           creating one lives here, next to its workspace. It opens the company
           shell with the create dialog already requested (`?new=1`) — the
           dialog itself is owned by views/CompanyView.vue, so it is never
           duplicated. Creating a project is a company-level action and lives
           in the company workspace (Projects panel). -->
      <NavItem
        v-if="companyEnabled"
        icon="fas fa-building-circle-arrow-right"
        label="New company"
        :is-collapsed="isCollapsed"
        @click="handleNewCompany"
      />

      <!-- Tasks has no launcher of its own any more: the cross-project table
           is the Follow-up surface of the company Activity view and the board
           canvas opens from a board. The work area STARTS at the Work overview
           (the recap of the last X days), which hands over to Planning and from
           Planning to every board and sprint. -->
      <NavItem
        v-if="appEnabled('work-overview')"
        icon="fas fa-chart-column"
        label="Work overview"
        :is-collapsed="isCollapsed"
        @click="handleNavigateToWorkOverview"
      />

      <!-- Agenda / Calendar manager: ONE global agenda across every project
           (design/06-calendar/01-analysis.md, decision D1) — the projects are
           a FILTER of the view, never a data root. Registered as 'calendar' in
           config/apps.js, so this opens a dockview panel on desktop and the
           "/:projectName/calendar" route in single / mobile mode. -->
      <NavItem
        v-if="appEnabled('calendar')"
        icon="fa-regular fa-calendar-days"
        label="Calendar"
        :is-collapsed="isCollapsed"
        @click="handleNavigateToCalendar"
      />

      <div v-if="!isCollapsed" class="px-3 pt-3 pb-0.5 text-[10px] font-semibold uppercase tracking-widest text-base-content/30 select-none">
        Communication
      </div>

      <NavItem
        v-if="appEnabled('messenger')"
        icon="fa-regular fa-comments"
        label="Messenger"
        :is-collapsed="isCollapsed"
        @click="handleNavigateToMessenger"
      />

      <NavItem
        v-if="appEnabled('meet')"
        icon="fas fa-video"
        label="Meet"
        :is-collapsed="isCollapsed"
        @click="handleNavigateToMeet"
      />

      <!-- Project channel (design/project-channel.md): shipped after 0.0.1.
           The route and the component stay in the codebase; the install feature
           profile decides whether the launcher is visible. -->
      <NavItem
        v-if="appEnabled('channel')"
        icon="fas fa-tower-broadcast"
        label="Channel"
        :is-collapsed="isCollapsed"
        @click="handleNavigateToChannel"
      />

      <div v-if="!isCollapsed" class="px-3 pt-3 pb-0.5 text-[10px] font-semibold uppercase tracking-widest text-base-content/30 select-none">
        Build
      </div>

      <NavItem
        v-if="appEnabled('file-explorer')"
        icon="fas fa-folder-open"
        label="File Explorer"
        :is-collapsed="isCollapsed"
        @click="handleNavigateToFileExplorer"
      />

      <!-- Displayed as "Repository": only the link text changed, the app key,
           the route and GitView.vue keep their Git names. -->
      <NavItem
        v-if="appEnabled('git-view')"
        icon="fas fa-code-branch"
        label="Repository"
        :is-collapsed="isCollapsed"
        @click="handleNavigateToGitView"
      />

      <!-- CISO security view: posture, scans, findings, rules and policy.
           Registered as 'ciso' in config/apps.js, so the single opener uses a
           dockview panel on desktop and "/:projectName/ciso" otherwise. -->
      <NavItem
        v-if="appEnabled('ciso')"
        icon="fas fa-shield-halved"
        label="CISO"
        :is-collapsed="isCollapsed"
        @click="handleNavigateToCiso"
      />

      <!-- QA: status, KPIs, every test, runs and the rules. Registered as
           'qa' in config/apps.js, so it opens a dockview panel on desktop and
           "/:projectName/qa" otherwise. -->
      <NavItem
        v-if="appEnabled('qa')"
        icon="fas fa-vial-circle-check"
        label="QA"
        :is-collapsed="isCollapsed"
        @click="handleNavigateToQa"
      />

      <!-- `/api/infra/*` is admin-only, including the container shell. Hide the
           entry for other roles instead of opening a view that can only 403. -->
      <NavItem
        v-if="$users.isAdmin && appEnabled('infra')"
        icon="fas fa-server"
        label="Infrastructure"
        :is-collapsed="isCollapsed"
        @click="handleNavigateToInfra"
      />

    </div>
  </div>
</template>

<script>
import { isAppEnabled } from '@/config/features'

export default {
  props: {
    isCollapsed: { type: Boolean, default: false },
    moreExpanded: { type: Boolean, default: false }
  },
  emits: ['update:moreExpanded', 'close'],
  mounted() {
    // The launcher and the pinned-projects switcher read the project store. The
    // shell can mount before the first project refresh finishes (deep link /
    // first login), so make sure the catalogue is requested here as well.
    if (!(this.$storex.projects.allProjects || []).length) {
      this.$storex.projects.loadAllProjects?.()
    }
  },
  computed: {
    // True when the active project is in the UI store's pinned list
    isActiveProjectPinned() {
      return this.$storex.ui.isActiveProjectPinned
    },
    // The company launcher only exists in the full product. 0.0.1 `core`
    // installs start in the project workspace with the company OS hidden.
    companyEnabled() {
      return this.$storex.features?.companyEnabled !== false
    },
    // Install-time feature filters (see config/features.js). Fails open while
    // the profile is loading or unavailable.
    appEnabled() {
      return appKey => isAppEnabled(this.$storex.features, appKey)
    }
  },
  methods: {
    // Pinned project (or the Home view picker through its own handler) → switch
    // the ACTIVE PROJECT.
    //
    // The switch is store-driven: `activeProjectChanged` reloads the project's
    // settings, chats, models and boards while the shell (sidebar + desktop
    // layout) stays mounted. Ctrl/Cmd+click (or middle click) is the browser's
    // "open in a new tab" gesture: the project then opens in ANOTHER tab and
    // the current one keeps running untouched (see utils/projectLinks.js).
    async onProjectSelected(project, event) {
      if (!project?.project_id) {
        this.$ui.addNotification({ text: 'Invalid project', type: 'error' })
        return
      }

      // New tab gesture → never touch the current tab, not even when the
      // project is already the active one.
      if (isOpenInNewTabEvent(event)) {
        openProjectInNewTab(project)
        this.$emit('close')
        return
      }

      // Selecting the project that is already active is a no-op, not a reload.
      if (project.project_id === this.$storex.projects.activeProject?.project_id) {
        this.$emit('close')
        return
      }

      // Single mode: land on the new project's home BEFORE activating it.
      // `activeProjectChanged` only swaps the project segment of the current
      // URL, so switching while a chat / workspace / browser-session / file id
      // is in the route would leave an id that belongs to the previous
      // project. Desktop mode is the exception: the dockview watches the
      // active project and restores that project's own layout, so the desktop
      // stays mounted and keeps its panels.
      const desktopMode = this.$storex.$router?.$navigation?.isDesktopMode
      if (!desktopMode && this.$route?.name !== 'home') {
        await this.$router.push({ name: 'home' }).catch(() => {})
      }

      try {
        await this.$storex.projects.activeProjectChanged(project)
        this.$emit('close')
      } catch (error) {
        console.error('[AppsSection] cannot switch project', error)
        this.$ui.addNotification({ text: 'Could not switch project', type: 'error' })
      }
    },
    // Single entry point for opening an app from this menu.
    // On desktop a multi-instance app (declared in config/apps.js) opens a NEW
    // tab each time so several instances can coexist — e.g. the Task Manager,
    // where each tab is a board. Every other case keeps the original behaviour:
    // setActiveTab focuses/creates the single desktop panel, or switches to the
    // app's own route in single/mobile mode.
    openApp(appKey) {
      if (this.$ui.isDesktopMode && isMultiInstance(appKey)) {
        // newInstance tells showApp to skip its per-key de-duplication and
        // create a brand-new panel (see store/ui.js → showApp).
        this.$ui.openApp({ appKey, payload: { newInstance: true } })
      } else {
        this.$ui.setActiveTab(appKey)
      }
      this.$emit('close')
    },
    // Pin/unpin the currently active project. Pins live in the UI store and are
    // persisted in localStorage (uiState), then surfaced by PinnedProjectsSwitcher.
    togglePinCurrentProject() {
      const project = this.$storex.projects.activeProject
      if (!project?.project_id) {
        this.$ui.addNotification({ text: 'No active project to pin', type: 'warning' })
        return
      }
      this.$ui.togglePinProject(project.project_id)
      this.$ui.addNotification({
        text: this.isActiveProjectPinned
          ? `Pinned ${project.project_name}`
          : `Unpinned ${project.project_name}`
      })
    },
    // New company: opens the company shell asking it to show its "Create
    // company" dialog (query flag `new`). It is a router push — the company
    // shell is a full screen, not a project panel.
    handleNewCompany() {
      if (!this.companyEnabled) return
      const company = this.$storex.company?.activeCompany || this.$storex.company?.defaultCompany
      const router = this.$storex.$router
      if (company?.slug) {
        router.push({
          name: 'company-home',
          params: { companySlug: company.slug },
          query: { new: '1' }
        }).catch(() => {})
      } else {
        router.push('/').catch(() => {})
      }
      this.$emit('close')
    },
    handleNavigateToNewChat() {
      // New chat IS harness mode in the 0.0.1 workspace: the full-screen
      // session workspace (brief → agent run → delivery), not the old modal.
      // It must go through the SAME unified opener as Git, Files or Coworking
      // (dockview panel on desktop, "/:projectName/harness-mode" otherwise).
      // Calling the opener directly — instead of the local setActiveTab helper —
      // is what makes the link work in both modes.
      // `startNewSession` clears the last visited session first: the entry means
      // "new chat", so the workspace must open on the composer, not on the
      // transcript the user was reading before.
      this.$storex.harness?.startNewSession()
      this.$storex.ui.openApp('harness-mode')
      this.$emit('close')
    },

    // Home is the new project start page (HomeView), not the old dashboard.
    handleNavigateToHome() {
      this.openApp('home')
    },
    // Coworking is the shared co-working/browser-session surface. It is an APP,
    // not a company section: it must behave exactly like Git, Files or Home.
    //
    // It used to short-circuit to `company-home` with `section: 'coworking'`
    // whenever the company feature was on, so the entry ALWAYS landed on the
    // company workplace — in desktop mode it did not open a tab and in
    // workspace single mode it did not open the app view. Routing it through
    // the unified opener is what makes it a dockview TAB on desktop and the
    // app VIEW (`/:companySlug/workspace/:projectName/browsers`, or
    // `/:projectName/browsers` in the legacy shell) in single mode.
    // The company workplace still reaches the same surface through its own
    // CoWorking section (views/CompanyView.vue).
    handleNavigateToCoworking() {
      this.openApp('browser-sessions')
    },
    // Opens ONE coworking session as an independent view/tab (the
    // `coworking-session` app). It does NOT go through the local openApp()
    // helper: that one wraps the payload with its own flags, while here the
    // session id IS the payload (one desktop panel per session, and the
    // "/:projectName/coworking/:sessionId" route in single/mobile mode).
    handleOpenCoworkingSession(session) {
      if (!session?.id) return
      this.$ui.openApp({
        appKey: 'coworking-session',
        payload: {
          sessionId: session.id,
          name: session.name,
          sessionName: session.slug || session.name
        }
      })
      this.$emit('close')
    },
    handleNavigateToTasks() {
      this.openApp('task-list')
    },
    // Board canvas (kept for callers that need to open a board directly).
    handleNavigateToKanban() {
      this.openApp('tasks')
    },
    handleNavigateToWorkOverview() {
      this.openApp('work-overview')
    },
    handleNavigateToPlanning() {
      this.openApp('planning')
    },
    // Opens the global agenda (calendar manager). It is registered as
    // 'calendar' in config/apps.js, so the unified opener shows a dockview
    // panel on desktop and navigates to "/:projectName/calendar" in
    // single / mobile mode (see views/CalendarView.vue).
    handleNavigateToCalendar() {
      this.openApp('calendar')
    },
    // Opens the CISO security view for the active project (same app registry
    // entry as the menu / route: desktop panel or single-mode route).
    handleNavigateToCiso() {
      this.openApp('ciso')
    },
    // Opens the QA view for the active project (same app registry entry as
    // the menu / route: desktop panel or single-mode route).
    handleNavigateToQa() {
      this.openApp('qa')
    },
    handleNavigateToCompany() {
      // Company is the root shell, never a project panel. Hidden in workspace
      // mode, where the router keeps every company URL in the project shell.
      if (!this.companyEnabled) return
      const company = this.$storex.company?.activeCompany || this.$storex.company?.defaultCompany
      if (company?.slug) {
        this.$storex.$router.push({
          name: 'company-home',
          params: { companySlug: company.slug }
        }).catch(() => {})
      }
      this.$emit('close')
    },
    handleNavigateToMessenger() {
      this.openApp('messenger')
    },
    handleNavigateToMeet() {
      this.openApp('meet')
    },
    // Open the Team screen via the UI store opener, which routes through the
    // unified openApp() (dockview panel on desktop / route in single mode).
    handleNavigateToTeam() {
      this.$storex.ui.openTeams()
      this.$emit('close')
    },
    handleNavigateToFileExplorer() {
      this.openApp('file-explorer')
    },
    // Opens the co-browsing session manager so the user can create, inspect,
    // open, restart or delete the Chromium sessions shared with the AI.
    handleNavigateToBrowserSessions() {
      this.openApp('browser-sessions')
    },
    handleNavigateToGitView() {
      this.openApp('git-view')
    },
    // Docker infrastructure (containers, compose stacks, images, volumes,
    // networks, daemon events). Uses the same unified opener as the other
    // entries: a dockview panel on desktop, "/:projectName/infra" in
    // single / mobile mode (see config/apps.js → infra).
    // NOTE: `/api/infra/*` is admin-only on the backend; gate this NavItem with
    // v-if="$users.isProjectAdmin" once the role is enforced server-side.
    handleNavigateToInfra() {
      this.openApp('infra')
    },
    // Opens the project channel. It is a full screen (with its own tab bar),
    // so it is reached by ROUTE rather than through openApp(): the channel is
    // not a dockview panel yet. The router injects the active project prefix
    // because the route path contains ":projectName" (see router/index.ts).
    handleNavigateToChannel() {
      this.$router.push({ name: 'channel' }).catch(() => {})
      this.$emit('close')
    },
    // Kept for the screens that still open the wiki directly: the 'wiki' app
    // is registered in config/apps.js and "/:projectName/wiki" still resolves,
    // so the old documentation entry point is never broken.
    handleNavigateToWiki() {
      this.openApp('wiki')
    },
    toggleCollapse() {
      this.$emit('toggle-collapse')
    }
  }
}
</script>
