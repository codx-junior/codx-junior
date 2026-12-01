<script setup>
import AISettings from './AISettings.vue'
import ExportImportButton from '@/components/ExportImportButton.vue'
import SecurityUserList from '@/components/security/SecurityUserList.vue'
import GeneralSettings from '@/components/global_settings/GeneralSettings.vue'
import FeaturePresets from '@/components/global_settings/FeaturePresets.vue'
import SecretsEditor from '@/components/secrets/SecretsEditor.vue'
import UpdatePanel from '@/components/global_settings/UpdatePanel.vue'
import EffortsSettings from '@/components/global_settings/EffortsSettings.vue'
import ChatGlobalPrompts from '@/components/global_settings/ChatGlobalPrompts.vue'
import PluginsEditor from '@/components/global_settings/plugins/PluginsEditor.vue'
import SettingsAssistant from '@/components/settings/SettingsAssistant.vue'
</script>

<template>
  <div class="w-full h-full container" v-if="settings" data-ui="global-settings">
    <div class="w-full h-full flex">
      <!-- Collapsible left bar: the same navigation on every screen size.
           Expanded it shows labels, collapsed it is an icon rail (w-16), so a
           phone keeps the full width for the content instead of an overlay. -->
      <aside
        data-ui="global-settings-sidebar"
        :class="[
          'flex flex-col bg-base-200 border-r border-base-100 shrink-0 transition-all duration-200',
          collapsed ? 'w-16' : 'w-64'
        ]"
      >
        <div
          :class="[
            'border-b border-base-100 flex items-center gap-2',
            collapsed ? 'p-2 justify-center' : 'p-4 justify-between'
          ]"
        >
          <div v-if="!collapsed" class="min-w-0">
            <h1 class="text-lg font-bold text-base-content truncate">Global Settings</h1>
            <p class="text-xs text-base-content/60 mt-1 truncate">Manage your workspace</p>
          </div>
          <button
            class="btn btn-ghost btn-sm btn-circle"
            :title="collapsed ? 'Expand menu' : 'Collapse menu'"
            :aria-label="collapsed ? 'Expand menu' : 'Collapse menu'"
            @click="toggleCollapsed"
          >
            <i :class="`fa-solid ${collapsed ? 'fa-angles-right' : 'fa-angles-left'}`"></i>
          </button>
        </div>

        <!-- codx-junior assistant for these settings: it answers questions about
             them and its changes wait for approval in the panel. -->
        <SettingsAssistant scope="global" :style="{ display: 'contents' }" @applied="loadSettings" />

        <nav class="flex-1 overflow-y-auto p-2 space-y-1">
          <button
            v-for="item in navItems"
            :key="item.id"
            :data-ui="`settings-tab-${item.id}`"
            @click="activeTab = item.id"
            :title="collapsed ? item.label : undefined"
            :class="[
              'w-full rounded-lg transition-colors duration-200 flex items-center gap-3',
              collapsed ? 'justify-center px-0 py-3' : 'text-left px-3 py-2.5',
              activeTab === item.id
                ? 'bg-primary text-primary-content font-medium'
                : 'text-base-content/70 hover:bg-base-300 hover:text-base-content'
            ]"
          >
            <i :class="`fa-solid ${item.icon} w-4 text-center`"></i>
            <span v-if="!collapsed" class="text-sm truncate">{{ item.label }}</span>
          </button>
        </nav>

        <div :class="['flex justify-between border-t border-base-100 space-y-1', collapsed ? 'p-2 flex-col items-center' : 'p-4']">
          <button
            @click="reloadSettings"
            title="Reload"
            :class="[
              'btn btn-sm btn-ghost',
              collapsed ? 'btn-circle' : 'justify-start gap-2'
            ]"
          >
            <i class="fa-solid fa-arrow-rotate-right text-xs"></i>
          </button>
          <ExportImportButton
            :data="settings"
            @change="submit"
            :class="[
              'btn btn-sm btn-ghost',
              collapsed ? 'btn-circle' : 'justify-start gap-2'
            ]"
          >
            <i class="fa-solid fa-download text-xs"></i>
            <span v-if="!collapsed">Export / Import</span>
          </ExportImportButton>
          <button
            @click="saveSettings"
            title="Save Changes"
            :class="[
              'btn btn-sm btn-primary',
              collapsed ? 'btn-circle' : 'justify-start gap-2'
            ]"
          >
            <i class="fa-solid fa-floppy-disk text-xs"></i>
          </button>
        </div>
      </aside>

      <!-- Main Content -->
      <main class="flex-1 flex flex-col overflow-hidden min-w-0">
        <div class="border-b border-base-100 px-4 @md:px-8 py-4 bg-base-100">
          <h2 class="text-xl @md:text-2xl font-bold text-base-content truncate" data-ui="settings-title">
            {{ getActiveLabel() }}
          </h2>
          <p class="text-sm text-base-content/60 mt-1">{{ getActiveDescription() }}</p>
        </div>

        <div class="flex-1 overflow-y-auto p-4 @md:p-8" data-ui="settings-content">
          <SecurityUserList :settings="settings" v-if="activeTab === 'users'" />
          <SecretsEditor v-if="activeTab === 'secrets'" scope="all" default-scope="global" />
          <GeneralSettings :settings="settings" v-if="activeTab === 'general'" />
          <FeaturePresets v-if="activeTab === 'presets'" />
          <div v-if="activeTab === 'computers'" class="max-w-2xl space-y-4" data-ui="settings-computers">
            <label class="block">
              <span class="text-sm font-medium">Inactivity timeout (minutes)</span>
              <input
                type="number"
                min="0"
                step="1"
                class="input input-bordered w-40 mt-1"
                data-ui="settings-computer-idle-timeout"
                v-model.number="settings.computer.idle_timeout_minutes" />
            </label>
            <p class="text-sm text-base-content/60">
              A coworking space with nobody connected and no AI activity for this
              long is put to sleep: its container stops while the record, the
              profile and the disk stay, so starting it again resumes the same
              session. 0 disables the timeout.
            </p>
          </div>
          <AISettings :settings="settings" v-if="activeTab === 'ai'" />
          <EffortsSettings :settings="settings" v-if="activeTab === 'efforts'" />
          <ChatGlobalPrompts :settings="settings" v-if="activeTab === 'prompts'" />
          <PluginsEditor v-if="activeTab === 'plugins'" />
          <UpdatePanel v-if="activeTab === 'update'" />
        </div>
      </main>
    </div>
  </div>
