<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { taskLinkMeta } from '@/utils/taskLinkMeta'

// ─────────────────────────────────────────────────────────────────────────────
// One task LINK: a codx-junior task shown as a chip the user can click.
//
//   ▤ Fix the login   [In progress]   last message 5m ago
//
// Three behaviours, one component:
//   • clicking it navigates to the task (the parent decides HOW, via `open`);
//   • it says how the task is doing (status) and when it moved last;
//   • it stays honest: the parent re-reads the section when the task/board
//     events arrive, and the internal clock re-computes the "from now" label,
//     so the chip never shows a frozen "3m ago" from an hour ago.
// ─────────────────────────────────────────────────────────────────────────────

const props = defineProps({
  /** Resource payload of GET /api/channels/{id} (kind 'task' or 'chat'). */
  resource: { type: Object, required: true }
})

const emit = defineEmits(['open'])

// The relative label is derived from the current clock: tick it slowly.
const REFRESH_MS = 30000
const now = ref(Date.now())
let ticker = null

onMounted(() => {
  ticker = setInterval(() => { now.value = Date.now() }, REFRESH_MS)
})
onBeforeUnmount(() => {
  if (ticker) clearInterval(ticker)
  ticker = null
})

const meta = computed(() => taskLinkMeta(props.resource, now.value))

function open() {
  emit('open', props.resource)
}
</script>

<template>
  <button
    type="button"
    data-ui="task-link"
    class="flex min-w-0 items-center gap-1.5 rounded-lg bg-base-content/5 px-1.5 py-0.5 text-[11px] text-base-content/80 transition-colors hover:bg-primary/10 hover:text-primary"
    :title="meta.missing ? `Task ${meta.target} (not found)` : `${meta.label} — open the task`"
    @click="open"
  >
    <i :class="meta.icon" class="text-[10px] text-primary/70" aria-hidden="true"></i>
    <span class="truncate max-w-[160px] font-medium">{{ meta.label }}</span>
    <span
      v-if="!meta.missing"
      class="badge badge-xs border-none"
      :class="meta.statusTone"
    >{{ meta.statusLabel }}</span>
    <span v-else class="text-[10px] text-warning">not found</span>
    <span v-if="meta.lastMessageLabel" class="whitespace-nowrap text-[10px] text-base-content/45">
      {{ meta.lastMessageLabel }}
    </span>
  </button>
</template>
