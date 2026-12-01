<template>
  <!-- ONE coworking session as an independent view/tab.

       This is the "outside the coworking manager" entry point of a session: the
       app layer (config/apps.js `coworking-session`) opens this component as a
       dockview panel or as a project route, so a session can live in its own tab
       while the manager stays wherever the user left it.

       Nothing of the manager comes along — no session sidebar, no grid, no
       chat pane: `standalone` tells BrowserSessionPanel to render the internal
       session view only (the live co-desktop) for the session id it was opened
       with, instead of the manager's global selection. -->
  <div class="w-full h-full min-h-0 bg-base-100 overflow-hidden">
    <BrowserSessionPanel
      v-if="sessionId"
      :session-id="sessionId"
      standalone
    />
    <div v-else class="flex h-full items-center justify-center text-sm text-base-content/50">
      No coworking session selected.
    </div>
  </div>
</template>

<script>
import BrowserSessionPanel from './BrowserSessionPanel.vue'

export default {
  name: 'CoworkingSessionView',
  components: { BrowserSessionPanel },
  props: {
    // Payload of the panel/route, built by `desktopParams` / `route` in
    // config/apps.js. Desktop panels hand it over flat, AppRouteView hands over
    // the route params.
    params: { type: Object, default: () => ({}) }
  },
  computed: {
    sessionId() {
      return this.params?.sessionId ||
        this.params?.params?.sessionId ||
        this.$route?.params?.sessionId ||
        null
    }
  },
  mounted() {
    // Deep link (a fresh tab on .../coworking/<id>): the store holds no session
    // list because the manager, which normally loads it, is not rendered here.
    const browsers = this.$storex.browsers
    if (browsers && !(browsers.allSessions || []).length) {
      Promise.resolve(browsers.loadSessions()).catch(() => {})
    }
  }
}
</script>
