<script>
import Chat from '@/components/chat/Chat.vue'

/**
 * Settings assistant.
 *
 * A floating button the settings screens mount: it opens a chat with the
 * codx-junior assistant plus the list of settings changes waiting for the
 * user's approval.
 *
 * The gate lives in the API, not here: the model can only *propose* a change
 * (`settings_propose`), and the settings are written when the user clicks
 * Apply, which calls `POST /api/settings-assistant/changes/{id}/apply`.
 */
export default {
  name: 'SettingsAssistant',
  components: { Chat },
  props: {
    // 'global' (installation settings) or 'project' (this project's settings)
    scope: { type: String, default: 'global' },
    // How often the pending proposals are refreshed while the panel is open.
    pollMs: { type: Number, default: 3000 }
  },
  emits: ['applied'],
  data() {
    return {
      open: false,
      chat: null,
      changes: [],
      // Field documentation of the settings model, so a proposed entry can show
      // the type and the meaning of the field it touches.
      schema: null,
      error: '',
      busy: '',
      timer: null
    }
  },
  computed: {
    scopeLabel() {
      return this.scope === 'project' ? 'Project settings' : 'Global settings'
    },
    intro() {
      return [
        `I am the codx-junior settings assistant for the ${this.scope} settings.`,
        '',
        'Ask me anything about these settings: I read the current values before answering.',
        'When you ask for a change I prepare a proposal — it appears above with',
        '**Apply** / **Discard**, and nothing is written until you approve it.'
      ].join('\n')
    }
  },
  beforeUnmount() {
    this.stopPolling()
  },
  methods: {
    toggle() {
      this.open = !this.open
      if (this.open) {
        this.onOpen()
      } else {
        this.stopPolling()
      }
    },
    close() {
      this.open = false
      this.stopPolling()
    },
    async onOpen() {
      await this.ensureChat()
      await this.loadSchema()
      await this.loadChanges()
      this.startPolling()
    },
    /**
     * One chat per panel, created on first open. The chat is bound to the
     * `codx-junior-settings` profile and declares its CONTEXT in meta_data:
     * the API turns that context into a hard tool allowlist, so this chat can
     * read the settings and propose changes but never run shell, git or file
     * tools — whatever profile the client sends. See
     * `api/codx/junior/chat/chat_context.py`.
     */
    async ensureChat() {
      if (this.chat?.id) return
      const base = {
        mode: 'chat',
        name: `Settings assistant · ${this.scope}`,
        meta_data: { context: 'settings' },
        messages: [{ role: 'assistant', content: this.intro }]
      }
      try {
        this.chat = await this.$storex.chats.createNewChat({
          ...base,
          profiles: ['codx-junior-settings']
        })
      } catch (error) {
        this.chat = await this.$storex.chats.createNewChat(base)
      }
    },
    async loadChanges() {
      try {
        const changes = await this.$storex.api.get(`/api/settings-assistant/changes?scope=${this.scope}`)
        this.changes = Array.isArray(changes) ? changes : []
        this.error = ''
      } catch (error) {
        this.error = error?.detail || error?.message || 'Cannot load the pending changes.'
      }
    },
    /**
     * Field documentation of the settings model (`GET /api/settings-assistant/schema`).
     * It is only help: when it cannot be loaded the panel keeps working.
     */
    async loadSchema() {
      if (this.schema) return
      try {
        this.schema = await this.$storex.api.get(
          `/api/settings-assistant/schema?scope=${this.scope}`
        )
      } catch (error) {
        this.schema = null
      }
    },
    /**
     * Resolve a dotted entry path (``ai_models.tool_timeout_seconds``) against the
     * schema and return its type and meaning, or '' when the field is unknown.
     */
    fieldHelp(path) {
      const fields = this.schema?.fields
      if (!fields || !path) return ''
      let entries = fields
      let found = null
      const parts = String(path).replace(/\[(\d+)\]/g, '').split('.').filter(Boolean)
      for (const part of parts) {
        found = (entries || []).find((entry) => entry.name === part)
        if (!found) return ''
        entries = found.fields || []
      }
      return [found?.type, found?.description].filter(Boolean).join(' · ')
    },
    async applyChange(change) {
      this.busy = change.id
      try {
        await this.$storex.api.post(`/api/settings-assistant/changes/${change.id}/apply`)
        this.$ui.addNotification({ text: 'Settings applied' })
        await this.loadChanges()
        this.$emit('applied', change)
      } catch (error) {
        this.error = error?.detail || error?.message || 'The change could not be applied.'
        this.$ui.addNotification({ text: this.error, type: 'error' })
      } finally {
        this.busy = ''
      }
    },
    async discardChange(change) {
      this.busy = change.id
      try {
        await this.$storex.api.post(`/api/settings-assistant/changes/${change.id}/discard`)
        await this.loadChanges()
      } catch (error) {
        this.error = error?.detail || error?.message || 'The change could not be discarded.'
      } finally {
        this.busy = ''
      }
    },
    startPolling() {
      this.stopPolling()
      this.timer = setInterval(() => {
        if (this.open && !this.busy) this.loadChanges()
      }, Math.max(1000, this.pollMs))
    },
    stopPolling() {
      if (this.timer) {
        clearInterval(this.timer)
        this.timer = null
      }
    },
    renderValue(value) {
      if (value === null || value === undefined) return '—'
      if (typeof value === 'string') return value.length > 80 ? `${value.slice(0, 80)}…` : value
      const text = JSON.stringify(value)
      return text && text.length > 80 ? `${text.slice(0, 80)}…` : text
    }
  }
}
</script>

