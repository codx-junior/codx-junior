<script setup>
import MenubarItem from './MenubarItem.vue'
import SettingsMenu from './SettingsMenu.vue'
import DevMenu from './DevMenu.vue'
</script>

<template>
  <!-- Search -->
  <div class="p-3 border-b border-base-content/10">
    <label class="input input-sm input-bordered flex items-center gap-2 bg-base-100/60">
      <i class="fa-solid fa-magnifying-glass opacity-50"></i>
      <input
        v-model="search"
        type="text"
        class="grow bg-transparent"
        placeholder="Search apps & commands"
      />
      <button v-if="search" class="btn btn-ghost btn-xs" @click="search = ''">
        <i class="fa-solid fa-xmark"></i>
      </button>
    </label>
  </div>

  <!-- Apps grid: ONLY the app results scroll. Keeping this block bounded is
       what stops the Settings section below from being clipped. -->
  <div
    class="p-2 grid grid-cols-2 gap-1 text-sm"
    :class="mobile ? '' : 'overflow-y-auto max-h-[300px]'"
  >
    <MenubarItem
      v-for="item in filteredItems"
      :key="item.action"
      class="rounded-lg"
      @click="run(item)"
    >
      <i :class="item.icon" class="w-5 text-center"></i>
      <span class="min-w-0 flex-1 truncate">{{ item.label }}</span>
      <span
        v-if="item.action === 'desktop'"
        class="ml-auto inline-flex h-4 w-7 shrink-0 items-center rounded-full p-0.5 transition-colors"
        :class="isDesktopMode ? 'bg-primary' : 'bg-base-content/20'"
        aria-hidden="true"
      >
        <span
          class="h-3 w-3 rounded-full bg-base-100 shadow-sm transition-transform"
          :class="isDesktopMode ? 'translate-x-3' : 'translate-x-0'"
        ></span>
      </span>
    </MenubarItem>

    <div v-if="!filteredItems.length" class="col-span-2 px-3 py-2 text-xs opacity-50">
      No results
    </div>
  </div>

  <!-- Dev mode: a submenu with the reload actions. Only on a dev instance
       (CODX_JUNIOR_DEV=1) and only for an admin. Hidden while searching, like
       the settings below. -->
  <DevMenu v-if="!search" />

  <!-- Settings: always visible, below the scrolling app grid. Hidden while
       searching so the results stay focused. Workspaces were removed from the
       product UI (deprecated feature). -->
  <div v-if="!search" class="border-t border-base-content/10 px-2 py-2">
    <div class="px-3 pt-1 pb-1 text-[11px] font-bold uppercase tracking-wide opacity-50">
      Settings
    </div>
    <SettingsMenu />
  </div>
</template>

<script>
import { isFeatureEnabled } from '@/config/features'

