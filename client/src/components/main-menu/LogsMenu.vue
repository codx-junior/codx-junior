<script setup>
import MenubarSub from './MenubarSub.vue'
import MenubarItem from './MenubarItem.vue'
import MenuDivider from './MenuDivider.vue'
</script>

<template>
  <!-- Admin diagnostics launcher: EVERY log surface of the installation plus the
       analytics views, in one submenu instead of scattered top-level entries.
       The caller (MainMenuItems.vue) renders it for admins only; `visible` here
       filters the submenu per install feature so a release profile without the
       logs/analytics ids shows nothing instead of dead links. -->
  <MenubarSub v-if="visible" title="Logs">
    <template v-slot:menubaritem>
      <i class="fa-solid fa-file-lines"></i>
      Logs
    </template>

    <div class="px-2 py-1 text-[11px] font-bold uppercase tracking-wide opacity-50">
      Logs
    </div>
    <MenubarItem v-if="featureEnabled('logs')" @click="$ui.toggleLogs()">
      <i class="fa-solid fa-file-lines"></i>
      All logs
    </MenubarItem>
    <MenubarItem v-if="featureEnabled('logs')" @click="$ui.openApp('api-monitoring')">
      <i class="fa-solid fa-gauge-high"></i>
      API monitoring
    </MenubarItem>
    <MenubarItem v-if="featureEnabled('analytics')" @click="$ui.openChatLogs()">
      <i class="fa-solid fa-magnifying-glass-chart"></i>
      Chat logs
    </MenubarItem>
    <MenubarItem v-if="featureEnabled('analytics')" @click="$ui.openDecisionModelLogs()">
      <i class="fa-solid fa-diagram-project"></i>
      Decision model logs
    </MenubarItem>

    <template v-if="featureEnabled('analytics')">
      <MenuDivider />
      <div class="px-2 py-1 text-[11px] font-bold uppercase tracking-wide opacity-50">
        Analytics
      </div>
      <MenubarItem @click="$ui.setActiveTab('analytics')">
        <i class="fa-solid fa-chart-area"></i>
        Analytics
      </MenubarItem>
      <MenubarItem @click="$ui.openApp('metrics')">
        <i class="fa-solid fa-chart-line"></i>
        Metrics
      </MenubarItem>
    </template>
  </MenubarSub>
</template>

<script>
import { isFeatureEnabled } from '@/config/features'

// "Logs" submenu of the main (avatar) menu.
//
// It replaces the single flat Analytics entry that used to live in
// MainMenuItems.vue: the log surfaces (application logs explorer, API
// monitoring, chat logs, decision model logs) and the analytics views
// (Analytics, Metrics) are one diagnostics group now.
//
// Every entry opens through the unified openers of the UI store, so the same
// item lands as a dockview panel on desktop and as a project route in
// single/mobile mode (see store/ui.js and config/apps.js).
export default {
  name: 'LogsMenu',
  computed: {
    // At least one of the gated groups must be exposed by this installation.
    visible() {
      return this.featureEnabled('logs') || this.featureEnabled('analytics')
    },
    admin() {
      return this.$users?.isAdmin === true || this.$storex?.api?.permissions?.isAdmin === true
    }
  },
  methods: {
    featureEnabled(featureId) {
      return isFeatureEnabled(this.$storex?.features, featureId)
    }
  }
}
</script>