<template>
  <div>
    <!-- Trigger: one floating button, so a settings screen only mounts the
         component and never has to own its state. -->
    <button
      type="button"
      class="btn btn-sm btn-primary btn-circle fixed bottom-6 right-6 z-40 shadow-lg"
      :title="`Ask the codx-junior assistant about the ${scope} settings`"
      :aria-label="`Open the settings assistant (${scopeLabel})`"
      @click="toggle"
    >
      <i class="fa-solid fa-wand-magic-sparkles"></i>
    </button>

    <div v-if="open" class="fixed inset-0 z-50 flex justify-end">
      <div class="absolute inset-0 bg-black/40" @click="close"></div>

      <aside class="relative flex flex-col h-full w-full max-w-md bg-base-100 shadow-2xl">
        <header class="flex items-center gap-2 px-4 py-3 border-b border-base-content/10 shrink-0">
          <i class="fa-solid fa-wand-magic-sparkles text-primary text-sm"></i>
          <div class="min-w-0 flex-1">
            <h3 class="text-sm font-semibold truncate">{{ scopeLabel }} assistant</h3>
            <p class="text-[11px] text-base-content/60 truncate">
              Changes wait for your approval
            </p>
          </div>
          <button class="btn btn-ghost btn-xs btn-circle" title="Close" @click="close">
            <i class="fa-solid fa-xmark text-xs"></i>
          </button>
        </header>

        <!-- Proposals: nothing here has been written yet. -->
        <div v-if="changes.length" class="shrink-0 max-h-72 overflow-y-auto border-b border-base-content/10 p-3 space-y-2">
          <div
            v-for="change in changes"
            :key="change.id"
            class="rounded-lg border border-warning/40 bg-warning/10 p-2 text-xs"
          >
            <div class="flex items-center gap-2 mb-1">
              <i class="fa-solid fa-clock-rotate-left text-warning"></i>
              <span class="font-semibold">Pending approval</span>
              <span class="text-base-content/50 ml-auto">{{ change.id }}</span>
            </div>
            <p v-if="change.reason" class="text-base-content/70 mb-1">{{ change.reason }}</p>
            <ul class="space-y-1 mb-2">
              <li v-for="entry in change.entries" :key="entry.path" class="font-mono text-[11px] break-all">
                <span class="text-base-content/60">{{ entry.path || '(whole settings)' }}:</span>
                {{ renderValue(entry.before) }} → <strong>{{ renderValue(entry.after) }}</strong>
                <span
                  v-if="fieldHelp(entry.path)"
                  class="block font-sans text-[10px] text-base-content/50"
                >
                  <i class="fa-solid fa-circle-info mr-1"></i>{{ fieldHelp(entry.path) }}
                </span>
              </li>
            </ul>
            <div class="flex gap-2">
              <button
                class="btn btn-xs btn-success"
                :disabled="busy === change.id"
                @click="applyChange(change)"
              >
                <i class="fa-solid fa-check"></i> Apply
              </button>
              <button
                class="btn btn-xs btn-ghost"
                :disabled="busy === change.id"
                @click="discardChange(change)"
              >
                Discard
              </button>
            </div>
          </div>
        </div>

        <p v-if="error" class="text-xs text-error px-3 py-2 shrink-0">{{ error }}</p>

        <div class="flex-1 min-h-0 overflow-hidden">
          <Chat v-if="chat" :key="chat.id" :chat="chat" :showHidden="false" context="settings" class="h-full" />
          <div v-else class="h-full flex items-center justify-center text-base-content/50 text-sm">
            <i class="fa-solid fa-spinner fa-spin mr-2"></i> Opening the assistant…
          </div>
        </div>
      </aside>
    </div>
  </div>
</template>