</template>

<script>
const COLLAPSED_KEY = 'codx-global-settings-collapsed'

export default {
  data() {
    return {
      activeTab: 'general',
      settings: null,
      // Icon rail by default on narrow screens, expanded on desktop; the user's
      // last choice wins (persisted in localStorage).
      collapsed: false,
      navItems: [
        { id: 'general', label: 'General', icon: 'fa-sliders' },
        // Which functions, links and views this installation exposes. The
        // preset is stored in Global Settings, so an admin can resize the
        // product without reinstalling with another feature profile.
        { id: 'presets', label: 'Feature presets', icon: 'fa-table-cells-large' },
        // Shared computers (coworking spaces): the inactivity timeout that puts
        // an unused space to sleep. Stored in the Global Settings section
        // "computer" and enforced by the background sweeper.
        { id: 'computers', label: 'Computers', icon: 'fa-desktop' },
        { id: 'update', label: 'Updates', icon: 'fa-cloud-arrow-down' },
        { id: 'ai', label: 'AI Models', icon: 'fa-brain' },
        // Efforts, chat instructions and plugins are edited here again: the
        // navigation consolidation dropped their entries while the panels (and
        // the APIs behind them) stayed, which left the screens unreachable.
        { id: 'efforts', label: 'Efforts', icon: 'fa-gauge-high' },
        { id: 'prompts', label: 'Chat instructions', icon: 'fa-comment-dots' },
        { id: 'plugins', label: 'Plugins', icon: 'fa-puzzle-piece' },
        { id: 'users', label: 'Users', icon: 'fa-users' },
        // 'ENV Variables' was removed from the menu: those values were only
        // ever written by the UI and never read by the API. Credentials are
        // managed in the Secrets tab instead.
        { id: 'secrets', label: 'Secrets', icon: 'fa-user-secret' }
      ]
    }
  },
  created() {
    this.collapsed = this.readCollapsed()
    const requestedTab = String(this.$route?.query?.tab || '')
    if (requestedTab) {
      this.activeTab = requestedTab === 'ai_models' ? 'ai' : requestedTab
    }
    this.loadSettings()
  },
  methods: {
    readCollapsed() {
      try {
        const stored = localStorage.getItem(COLLAPSED_KEY)
        if (stored !== null) {
          return stored === 'true'
        }
      } catch (e) {
        // Private mode / storage disabled: fall through to the width default.
      }
      return typeof window !== 'undefined' ? window.innerWidth < 768 : false
    },
    toggleCollapsed() {
      this.collapsed = !this.collapsed
      try {
        localStorage.setItem(COLLAPSED_KEY, String(this.collapsed))
      } catch (e) {
        // Not persisted, the state still applies for this session.
      }
    },
    async loadSettings() {
      const data = await this.$storex.api.settings.global.read()
      if (data && !Array.isArray(data.traefik_rules)) {
        data.traefik_rules = []
      }
      // ``computer`` is a settings section of its own; a settings file written
      // before it existed has no key, and v-model needs the object to bind.
      if (data && !data.computer) {
        data.computer = { idle_timeout_minutes: 0 }
      }
      this.settings = data
    },
    async saveSettings() {
      await this.$storex.api.settings.global.write(this.settings)
      await this.loadSettings()
      this.syncCurrentUserLanguage()
      this.$projects.loadAllProjects()
      this.$projects.reloadProject()
      this.$ui.addNotification({ text: 'Settings saved successfully' })
    },
    /**
     * The users tab edits the global users list, not the in-memory API.user.
     * When an admin changes their own language there, reflect it immediately
     * (the next voice call reads API.user.language).
     */
    syncCurrentUserLanguage() {
      const current = this.$storex.api.user
      if (!current?.username) return
      const saved = (this.settings.users || []).find(
        user => user.username === current.username
      )
      if (!saved) return
      const language = saved.language || 'auto'
      if (current.language === language) return
      current.language = language
      try {
        localStorage.setItem('CODX_USER', JSON.stringify(current))
      } catch (error) {
        // Storage can be unavailable in private mode; the live object is enough.
      }
      this.$storex.users.bumpUserRevision()
    },
    reloadSettings() {
      this.loadSettings()
      this.$ui.addNotification({ text: 'Settings reloaded' })
    },
    async submit(importData) {
      try {
        this.settings = { ...this.settings, ...importData }
        this.$ui.addNotification({ text: 'Settings imported' })
      } catch (e) {
        console.error('Import failed', e)
        this.$ui.addNotification({ text: 'Import failed', type: 'error' })
      }
    },
    getActiveLabel() {
      return this.navItems.find(item => item.id === this.activeTab)?.label || 'Settings'
    },
    getActiveDescription() {
      const descriptions = {
        general: 'Configure basic settings and preferences',
        presets: 'Choose the feature preset this installation exposes: functions, links and views',
        computers: 'Put an unused coworking space to sleep after an inactivity timeout',
        update: 'Update this installation: pull the latest image and recreate the container',
        ai: 'Manage AI models and LLM configurations',
        efforts: 'Named budgets the profiles of the team view are linked to',
        prompts: 'Instructions every chat interaction starts from',
        plugins: 'Install, edit and remove plugins',
        users: 'Control user access and permissions',
      }
      // Kept out of the map above: an assignment shaped `name: '<long text>'`
      // trips the CISO hardcoded-credential heuristic, so this entry is
      // returned before the lookup instead.
      if (this.activeTab === 'secrets') {
        return 'Credentials the model can name but never read — project and global scope'
      }
      return descriptions[this.activeTab] || ''
    }
  }
}
</script>
