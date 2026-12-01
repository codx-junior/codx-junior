<script setup>
/**
 * QA test explorer — every test of the project, and the buttons to run it.
 *
 * Three run granularities map onto the backend `POST /api/qa/run` scopes:
 *
 *   all    every available suite           `{ scope: 'all' }`
 *   group  a folder of tests / one suite   `{ scope: 'group', paths: [folder] }`
 *   single one test file                   `{ scope: 'single', paths: [file] }`
 *
 * The component never runs anything itself: it emits `run` and the view calls
 * the API, so the busy state, the error and the stored result live in one
 * place. The inventory comes from `GET /api/qa/tests` (see api/modules/qa.js).
 */
import { computed, ref } from 'vue'

const props = defineProps({
  inventory: { type: Object, default: null },
  suites: { type: Array, default: () => [] },
  busy: { type: Boolean, default: false },
  running: { type: Object, default: null }
})
const emit = defineEmits(['run'])

const query = ref('')
const openGroups = ref({})
const onlyRunnable = ref(false)

function errorMessage(ex) {
  return ex?.response?.data?.detail || ex?.message || String(ex)
}

const files = computed(() => props.inventory?.files || [])
const groups = computed(() => props.inventory?.groups || [])
const totals = computed(() => props.inventory?.totals || {})

const filteredGroups = computed(() => {
  const needle = query.value.trim().toLowerCase()
  if (!needle) return groups.value
  return groups.value
    .map(group => ({
      ...group,
      files: files.value.filter(
        file =>
          file.folder === group.id &&
          file.path.toLowerCase().includes(needle)
      )
    }))
    .filter(group => group.files.length > 0)
})

const filteredFiles = computed(() => {
  const needle = query.value.trim().toLowerCase()
  const list = needle
    ? files.value.filter(file => file.path.toLowerCase().includes(needle))
    : files.value
  return onlyRunnable.value ? list.filter(file => file.runnable) : list
})

const groupedFiles = computed(() => {
  const map = {}
  filteredFiles.value.forEach(file => {
    const key = file.folder || '.'
    if (!map[key]) map[key] = []
    map[key].push(file)
  })
  return Object.entries(map)
    .map(([folder, items]) => ({ folder, items, tests: items.reduce((total, item) => total + (item.tests || 0), 0) }))
    .sort((a, b) => a.folder.localeCompare(b.folder))
})

const anyExpanded = computed(() => Object.values(openGroups.value).some(Boolean))

function isOpen(folder) {
  if (openGroups.value[folder] === undefined) return true
  return !!openGroups.value[folder]
}

function toggle(folder) {
  openGroups.value = { ...openGroups.value, [folder]: !isOpen(folder) }
}

function expandAll() {
  const next = {}
  Object.keys(openGroups.value).forEach(key => { next[key] = true })
  groupedFiles.value.forEach(group => { next[group.folder] = true })
  openGroups.value = next
}

function collapseAll() {
  const next = {}
  groupedFiles.value.forEach(group => { next[group.folder] = false })
  openGroups.value = next
}

function runAll() {
  emit('run', { scope: 'all', label: 'All tests' })
}

function runGroup(folder) {
  emit('run', { scope: 'group', paths: [folder], label: folder })
}

function runFile(file) {
  emit('run', { scope: 'single', paths: [file.path], label: file.path })
}

function runSuite(suite) {
  emit('run', { scope: 'suite', suite: suite.name, label: `Suite ${suite.name}` })
}

function verdictClass(action) {
  return {
    allow: 'text-success',
    warn: 'text-warning',
    require_approval: 'text-info',
    block: 'text-error'
  }[action] || 'text-base-content/60'
}

const lastTotals = computed(() => props.running?.totals || {})
</script>

