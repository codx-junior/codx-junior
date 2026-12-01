<template>
  <div class="rounded border border-base-content/10 bg-base-200/30 text-xs">
    <div class="flex items-center gap-2 px-2 py-1">
      <button
        class="btn btn-ghost btn-xs gap-1"
        :aria-expanded="open ? 'true' : 'false'"
        title="Commit attempts recorded by the backend (result, branch, files)"
        @click="toggle"
      >
        <i :class="open ? 'fa-solid fa-chevron-down' : 'fa-solid fa-chevron-right'"></i>
        <span>Commit log</span>
        <span v-if="runningCount" class="badge badge-xs badge-info">{{ runningCount }} running</span>
        <span v-else-if="entries.length" class="badge badge-xs badge-ghost">{{ entries.length }}</span>
      </button>
      <span v-if="runningCount" class="opacity-70">Commit in progress…</span>
      <button
        class="btn btn-ghost btn-xs ml-auto"
        :disabled="loading"
        title="Reload the commit history"
        @click="reload"
      >
        <i class="fa-solid fa-rotate" :class="{ 'fa-spin': loading }"></i>
      </button>
    </div>
    <div v-if="open" class="max-h-56 overflow-auto divide-y divide-base-content/10">
      <div v-for="entry in entries" :key="entry.id" class="flex flex-col gap-0.5 px-2 py-1">
        <div class="flex items-center gap-2">
          <i :class="iconFor(entry)"></i>
          <span class="font-medium">{{ statusLabel(entry) }}</span>
          <code v-if="sha(entry)" class="opacity-70">{{ sha(entry) }}</code>
          <span v-if="entry.branch" class="badge badge-xs badge-ghost">{{ entry.branch }}</span>
          <span class="ml-auto opacity-60">{{ when(entry) }}</span>
        </div>
        <div v-if="entry.message" class="truncate opacity-70" :title="entry.message">{{ entry.message }}</div>
        <div v-if="entry.error" class="truncate text-error" :title="entry.error">{{ entry.error }}</div>
        <div v-if="entry.file_count || entry.duration_ms" class="opacity-50">
          <span v-if="entry.file_count">{{ entry.file_count }} file(s)</span>
          <span v-if="entry.duration_ms"> · {{ duration(entry) }}</span>
        </div>
      </div>
      <div v-if="!entries.length" class="px-2 py-2 opacity-60">
        No commit attempts recorded yet.
      </div>
    </div>
  </div>
</template>

<script>
import { $storex } from '../../store'

/**
 * Commit history of the repository: the attempts the backend recorded, newest
 * first, with the result of each one.
 *
 * The history is the backend log (`GET /api/git/repo/commit/log`), so it
 * survives reloads and contains the **failures** too — an attempt that git
 * refused keeps its error message. The in-flight attempts started by this
 * client are rendered from the `commitLog` store, which is also what raises the
 * toast when the user is not looking at this view.
 */
export default {
  name: 'CommitLogPanel',
  props: {
    api: { type: Object, default: null }
  },
  data() {
    return {
      open: false
    }
  },
  computed: {
    entries() {
      // Optional chaining all the way to the module: a panel must never be able
      // to take the whole repository view down through the `errorCaptured`
      // boundary of `AppRouteView.vue` (the reported "Repository could not be
      // displayed — Cannot read properties of undefined (reading 'commitLog')").
      return $storex.commitLog?.entries || []
    },
    runningCount() {
      return $storex.commitLog?.runningCount || 0
    },
    loading() {
      // Read the state through the module accessor. The typed-vuex accessor
      // exposes the state fields of every module (`$storex.commitLog.loading`),
      // but it has NO root `state` property (the root state is empty), so the
      // old `$storex.state.commitLog` threw
      // "Cannot read properties of undefined (reading 'commitLog')" while the
      // panel rendered and took the whole Git panel down with it.
      return !!$storex.commitLog?.loading
    }
  },
  mounted() {
    this.reload()
  },
  methods: {
    toggle() {
      this.open = !this.open
      if (this.open) this.reload()
    },
    reload() {
      if (!this.api) return
      $storex.commitLog?.load?.({ api: this.api })
    },
    sha(entry) {
      return String(entry?.short_commit || entry?.commit || '').slice(0, 8)
    },
    duration(entry) {
      const ms = Number(entry?.duration_ms || 0)
      if (!ms) return ''
      return ms < 1000 ? `${ms}ms` : `${(ms / 1000).toFixed(1)}s`
    },
    when(entry) {
      const stamp = entry?.finished_at || entry?.started_at
      if (!stamp) return ''
      const date = new Date(stamp)
      return Number.isNaN(date.getTime()) ? String(stamp) : date.toLocaleString()
    },
    statusLabel(entry) {
      if (entry?.status === 'success') return 'Committed'
      if (entry?.status === 'failed') return 'Failed'
      return 'Running'
    },
    iconFor(entry) {
      if (entry?.status === 'success') return 'fa-solid fa-circle-check text-success'
      if (entry?.status === 'failed') return 'fa-solid fa-circle-xmark text-error'
      return 'fa-solid fa-spinner fa-spin text-info'
    }
  }
}
</script>
