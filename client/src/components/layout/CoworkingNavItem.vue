<script setup>
import NavItem from './NavItem.vue'
</script>

<template>
  <!-- "Coworking" entry of the LEFT BAR menu plus its session dropdown.

       The label keeps the old behaviour: it emits `open-manager` (the shell
       opens BrowsersSessionManager, company-aware — see AppsSection.vue). The
       chevron right after it lists the coworking sessions, and picking one
       emits `open-session`: the shell opens that session as its OWN view/tab
       (`coworking-session` app), with no manager wrapper and no chat pane.

       The chevron is hidden while the rail is collapsed (icon-only): there is
       no room for a target and the label already opens the manager. -->
  <div class="relative">
    <div class="relative flex items-center">
      <NavItem
        icon="fa-regular fa-window-maximize"
        label="Coworking"
        :is-collapsed="isCollapsed"
        @click="$emit('open-manager')"
      />

      <button
        v-if="!isCollapsed"
        type="button"
        class="click absolute right-1.5 top-1/2 -translate-y-1/2 flex items-center justify-center rounded-lg p-1.5 text-base-content/40 hover:bg-white/10 hover:text-base-content transition-colors"
        data-testid="coworking-sessions-trigger"
        title="Open a coworking session as its own view"
        aria-label="Coworking sessions"
        :aria-expanded="open ? 'true' : 'false'"
        @click.stop="toggle"
      >
        <i
          class="fa-solid fa-chevron-down text-[10px] transition-transform"
          :class="open && 'rotate-180'"
        ></i>
      </button>
    </div>

    <template v-if="open">
      <!-- Click-away backdrop: the panel lives inside the scrollable rail, so a
           plain blur/outside listener is not enough. -->
      <div class="fixed inset-0 z-40" @click="open = false"></div>

      <div
        class="absolute left-0 right-0 z-50 mt-1 max-h-[60vh] overflow-y-auto rounded-xl border border-base-content/15 bg-base-100 p-1.5 shadow-lg"
        data-testid="coworking-sessions-list"
      >
        <div class="px-2 py-1 text-[10px] font-bold uppercase tracking-wide text-base-content/40">
          Open as a view
        </div>

        <button
          v-for="session in sessions"
          :key="session.id"
          type="button"
          class="click flex w-full items-center gap-2 rounded-lg px-2 py-2 text-left text-sm text-base-content/70 hover:bg-white/10 hover:text-base-content transition-colors"
          :data-testid="`coworking-session-${session.id}`"
          @click="openSession(session)"
        >
          <i :class="kindIcon(session)" class="w-4 shrink-0 text-center"></i>
          <span class="min-w-0 flex-1 truncate">{{ session.name || 'Untitled session' }}</span>
          <span
            class="h-1.5 w-1.5 shrink-0 rounded-full"
            :class="statusDot(session)"
            :title="statusLabel(session)"
          ></span>
        </button>

        <div v-if="!sessions.length" class="px-2 py-2 text-xs text-base-content/60">
          No coworking sessions yet
        </div>

        <div class="my-1 border-t border-base-content/10"></div>

        <button
          type="button"
          class="click flex w-full items-center gap-2 rounded-lg px-2 py-2 text-left text-sm text-base-content/70 hover:bg-white/10 hover:text-base-content transition-colors"
          @click="openManagerFromList"
        >
          <i class="fa-solid fa-table-cells-large w-4 shrink-0 text-center"></i>
          <span class="min-w-0 flex-1 truncate">Open coworking manager</span>
        </button>
      </div>
    </template>
  </div>
</template>

<script>
import { sessionStatus } from '@/utils/sessionLabels'

export default {
  name: 'CoworkingNavItem',
  props: {
    isCollapsed: { type: Boolean, default: false }
  },
  emits: ['open-manager', 'open-session'],
  data() {
    return { open: false }
  },
  computed: {
    sessions() {
      return this.$storex.browsers?.allSessions || []
    }
  },
  mounted() {
    // The manager normally loads the list; the rail needs it to fill the
    // dropdown, so request it lazily when nothing was loaded yet.
    const browsers = this.$storex.browsers
    if (browsers && !this.sessions.length) {
      Promise.resolve(browsers.loadSessions()).catch(() => {})
    }
  },
  methods: {
    toggle() {
      this.open = !this.open
    },
    openManagerFromList() {
      this.open = false
      this.$emit('open-manager')
    },
    /** Open ONE session as its own view/tab, outside the coworking manager. */
    openSession(session) {
      if (!session?.id) return
      this.open = false
      this.$emit('open-session', session)
    },
    kindIcon(session) {
      const kind = session?.kind || 'browser'
      if (kind === 'browser') return 'fa-regular fa-compass'
      if (kind === 'remote') return 'fa-solid fa-globe'
      return 'fa-regular fa-window-maximize'
    },
    statusDot(session) {
      const status = String(session?.status || '').toLowerCase()
      if (status === 'running') return 'bg-success'
      if (status === 'creating') return 'bg-warning animate-pulse'
      if (status === 'stopped') return 'bg-base-content/30'
      return 'bg-base-content/20'
    },
    statusLabel(session) {
      return sessionStatus(session?.status)?.label || ''
    }
  }
}
</script>
