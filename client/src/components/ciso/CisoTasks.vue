<script setup>
/**
 * CISO tasks: the work items generated from findings.
 *
 * Two things the security screen creates are real project chats, and both have
 * to be findable later instead of only existing in the board:
 *
 *   - **Create task** on a selection of findings → a remediation task (tag
 *     `ciso`, the affected files and an acceptance checklist);
 *   - **Ask CISO** on a selection of findings → a review conversation with the
 *     `ciso` profile.
 *
 * `GET /api/ciso/tasks` returns both kinds with their board, column, status and
 * the scan they came from. Opening a row never leaves the CISO view: the chat is
 * handed to the parent, which mounts it in the side panel exactly like a review
 * opened from the findings list.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { formatAge, formatDate } from './format'

const props = defineProps({
  api: { type: Object, default: null },
  /** Incremented by the parent after a task is created, to force a reload. */
  refreshKey: { type: Number, default: 0 }
})

const emit = defineEmits(['open-chat'])

const items = ref([])
const total = ref(0)
const counts = ref({ task: 0, review: 0 })
const kind = ref('all')
const query = ref('')
const includeArchived = ref(false)
const loading = ref(false)
const error = ref('')

let searchTimer = null

const KIND_FILTERS = [
  { id: 'all', label: 'All', icon: 'fa-solid fa-layer-group' },
  { id: 'task', label: 'Fix tasks', icon: 'fa-solid fa-list-check' },
  { id: 'review', label: 'Reviews', icon: 'fa-solid fa-comments' }
]

const hasItems = computed(() => items.value.length > 0)

function errorMessage(ex) {
  return ex?.response?.data?.detail || ex?.message || String(ex)
}

function kindLabel(item) {
  return item?.kind === 'task' ? 'Task' : 'Review'
}

function kindClass(item) {
  return item?.kind === 'task' ? 'badge-primary' : 'badge-info'
}

function priorityClass(priority) {
  switch (String(priority || '').toLowerCase()) {
    case 'high':
      return 'badge-error'
    case 'medium':
      return 'badge-warning'
    case 'low':
      return 'badge-ghost'
    default:
      return 'badge-ghost'
  }
}

function destination(item) {
  const parts = [item?.board, item?.column].filter(Boolean)
  return parts.length ? parts.join(' / ') : '—'
}

function scanLabel(item) {
  return item?.scan_id || ''
}

async function load({ silent = false } = {}) {
  if (!props.api) return
  if (!silent) loading.value = true
  error.value = ''
  try {
    const payload = await props.api.ciso.tasks({
      kind: kind.value,
      query: query.value.trim(),
      includeArchived: includeArchived.value
    })
    items.value = payload?.items || []
    total.value = payload?.total || 0
    counts.value = payload?.counts || { task: 0, review: 0 }
  } catch (ex) {
    if (!silent) error.value = errorMessage(ex)
  } finally {
    if (!silent) loading.value = false
  }
}

function selectKind(next) {
  if (kind.value === next) return
  kind.value = next
  load()
}

function onSearchInput() {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => load(), 300)
}

function open(item) {
  if (!item?.id) return
  emit('open-chat', {
    id: item.id,
    name: item.name,
    owner_project_id: item.owner_project_id,
    project_id: item.project_id
  })
}

watch(() => props.refreshKey, () => load({ silent: true }))
watch(() => props.api, () => load())

onMounted(() => load())
</script>

