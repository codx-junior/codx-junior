<script setup>
import { APP_COMPONENTS_MAP } from '@/config/appComponentsMap.js'
import { APPS, getPendingParams } from '@/config/apps.js'
</script>

<template>
  <div class="w-full h-full">
    <!-- A panel that throws while rendering (an async chunk that fails to load,
         a component that reads a property nobody declared) used to leave an
         empty dockview tab with only a console warning, so the app looked
         "not loading" with no way to recover. The boundary below turns that
         failure into a visible card with the real message and a retry that
         remounts the panel instead of a blank tab. -->
    <div
      v-if="renderError"
      class="flex items-center justify-center w-full h-full p-6"
      data-ui="app-route-error"
    >
      <div class="max-w-xl flex flex-col items-start gap-3 p-4 rounded-lg bg-base-200 border border-error/40">
        <div class="flex items-center gap-2 text-error font-semibold">
          <i class="fa-solid fa-triangle-exclamation"></i>
          <span>{{ appTitle }} could not be displayed</span>
        </div>
        <pre class="text-xs whitespace-pre-wrap break-all text-base-content/70">{{ renderError }}</pre>
        <div class="flex items-center gap-2">
          <button class="btn btn-sm btn-primary gap-1" data-ui="app-route-retry" @click="retry">
            <i class="fa-solid fa-rotate-right"></i>
            Reload panel
          </button>
          <button class="btn btn-sm btn-ghost" @click="dismissError">Dismiss</button>
        </div>
      </div>
    </div>
    <component
      v-else-if="component"
      :is="component"
      :key="retryKey"
      :params="params"
      class="w-full h-full"
    />
    <div v-else class="flex items-center justify-center w-full h-full text-base-content/40">
      <div class="flex flex-col items-center gap-2">
        <i class="fa-solid fa-triangle-exclamation text-2xl"></i>
        <span class="text-sm">Unknown app route: {{ appKey }}</span>
      </div>
    </div>
  </div>
</template>

<script>
export default {
  name: 'AppRouteView',
  data() {
    return {
      appKey: null,
      // Message of the last error thrown by the panel (null when it renders)
      renderError: null,
      // Bumped by "Reload panel": a new key remounts the async component, so a
      // chunk that failed to load (a redeploy mid-session) is requested again
      // instead of serving defineAsyncComponent's cached rejection.
      retryKey: 0
    }
  },
  computed: {
    def() {
      return APPS[this.appKey] || null
    },
    appTitle() {
      return this.def?.title || this.appKey || 'This panel'
    },
    component() {
      return this.def ? APP_COMPONENTS_MAP[this.def.component] : null
    },
    // Prefer the full payload handed over by openApp(); fall back to route
    // params/query so deep-links still render something sensible.
    params() {
      if (!this.def) return {}
      // Read the route first: when openApp() pushes the same app again with
      // new params (e.g. the harness Git button asking for Review), the
      // computed must re-evaluate and pick up the new pending payload.
      const route = this.$route
      const pending = getPendingParams(this.def.id)
      if (pending) return pending
      return { ...route.params, ...route.query }
    }
  },
  watch: {
    '$route.fullPath': {
      immediate: true,
      handler() {
        this.appKey = this.$route?.meta?.app || null
        // A different app in the same tab must not inherit the previous error.
        this.renderError = null
      }
    }
  },
  errorCaptured(error) {
    this.renderError = (error && (error.message || String(error))) || 'Unknown error'
    // Handled here: the boundary is the reporting surface, Vue must not also
    // rethrow it (that is what produced `Unhandled error during execution of
    // component update` with only a console warning to show for it).
    return false
  },
  methods: {
    retry() {
      this.renderError = null
      this.retryKey += 1
    },
    dismissError() {
      this.renderError = null
    }
  }
}
</script>
