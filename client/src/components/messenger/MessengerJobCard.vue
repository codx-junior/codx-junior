<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'

// ─────────────────────────────────────────────────────────────────────────────
// Indicator of one BACKGROUND TASK delegated from a Messenger channel.
//
// A channel is a group conversation: a long request is not answered in line,
// it becomes a task of the board so the channel keeps working. This card is
// rendered in place of the message body when the message carries
// `meta_data.channel_job` (see `codx/junior/channels/jobs.py`):
//
//   ⏳ job 1a2b3c — queued    →  🔄 running  →  ✅ finished / ⚠️ failed
//
// Clicking it opens the delegated task chat, where the whole conversation and
// the final answer live.
// ─────────────────────────────────────────────────────────────────────────────

const props = defineProps({
  job: { type: Object, required: true }
})

const router = useRouter()

const STATUS = {
  queued: { icon: 'fa-solid fa-hourglass-half', label: 'Queued', cls: 'badge-ghost', spin: false },
  running: { icon: 'fa-solid fa-circle-notch', label: 'In progress', cls: 'badge-primary', spin: true },
  done: { icon: 'fa-solid fa-circle-check', label: 'Finished', cls: 'badge-success', spin: false },
  error: { icon: 'fa-solid fa-triangle-exclamation', label: 'Failed', cls: 'badge-error', spin: false }
}

const status = computed(() => STATUS[props.job?.status] || STATUS.queued)
const jobId = computed(() => String(props.job?.id || ''))
const taskId = computed(() => String(props.job?.task_id || ''))
const prompt = computed(() => {
  const text = String(props.job?.prompt || '').replace(/\s+/g, ' ').trim()
  return text.length > 180 ? `${text.slice(0, 179)}…` : text
})
const result = computed(() => String(props.job?.result || '').trim())
const error = computed(() => String(props.job?.error || '').trim())
const finished = computed(() => ['done', 'error'].includes(props.job?.status))

// The delegated work lives in its own chat: opening it shows the full
// conversation and the final answer, never a truncated copy.
function openTask() {
  if (!taskId.value) return
  router.push({
    name: 'chat',
    params: {
      chatId: taskId.value,
      chatName: String(props.job?.chat_name || 'background task').slice(0, 40)
    }
  })
}
</script>

<template>
  <div
    class="my-1 rounded-lg border border-base-content/15 bg-base-200/60 px-3 py-2 text-xs"
    :class="finished ? 'cursor-pointer hover:bg-base-200' : ''"
    :role="finished ? 'button' : ''"
    @click="finished ? openTask() : null"
  >
    <div class="flex items-center gap-2">
      <i :class="[status.icon, status.spin ? 'animate-spin' : '']" aria-hidden="true"></i>
      <span class="font-semibold">Background task</span>
      <code class="rounded bg-base-content/10 px-1 text-[11px]">{{ jobId }}</code>
      <span class="badge badge-xs" :class="status.cls">{{ status.label }}</span>
      <span
        v-if="finished && taskId"
        class="ml-auto inline-flex items-center gap-1 text-base-content/60"
      >
        Open result
        <i class="fa-solid fa-arrow-up-right-from-square text-[10px]" aria-hidden="true"></i>
      </span>
    </div>

    <p v-if="prompt" class="mt-1 text-base-content/70">{{ prompt }}</p>

    <p v-if="!finished" class="mt-1 text-base-content/50">
      The channel keeps working: you can keep talking while this task runs.
    </p>

    <div v-else-if="result" class="mt-2 max-h-64 overflow-auto whitespace-pre-wrap border-t border-base-content/10 pt-2">
      {{ result }}
    </div>
    <p v-else-if="error" class="mt-2 text-error whitespace-pre-wrap">{{ error }}</p>
  </div>
</template>
