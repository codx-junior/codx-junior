<script setup>
import { computed } from 'vue'
import { $storex } from '@/store'
import { openDesktopVoiceAssistant } from '@/utils/voice/openAssistant'

/**
 * Primary launcher for the codx-junior voice assistant.
 *
 * It lives in the left bar because the assistant is a workspace-level surface,
 * not a chat action: it must be reachable from every view. The artwork is the
 * small assistant badge from the product design (dark rounded square, brand
 * mark and voice waveform) so it reads as the same object as the call screen.
 */
const props = defineProps({
  isCollapsed: { type: Boolean, default: false }
})

const active = computed(() => $storex.voice?.session?.status === 'active')
const minimized = computed(() => Boolean($storex.voice?.minimized))
const label = computed(() => {
  if (active.value && minimized.value) return 'Resume Assistant'
  if (active.value) return 'Open Assistant'
  return 'Ask codx-junior'
})
const subtitle = computed(() => {
  if (active.value && minimized.value) return 'Call minimized — tap to resume'
  if (active.value) return 'In a call now'
  return 'Talk to your projects'
})

/**
 * Desktop launcher: on the desktop the assistant is EMBEDDED IN THE LEFT BAR by
 * default (a collapsed rail expands first), can be undocked into a floating
 * window over a still usable workspace, or moved to its own tab. The opener owns
 * that decision so this item, the panel chrome and the tab view never drift.
 */
function openAssistant() {
  return openDesktopVoiceAssistant($storex)
}
</script>

<template>
  <button
    type="button"
    data-ui="nav-assistant"
    class="assistant-launcher click group relative flex w-full items-center gap-3 rounded-xl border px-3 py-2.5 text-left transition-all duration-200"
    :class="[
      isCollapsed ? 'justify-center px-0' : '',
      active
        ? 'border-codx-primary/50 bg-codx-primary/15 shadow-lg shadow-codx-primary/20'
        : 'border-codx-primary/20 bg-gradient-to-r from-codx-primary/10 to-codx-secondary/5 hover:border-codx-primary/45 hover:from-codx-primary/20'
    ]"
    :title="isCollapsed ? label : ''"
    :aria-label="label"
    @click="openAssistant"
  >
    <span class="relative flex shrink-0 items-center justify-center">
      <img
        src="/assistant-icon.png"
        alt=""
        class="h-8 w-8 rounded-xl shadow-lg shadow-black/30 ring-1 ring-white/10"
        draggable="false"
      />
      <span
        v-if="active"
        class="absolute -right-0.5 -top-0.5 h-3 w-3 rounded-full border-2 border-base-100 bg-success"
      >
        <span class="absolute inset-0 animate-ping rounded-full bg-success/70"></span>
      </span>
    </span>

    <span v-if="!isCollapsed" class="min-w-0 flex-1">
      <span class="block truncate text-sm font-semibold text-base-content">Assistant</span>
      <span class="block truncate text-[10px] text-base-content/45">{{ subtitle }}</span>
    </span>

    <span
      v-if="active && !isCollapsed"
      class="inline-flex shrink-0 items-center gap-1 rounded-full bg-success/15 px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wide text-success"
    >
      <span class="h-1.5 w-1.5 rounded-full bg-success"></span>
      Live
    </span>
    <i
      v-else-if="!isCollapsed"
      class="fa-solid fa-wave-square shrink-0 text-xs text-codx-primary/55 transition-colors group-hover:text-codx-primary"
      aria-hidden="true"
    ></i>
  </button>
</template>
