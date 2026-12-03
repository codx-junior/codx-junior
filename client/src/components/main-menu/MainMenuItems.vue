<script setup>
import MenubarItem from './MenubarItem.vue'
import SettingsMenu from './SettingsMenu.vue'
import DevMenu from './DevMenu.vue'
import LogsMenu from './LogsMenu.vue'
import CoworkingMenu from './CoworkingMenu.vue'
import MenuDivider from './MenuDivider.vue'
import { $storex } from '@/store'
import { isAppEnabled, isFeatureEnabled } from '@/config/features'

// The main menu is the one launcher that ALWAYS contains everything that the
// installation exposes, in both product shells. Entries whose install feature
// is inactive (0.0.1 core) are filtered out instead of leading to a dead
// screen. See config/features.js for the app → feature map.
// The company screens are RE-HOMED on the project: teams, missions and the
// portfolio are the project's own content (`<project>/.codx/company`), so they
// open inside the project shell instead of an installation-wide dashboard.
function openCompanyWorkspace(section) {
  const projectName = $storex.projects?.activeProject?.project_name
  if (!projectName) return
  $storex.$router.push({
    name: 'project-company',
    params: section ? { projectName, section } : { projectName }
  })
}

function openProjects() {
  $storex.ui.openApp('projects')
}

function openCompanySettings() {
  openCompanyWorkspace('settings')
}

// New chat = harness mode (brief → agent run → delivery), same destination as
// the left bar. Harness diagnostics is no longer a launcher item.
function openNewChat() {
  // "New chat" must open the composer, not the session the harness workspace
  // was showing: `startNewSession` clears the selection before opening the app.
  $storex.harness?.startNewSession()
  $storex.ui.openApp('harness-mode')
}

function toggleDesktop() {
  const navigation = $storex.$router?.$navigation
  if (!navigation?.apps) return
  if (navigation.isDesktopMode) navigation.apps.openHome()
  else navigation.apps.openDesktop()
}

function appEnabled(appKey) {
  return isAppEnabled($storex.features, appKey)
}

function featureEnabled(featureId) {
  return isFeatureEnabled($storex.features, featureId)
}
</script>

<template>
  <MenubarItem data-ui="menu-home" @click="$ui.openApp('home')">
    <i class="fa-solid fa-home"></i>
    Home
  </MenubarItem>
  <MenubarItem data-ui="menu-new-chat" @click="openNewChat">
    <i class="fa-solid fa-plus"></i>
    New chat
  </MenubarItem>

  <MenubarItem data-ui="menu-desktop" @click="toggleDesktop">
    <i class="fa-solid fa-table-columns"></i>
    Desktop
    <span
      class="ml-auto inline-flex h-4 w-7 items-center rounded-full p-0.5 transition-colors"
      :class="$storex.$router?.$navigation?.isDesktopMode ? 'bg-primary' : 'bg-base-content/20'"
      aria-hidden="true"
    >
      <span
        class="h-3 w-3 rounded-full bg-base-100 shadow-sm transition-transform"
        :class="$storex.$router?.$navigation?.isDesktopMode ? 'translate-x-3' : 'translate-x-0'"
      ></span>
    </span>
  </MenubarItem>
  <MenubarItem
    v-if="$storex.features?.companyEnabled !== false"
    @click="openCompanyWorkspace"
  >
    <i class="fa-solid fa-building-columns"></i>
    Company
  </MenubarItem>
  <MenubarItem
    v-if="$storex.features?.companyEnabled !== false"
    @click="openCompanySettings"
  >
    <i class="fa-solid fa-building-user"></i>
    Company settings
  </MenubarItem>
  <MenubarItem v-if="appEnabled('projects')" data-ui="menu-projects" @click="openProjects">
    <i class="fa-solid fa-cubes"></i>
    Projects
  </MenubarItem>
  <MenubarItem @click="$ui.showNewProject(true)">
    <i class="fa-solid fa-plus"></i>
    New project
  </MenubarItem>
  <MenubarItem v-if="appEnabled('wiki')" @click="$ui.setActiveTab('wiki')">
    <i class="fa-solid fa-graduation-cap"></i> Wiki
  </MenubarItem>
  <MenubarItem v-if="appEnabled('work-overview')" data-ui="menu-work-overview" @click="$ui.openWorkOverview()">
    <i class="fa-solid fa-chart-column"></i>
    Work overview
  </MenubarItem>
  <MenubarItem v-if="appEnabled('team')" @click="$ui.setActiveTab('team')">
    <i class="fa-solid fa-people-group"></i>
    Team
  </MenubarItem>
  <!-- Coworking: the label opens the coworking manager, the chevron right
       after it opens the list of sessions so a single one can be opened as its
       OWN view/tab, without the manager wrapper (CoworkingMenu.vue). -->
  <CoworkingMenu />
  <MenubarItem v-if="featureEnabled('meetings')" @click="$ui.openMeetingSetup({ source: 'manual' })">
    <i class="fa-solid fa-video"></i>
    New meeting
  </MenubarItem>
  <MenubarItem v-if="featureEnabled('meetings')" @click="$ui.openMeet()">
    <i class="fa-solid fa-phone"></i>
    Join a meeting
  </MenubarItem>
  <MenubarItem v-if="appEnabled('file-explorer')" @click="$ui.setActiveTab('file-explorer')">
    <i class="fa-regular fa-folder-open"></i>
    File explorer
  </MenubarItem>
  <MenubarItem v-if="appEnabled('browser-sessions')" @click="$ui.setActiveTab('browser-sessions')">
    <i class="fa-solid fa-desktop"></i> Computer sessions
  </MenubarItem>
  <!-- Repository = the git-view app (changes, branches, history). Only the
       display text is "Repository": the app key, the route and the components
       keep their `git-view` / GitView names. -->
  <MenubarItem v-if="appEnabled('git-view')" @click="$ui.openGitView()">
    <i class="fa-solid fa-code-branch"></i> Repository
  </MenubarItem>
  <MenubarItem v-if="appEnabled('ciso')" @click="$ui.openApp('ciso')">
    <i class="fa-solid fa-shield-halved"></i> CISO
  </MenubarItem>
  <!-- Infrastructure = the Docker view (containers, compose stacks, images,
       volumes, networks, daemon events) of the active host. Admin-only and
       feature-gated by the install profile (config/features.js → infra). -->
  <MenubarItem v-if="$users.isAdmin && appEnabled('infra')" @click="$ui.openInfra()">
    <i class="fa-solid fa-server"></i>
    Infrastructure
  </MenubarItem>
  <!-- Logs: admin diagnostics submenu — every log surface (all logs, API
       monitoring, chat logs, decision model logs) plus the analytics views. -->
  <LogsMenu v-if="$users.isAdmin" />
  <DevMenu />
  <MenuDivider />
  <SettingsMenu />
  <MenuDivider />
  <MenubarItem>
    <a
      class="flex gap-1 tooltip text-error"
      data-tip="Log out"
      @click.stop="$users.logout()">
      <i class="fa-solid fa-right-from-bracket"></i>
      Log out
    </a>
  </MenubarItem>
</template>
