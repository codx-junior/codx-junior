<script setup>
import { computed } from 'vue'
import { $storex } from '@/store'
import VoiceCallOverlay from './VoiceCallOverlay.vue'
import { voicePlacementLabel } from '@/utils/voice/placement'

/**
 * The voice assistant as a DESKTOP TAB / dockview panel
 * (`config/apps.js` → the `assistant` app, opened by the panel chrome's
 * "Open in a tab" action and by the left bar launcher while placement is
 * `tab`).
 *
 * It is the SAME assistant as the docked and floating surfaces — same store,
 * same running call — only rendered inside its own work-area panel. Placement
 * decides who owns the live panel, so exactly one surface is interactive at a
 * time: when the assistant is docked in the left bar (or floating) this tab
 * says where it is and offers to bring it here instead of opening a second
 * panel that would fight for the microphone.
 */
const placement = computed(() => $storex.ui.voiceAssistantPlacement)
const isTab = computed(() => placement.value === 'tab')
const isOpen = computed(() => Boolean($storex.voice?.open))
const where = computed(() => voicePlacementLabel(placement.value))

function bringHere() {
  $storex.ui.openVoiceAssistantTab()
}

function dockIt() {
  $storex.ui.dockVoiceAssistant()
}
</script>

<template>
  <div class="flex h-full min-h-0 w-full flex-col bg-base-100" data-ui="voice-assistant-tab">
    <VoiceCallOverlay v-if="isTab && isOpen" variant="tab" />

    <div
      v-else
      class="flex h-full flex-col items-center justify-center gap-3 p-8 text-center"
      data-ui="voice-assistant-tab-away"
    >
      <img
        src="/assistant-orb.png"
        alt=""
        class="h-16 w-16 rounded-2xl object-cover ring-1 ring-codx-primary/30"
        draggable="false"
      />
      <p class="max-w-sm text-sm text-base-content/70">
        The codx-junior assistant is {{ where }}.
      </p>
      <div class="flex flex-wrap items-center justify-center gap-2">
        <button class="btn btn-primary btn-sm" data-ui="voice-tab-bring" @click="bringHere">
          <i class="fa-regular fa-window-restore"></i> Bring it here
        </button>
        <button class="btn btn-ghost btn-sm" @click="dockIt">
          <i class="fa-solid fa-table-columns"></i> Dock it in the left bar
        </button>
      </div>
    </div>
  </div>
</template>
