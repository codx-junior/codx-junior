<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { $storex } from '@/store'
import { MOBILE_TABS } from '@/config/mobile'
import { openVoiceAssistant } from '@/utils/voice/openAssistant'

const route = useRoute()
const router = useRouter()

const menuOpen = computed(() => $storex.ui.mobileMenuOpen)
const tabs = computed(() => MOBILE_TABS)
// The Assistant tab has no route: it is "selected" while a call is live, which
// is also when tapping it has to resume that call instead of starting another.
const voiceActive = computed(() => $storex.voice?.session?.status === 'active')

const activeTab = computed(() => {
  if (menuOpen.value) return 'more'
  const explicit = route.meta?.mobile?.tab
  if (explicit) return explicit
  const name = route.name
  if (name === 'home' || name === 'root') return 'home'
  // Harness is the chat tab: its sessions and every task chat highlight it.
  // The legacy chat list is no longer a tab, so it falls back to More.
  if (name === 'harness-mode' || name === 'chat' || name === 'chat-workspace' || name === 'new-chat') return 'harness'
  if (name === 'chats') return 'more'
  if (name === 'tasks' || name === 'kanban') return 'tasks'
  return 'more'
})

function tabClass(tab) {
  // Live call wins over the route: the footer must show that the microphone is
  // busy and that the tap resumes the conversation.
  if (tab.action === 'voice') return voiceActive.value ? 'text-success' : 'text-base-content/50'
  return activeTab.value === tab.key ? 'text-primary' : 'text-base-content/50'
}

function tabImageClass(tab) {
  // The logo is full colour, so the call state is shown with opacity: dimmed
  // when idle, full strength (plus the live dot) while a call is running.
  if (tab.action === 'voice') return voiceActive.value ? 'opacity-100' : 'opacity-70'
  return ''
}

function tabAriaLabel(tab) {
  if (tab.action === 'voice' && voiceActive.value) return 'Assistant on a call, tap to resume'
  return tab.label
}

function select(tab) {
  if (tab.action === 'menu') {
    $storex.ui.openMobileMenu()
    return
  }
  // Voice assistant: no route to push. Same contract as the launcher card in
  // the More sheet — resume the live call, otherwise open the assistant chat.
  if (tab.action === 'voice') {
    $storex.ui.closeMobileMenu()
    void openVoiceAssistant($storex)
    return
  }
  // Tapping the tab you are already on is a no-op instead of a redundant
  // route push (which would add history entries and re-mount the screen).
  if (route.meta?.mobile?.tab === tab.key && route.name === tab.route?.name) return
  $storex.ui.closeMobileMenu()
  router.push(tab.route)
}
</script>

<template>
  <nav
    class="mobile-tabbar relative z-30 shrink-0 border-t border-base-content/10 bg-base-200/95 backdrop-blur-md"
    aria-label="Primary navigation"
    role="tablist"
  >
    <div class="safe-area-bottom">
      <div
        class="grid h-[3.75rem]"
        :style="{ gridTemplateColumns: `repeat(${tabs.length}, minmax(0, 1fr))` }"
      >
        <button
          v-for="tab in tabs"
          :key="tab.key"
          type="button"
          role="tab"
          class="relative flex min-w-0 flex-col items-center justify-center gap-0.5 px-1 transition-colors duration-150 active:bg-base-content/5"
          :class="tabClass(tab)"
          :aria-selected="activeTab === tab.key"
          :aria-label="tabAriaLabel(tab)"
          :data-tab="tab.key"
          @click="select(tab)"
        >
          <span
            class="absolute top-0 h-0.5 w-8 rounded-full bg-primary transition-opacity duration-150"
            :class="activeTab === tab.key ? 'opacity-100' : 'opacity-0'"
            aria-hidden="true"
          ></span>
          <span class="relative">
            <!-- The Assistant tab shows the product logo instead of a glyph, so
                 the footer entry matches the top bar and the call overlay. -->
            <img
              v-if="tab.image"
              :src="tab.image"
              alt=""
              class="-mt-2 h-8 w-8 rounded-[0.3rem] object-contain transition-opacity duration-150"
              :class="tabImageClass(tab)"
              draggable="false"
              aria-hidden="true"
            />
            <i v-else :class="tab.icon" class="text-[1.15rem] leading-none" aria-hidden="true"></i>
            <!-- Live dot while the call is open, so a minimized call is visible
                 from the footer instead of only inside the overlay. -->
            <span
              v-if="tab.action === 'voice' && voiceActive"
              class="absolute -right-1 -top-1 h-1.5 w-1.5 rounded-full bg-success"
              aria-hidden="true"
            ></span>
          </span>
          <span class="max-w-full truncate text-[10px] font-medium leading-none">{{ tab.label }}</span>
        </button>
      </div>
    </div>
  </nav>
</template>