export default {
  props: {
    // Mobile layout: drop the internal max-height/scroll so the whole
    // WindowsMenu sheet scrolls as a single unit instead of nested areas.
    mobile: { type: Boolean, default: false }
  },
  emits: ['close'],
  data() {
    return {
      search: '',
      items: [
        { label: 'Home', icon: 'fa-solid fa-home', action: 'home' },
        // New chat opens the full-screen harness workspace on a FRESH composer
        // (`new-chat` clears the last visited session); Harness resumes it.
        { label: 'New chat', icon: 'fa-solid fa-plus', action: 'new-chat' },
        { label: 'Desktop', icon: 'fa-solid fa-table-columns', action: 'desktop' },
        { label: 'Company', icon: 'fa-solid fa-building-columns', action: 'company', company: true },
        { label: 'Company settings', icon: 'fa-solid fa-building-user', action: 'company-settings', company: true },
        { label: 'Projects', icon: 'fa-solid fa-cubes', action: 'projects', feature: 'projects' },
        { label: 'New project', icon: 'fa-solid fa-plus', action: 'new-project' },
        { label: 'Wiki', icon: 'fa-solid fa-graduation-cap', action: 'wiki', feature: 'workspace-shell' },
        { label: 'Harness', icon: 'fa-solid fa-bolt', action: 'harness-mode' },
        { label: 'Messenger', icon: 'fa-regular fa-comment-dots', action: 'messenger', feature: 'teams' },
        { label: 'CISO', icon: 'fa-solid fa-shield-halved', action: 'ciso', feature: 'company-security' },
        // Displayed as "Repository": the app key/route stay `git-view`.
        { label: 'Repository', icon: 'fa-solid fa-code-branch', action: 'git-view', feature: 'git-review' },
        { label: 'Board', icon: 'fa-brands fa-trello', action: 'tasks', feature: 'kanban' },
        { label: 'Work overview', icon: 'fa-solid fa-chart-column', action: 'work-overview', feature: 'kanban' },
        { label: 'Team', icon: 'fa-solid fa-people-group', action: 'team', feature: 'profiles' },
        { label: 'Coworking', icon: 'fa-regular fa-window-maximize', action: 'coworking' },
        { label: 'Meet', icon: 'fa-solid fa-video', action: 'meet', feature: 'meetings' },
        { label: 'File explorer', icon: 'fa-regular fa-folder-open', action: 'file-explorer', feature: 'file-explorer' },
        { label: 'Computer sessions', icon: 'fa-solid fa-desktop', action: 'browser-sessions', feature: 'browser-use' },
        { label: 'Analytics', icon: 'fa-solid fa-chart-area', action: 'analytics', feature: 'analytics' },
        // Docker infrastructure (containers, stacks, images, volumes,
        // networks, events) — see config/apps.js → infra.
        { label: 'Infrastructure', icon: 'fa-solid fa-server', action: 'infra', feature: 'infra' }
      ]
    }
  },
  computed: {
    isProjectAdmin() {
      return this.$users.isProjectAdmin
    },
    isDesktopMode() {
      return this.$storex.$router?.$navigation?.isDesktopMode === true
    },
    filteredItems() {
      const term = this.search.trim().toLowerCase()
      return this.items
        .filter(item => !item.admin || this.isProjectAdmin)
        .filter(item => !item.company || this.$storex.features?.companyEnabled !== false)
        .filter(item => !item.feature || isFeatureEnabled(this.$storex.features, item.feature))
        .filter(item => !term || item.label.toLowerCase().includes(term))
    }
  },
  methods: {
    toggleDesktop() {
      const navigation = this.$storex.$router?.$navigation
      if (!navigation?.apps) return
      if (this.isDesktopMode) navigation.apps.openHome()
      else navigation.apps.openDesktop()
    },
    run(item) {
      const companyLocation = (section = '') => {
        const company = this.$storex.company?.activeCompany || this.$storex.company?.defaultCompany
        return {
          name: 'company-home',
          params: {
            ...(company?.slug ? { companySlug: company.slug } : {}),
            ...(section ? { section } : {})
          }
        }
      }
      const actions = {
        home: () => this.$ui.openApp('home'),
        desktop: () => this.toggleDesktop(),
        'harness-mode': () => this.$ui.openApp('harness-mode'),
        'new-chat': () => {
          // "New chat" means a new task: forget the session the workspace was
          // showing so the harness view renders the composer.
          this.$storex.harness?.startNewSession()
          this.$ui.openApp('harness-mode')
        },
        company: () => this.$storex.$router.push(companyLocation()).catch(() => {}),
        'company-settings': () => this.$storex.$router.push(companyLocation('settings')).catch(() => {}),
        projects: () => this.$ui.openApp('projects'),
        'new-project': () => this.$ui.showNewProject(true),
        wiki: () => this.$ui.setActiveTab('wiki'),
        messenger: () => this.$storex.$router.push({ name: 'messenger' }).catch(() => {}),
        ciso: () => this.$ui.openApp('ciso'),
        'git-view': () => this.$ui.openApp('git-view'),
        tasks: () => this.$ui.setActiveTab('tasks'),
        planning: () => this.$ui.openPlanning(),
        'work-overview': () => this.$ui.openWorkOverview(),
        team: () => this.$ui.setActiveTab('team'),
        coworking: () => this.$ui.openApp('browser-sessions'),
        meet: () => this.$ui.openMeet(),
        'file-explorer': () => this.$ui.setActiveTab('file-explorer'),
        'browser-sessions': () => this.$ui.setActiveTab('browser-sessions'),
        analytics: () => this.$ui.setActiveTab('analytics'),
        infra: () => this.$ui.openInfra()
      }
      actions[item.action]?.()
      this.$emit('close')
    }
  }
}
</script>