<template>
  <div class="flex flex-col gap-2">
    <div class="flex flex-col gap-2 sm:flex-row sm:items-center">
      <div role="tablist" class="tabs tabs-boxed tabs-xs bg-base-200/60 p-1">
        <button
          v-for="filter in KIND_FILTERS"
          :key="filter.id"
          role="tab"
          class="tab gap-1.5"
          :class="{ 'tab-active': kind === filter.id }"
          :aria-selected="kind === filter.id"
          @click="selectKind(filter.id)"
        >
          <i :class="filter.icon"></i>
          <span>{{ filter.label }}</span>
          <span v-if="filter.id === 'task'" class="badge badge-xs">{{ counts.task || 0 }}</span>
          <span v-else-if="filter.id === 'review'" class="badge badge-xs">{{ counts.review || 0 }}</span>
        </button>
      </div>

      <div class="flex items-center gap-2 sm:ml-auto">
        <label class="input input-xs input-bordered flex items-center gap-1.5 w-full sm:w-56">
          <i class="fa-solid fa-magnifying-glass text-base-content/50"></i>
          <input
            v-model="query"
            type="search"
            class="grow"
            placeholder="Name, file, scan or tag"
            @input="onSearchInput"
          />
        </label>
        <label class="label cursor-pointer gap-1.5 py-0" title="Include archived (compressed) tasks">
          <input v-model="includeArchived" type="checkbox" class="checkbox checkbox-xs" @change="load()" />
          <span class="label-text text-[11px]">Archived</span>
        </label>
        <button class="btn btn-xs btn-ghost px-1.5" :disabled="loading" title="Refresh" @click="load()">
          <i class="fa-solid fa-rotate" :class="{ 'animate-spin': loading }"></i>
        </button>
      </div>
    </div>

    <p class="text-xs text-base-content/60">
      Tasks and reviews created from the findings of this project. Select findings in
      <strong>Findings</strong> and use <strong>Create task</strong> to fix them or <strong>Ask CISO</strong>
      to analyse them; both appear here and open without leaving the security screen.
    </p>

    <div v-if="error" class="alert alert-error text-sm py-2">
      <i class="fa-solid fa-triangle-exclamation"></i>
      <span class="flex-1">{{ error }}</span>
      <button class="btn btn-xs btn-ghost" @click="error = ''"><i class="fa-solid fa-xmark"></i></button>
    </div>

    <div v-if="loading && !hasItems" class="flex items-center gap-2 text-sm text-base-content/60 py-6">
      <span class="loading loading-spinner loading-sm"></span> Loading CISO work items…
    </div>

    <div
      v-else-if="!hasItems"
      class="rounded-box border border-base-300 bg-base-200/40 p-6 text-center text-sm text-base-content/60"
    >
      <i class="fa-solid fa-clipboard-list text-2xl mb-2 block"></i>
      <p v-if="query || kind !== 'all'">No work item matches this filter.</p>
      <p v-else>
        No task has been created from a finding yet. Open <strong>Findings</strong>, select the issues and
        create a task (or ask the CISO to analyse them).
      </p>
    </div>

    <div v-else class="flex flex-col gap-1.5">
      <div class="flex items-center justify-between text-[11px] text-base-content/50 px-1">
        <span>{{ total }} work item(s)</span>
        <span v-if="loading">refreshing…</span>
      </div>

      <button
        v-for="item in items"
        :key="item.id"
        class="text-left rounded-box border border-base-300 bg-base-100 hover:border-primary/60 hover:bg-base-200/60 transition p-2 flex flex-col gap-1 min-w-0"
        :title="`Open ${item.name || 'work item'}`"
        @click="open(item)"
      >
        <div class="flex items-center gap-1.5 flex-wrap min-w-0">
          <span class="badge badge-sm" :class="kindClass(item)">
            <i :class="item.kind === 'task' ? 'fa-solid fa-list-check' : 'fa-solid fa-comments'" class="mr-1"></i>
            {{ kindLabel(item) }}
          </span>
          <span class="text-sm font-semibold truncate min-w-0">{{ item.name || 'Untitled' }}</span>
          <span v-if="item.priority" class="badge badge-xs" :class="priorityClass(item.priority)">
            {{ item.priority }}
          </span>
          <span v-if="item.status" class="badge badge-xs badge-ghost">{{ item.status }}</span>
          <span v-if="item.process_state && item.process_state !== 'idle'" class="badge badge-xs badge-info">
            {{ item.process_state }}
          </span>
          <span class="ml-auto text-[11px] text-base-content/50 whitespace-nowrap">
            {{ formatAge(item.updated_at) }}
          </span>
        </div>

        <div class="flex items-center gap-2 flex-wrap text-[11px] text-base-content/60 min-w-0">
          <span class="font-mono truncate">{{ destination(item) }}</span>
          <span v-if="scanLabel(item)" class="badge badge-xs badge-outline font-mono">{{ scanLabel(item) }}</span>
          <span v-if="item.files?.length" :title="item.files.join('\n')">
            <i class="fa-regular fa-file-code mr-1"></i>{{ item.files.length }} file(s)
          </span>
          <span v-if="item.progress" :title="`${item.progress}% done`">
            <i class="fa-solid fa-bars-progress mr-1"></i>{{ item.progress }}%
          </span>
          <span class="truncate" :title="formatDate(item.updated_at)">
            <i class="fa-regular fa-clock mr-1"></i>{{ formatDate(item.created_at) }}
          </span>
          <span class="ml-auto text-primary whitespace-nowrap">
            Open <i class="fa-solid fa-arrow-right ml-0.5"></i>
          </span>
        </div>

        <p v-if="item.last_message" class="text-[11px] text-base-content/50 truncate">
          <i class="fa-solid fa-comment-dots mr-1"></i>{{ item.last_message }}
        </p>
      </button>
    </div>
  </div>
</template>
