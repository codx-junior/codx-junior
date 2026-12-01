<template>
  <!-- Coworking launcher with its session list.

       The label keeps the old behaviour: it opens the coworking MANAGER
       (BrowsersSessionManager). The chevron right after it opens the list of
       sessions, and picking one opens that session as its OWN view/tab via the
       `coworking-session` app — no manager wrapper, no chat selector, just the
       internal session view (see components/browsers/CoworkingSessionView.vue).

       Both entries go through the unified openers, so the same click lands as a
       dockview panel on desktop and as a project route in single/mobile mode. -->
  <div v-if="visible" class="flex items-center">
    <MenubarItem
      class="click leading-none rounded flex items-center gap-2 px-2 py-2 relative select-none outline-none hover:bg-base-300 grow"
      @click="openManager"
    >
      <i class="fa-regular fa-window-maximize"></i>
      Coworking
    </MenubarItem>
    <MenubarSub>
      <MenubarSubTrigger
        class="click leading-none rounded flex items-center justify-center px-1.5 py-2 relative select-none outline-none hover:bg-base-300 data-[state=open]:bg-base-300"
        title="Open a coworking session as its own view"
        aria-label="Coworking sessions"
      >
        <i class="fa-solid fa-chevron-down text-[10px]"></i>
      </MenubarSubTrigger>
      <MenubarPortal>
        <MenubarSubContent
          :data-theme="$ui.theme"
          class="min-w-[260px] max-h-[60vh] overflow-y-auto outline-none bg-base-100 border-base-content/30 rounded-md p-2 border shadow-sm [animation-duration:_400ms] [animation-timing-function:_cubic-bezier(0.16,_1,_0.3,_1)] will-change-[transform,opacity]"
          :align-offset="-5"
        >
          <div class="px-2 py-1 text-[11px] font-bold uppercase tracking-wide opacity-50">
            Open as a view
          </div>
          <MenubarItem
            v-for="session in sessions"
            :key="session.id"
            class="click leading-none rounded flex items-center gap-2 px-2 py-2 relative select-none outline-none hover:bg-base-300"
            @click="openSession(session)"
          >
            <i :class="kindIcon(session)" class="w-4 text-center"></i>
            <span class="min-w-0 flex-1 truncate">{{ session.name || 'Untitled session' }}</span>
            <span
              class="h-1.5 w-1.5 flex-shrink-0 rounded-full"
              :class="statusDot(session)"
              :title="statusLabel(session)"
            ></span>
          </MenubarItem>
          <div v-if="!sessions.length" class="px-2 py-2 text-xs opacity-60">
            No coworking sessions yet
          </div>
          <MenuDivider />
          <MenubarItem
            class="click leading-none rounded flex items-center gap-2 px-2 py-2 relative select-none outline-none hover:bg-base-300"
            @click="openManager"
          >
            <i class="fa-solid fa-table-cells-large"></i>
            Open coworking manager
          </MenubarItem>
        </MenubarSubContent>
      </MenubarPortal>
    </MenubarSub>
  </div>
</template>

<script>
import { MenubarItem, MenubarPortal, MenubarSub, MenubarSubContent, MenubarSubTrigger } from 'reka-ui'
import MenuDivider from './MenuDivider.vue'
import { isAppEnabled } from '@/config/features'
import { sessionStatus } from '@/utils/sessionLabels'

// The dropdown half of the "Coworking" main-menu entry (MainMenuItems.vue).
// It replaces the plain item that only opened the manager: from here a single
// session can be opened as an independent view/tab.
export default {
  name: 'CoworkingMenu',
  components: { MenubarItem, MenubarPortal, MenubarSub, MenubarSubContent, MenubarSubTrigger, MenuDivider },
  computed: {
    // Same gate as the entry it replaces (MainMenuItems.vue used `team`).
    visible() {
      return isAppEnabled(this.$storex.features, 'team')
    },
    sessions() {
      return this.$storex.browsers?.allSessions || []
    }
  },
  mounted() {
    // The manager normally loads the list; the menu needs it to render the
    // dropdown, so load it lazily when it is still empty.
    const browsers = this.$storex.browsers
    if (browsers && !this.sessions.length) {
      Promise.resolve(browsers.loadSessions()).catch(() => {})
    }
  },
  methods: {
    openManager() {
      this.$ui.openApp('browser-sessions')
    },
    /** Open ONE session as its own view/tab, outside the coworking manager. */
    openSession(session) {
      if (!session?.id) return
      this.$ui.openApp({
        appKey: 'coworking-session',
        payload: { sessionId: session.id, name: session.name, sessionName: session.slug || session.name }
      })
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