<template>
  <div class="h-full flex flex-col min-h-0">
    <!-- Header: totals + run all ------------------------------------------->
    <div class="flex flex-wrap items-center gap-2 px-3 py-2 border-b border-base-300 shrink-0">
      <i class="fa-solid fa-vial text-primary"></i>
      <span class="text-xs font-semibold">
        {{ totals.files || 0 }} file(s) · {{ totals.tests || 0 }} test(s) ·
        {{ totals.groups || 0 }} group(s)
      </span>
      <span v-if="inventory && !inventory.counted" class="badge badge-ghost badge-xs" title="Some files were not counted (size or count limit)">
        partial count
      </span>
      <span v-if="inventory && inventory.truncated" class="badge badge-ghost badge-xs" title="The inventory is bounded; running a folder still runs everything in it">
        bounded listing
      </span>
      <div class="ml-auto flex items-center gap-2">
        <label class="flex items-center gap-1 text-xs text-base-content/70">
          <input v-model="onlyRunnable" type="checkbox" class="checkbox checkbox-xs" />
          runnable only
        </label>
        <button class="btn btn-xs btn-ghost" title="Expand every group" @click="anyExpanded ? collapseAll() : expandAll()">
          <i :class="anyExpanded ? 'fa-solid fa-compress' : 'fa-solid fa-expand'"></i>
        </button>
        <button class="btn btn-xs btn-primary" :disabled="busy" title="Run every available suite" @click="runAll">
          <span v-if="busy" class="loading loading-spinner loading-xs"></span>
          <i v-else class="fa-solid fa-play"></i>
          Run all
        </button>
      </div>
    </div>

    <!-- Search / suites ----------------------------------------------------->
    <div class="flex flex-wrap items-center gap-2 px-3 py-2 border-b border-base-300 shrink-0">
      <label class="input input-xs input-bordered flex items-center gap-1 w-64">
        <i class="fa-solid fa-magnifying-glass text-base-content/50"></i>
        <input v-model="query" class="grow" placeholder="Filter by path…" />
        <button v-if="query" class="btn btn-ghost btn-xs" @click="query = ''">
          <i class="fa-solid fa-xmark"></i>
        </button>
      </label>
      <div class="flex flex-wrap items-center gap-1">
        <button
          v-for="suite in suites"
          :key="suite.name"
          class="btn btn-xs"
          :class="suite.available ? 'btn-outline' : 'btn-disabled'"
          :title="suite.available ? `Run the ${suite.name} suite: ${(suite.command || []).join(' ')}` : (suite.reason || 'not available')"
          :disabled="busy || !suite.available"
          @click="runSuite(suite)"
        >
          <i class="fa-solid fa-layer-group"></i>
          {{ suite.name }}
        </button>
      </div>
    </div>

    <!-- Last run result ----------------------------------------------------->
    <div v-if="running" class="px-3 py-2 border-b border-base-300 shrink-0 text-xs">
      <div class="flex flex-wrap items-center gap-2">
        <span class="badge badge-sm" :class="running.ok ? 'badge-success' : 'badge-error'">
          {{ running.ok ? 'green' : 'red' }}
        </span>
        <span class="font-semibold">{{ running.label || running.scope }}</span>
        <span class="font-mono" :class="verdictClass(running.action)">{{ running.action }}</span>
        <span class="text-base-content/60">
          {{ lastTotals.passed || 0 }} passed · {{ lastTotals.failed || 0 }} failed ·
          {{ lastTotals.errors || 0 }} errors · {{ lastTotals.skipped || 0 }} skipped ·
          {{ running.duration_seconds }}s
        </span>
      </div>
      <ul v-if="(running.runs || []).some(run => (run.failures || []).length || run.error)" class="mt-1 space-y-1">
        <li v-for="run in running.runs" :key="run.suite" class="text-base-content/80">
          <span class="font-mono">{{ run.suite }}</span>
          <span v-if="run.error" class="text-error"> — {{ run.error }}</span>
          <ul v-if="(run.failures || []).length" class="pl-4">
            <li v-for="failure in run.failures.slice(0, 8)" :key="failure.id" class="text-error font-mono">
              {{ failure.id }} <span class="text-base-content/50">{{ failure.status }}</span>
            </li>
          </ul>
        </li>
      </ul>
    </div>

    <!-- Test tree ----------------------------------------------------------->
    <div class="flex-1 min-h-0 overflow-auto">
      <div v-if="!inventory" class="p-6 text-sm text-base-content/50 flex items-center gap-2">
        <span class="loading loading-spinner loading-sm"></span> Loading the tests…
      </div>
      <div v-else-if="!filteredFiles.length" class="p-6 text-sm text-base-content/50">
        No test file matches. A run can still target a folder that has no test yet.
      </div>
      <template v-else>
        <div v-for="group in groupedFiles" :key="group.folder" class="border-b border-base-200">
          <div class="flex items-center gap-2 px-3 py-1.5 bg-base-200/40">
            <button class="btn btn-ghost btn-xs px-1" @click="toggle(group.folder)">
              <i :class="isOpen(group.folder) ? 'fa-solid fa-chevron-down' : 'fa-solid fa-chevron-right'"></i>
            </button>
            <i class="fa-solid fa-folder text-warning text-xs"></i>
            <span class="font-mono text-xs truncate">{{ group.folder }}</span>
            <span class="text-xs text-base-content/50">
              {{ group.items.length }} file(s) · {{ group.tests }} test(s)
            </span>
            <button
              class="btn btn-ghost btn-xs ml-auto"
              :disabled="busy"
              :title="`Run every test in ${group.folder}`"
              @click="runGroup(group.folder)"
            >
              <i class="fa-solid fa-play"></i>
              Run group
            </button>
          </div>
          <div v-if="isOpen(group.folder)">
            <div
              v-for="file in group.items"
              :key="file.path"
              class="flex items-center gap-2 px-3 py-1 pl-10 hover:bg-base-200/40"
            >
              <i class="fa-solid fa-file-code text-base-content/40 text-xs"></i>
              <span class="font-mono text-xs truncate" :title="file.path">{{ file.name }}</span>
              <span v-if="file.tests !== null" class="badge badge-ghost badge-xs">{{ file.tests }} test(s)</span>
              <span v-if="file.suite" class="badge badge-outline badge-xs">{{ file.suite }}</span>
              <span v-if="!file.runnable" class="badge badge-warning badge-xs" title="The owning suite is not available">
                not runnable
              </span>
              <button
                class="btn btn-ghost btn-xs ml-auto"
                :disabled="busy || !file.runnable"
                :title="`Run ${file.path}`"
                @click="runFile(file)"
              >
                <i class="fa-solid fa-play"></i>
              </button>
            </div>
          </div>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.font-mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}
</style>
