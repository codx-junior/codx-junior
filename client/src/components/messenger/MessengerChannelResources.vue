<template>
  <section class="shrink-0 border-b border-base-content/10 bg-base-200/50" data-ui="channel-resources">
    <!-- Header: always visible, it is the handle of the section -->
    <header class="flex items-center gap-2 px-3 py-1.5">
      <button
        type="button"
        class="flex items-center gap-2 min-w-0 flex-1 text-left rounded-lg px-1 py-1 hover:bg-base-content/5 transition-colors"
        :aria-expanded="expanded ? 'true' : 'false'"
        title="Channel summary and linked resources"
        @click="expanded = !expanded"
      >
        <i class="fas fa-bookmark text-primary text-[11px]"></i>
        <span class="text-[11px] font-semibold uppercase tracking-wider text-base-content/60">Overview</span>
        <span v-if="resources.length" class="badge badge-xs bg-primary/15 text-primary border-none">{{ resources.length }}</span>
        <span v-if="summary.stale" class="text-[10px] text-warning" title="The channel moved on after this summary">outdated</span>
        <i :class="expanded ? 'fas fa-chevron-up' : 'fas fa-chevron-down'" class="ml-auto text-[10px] text-base-content/40"></i>
      </button>

      <button
        type="button"
        class="w-7 h-7 flex items-center justify-center rounded-lg text-base-content/50 hover:text-primary hover:bg-primary/10 transition-colors"
        title="Start a meeting in this channel"
        :disabled="startingMeet"
        @click="startMeeting"
      >
        <span v-if="startingMeet" class="loading loading-spinner loading-xs"></span>
        <i v-else class="fas fa-video text-xs"></i>
      </button>
      <button
        type="button"
        class="w-7 h-7 flex items-center justify-center rounded-lg text-base-content/50 hover:text-primary hover:bg-primary/10 transition-colors"
        title="Link a resource to this channel"
        @click="toggleAdd"
      >
        <i class="fas fa-plus text-xs"></i>
      </button>
    </header>

    <div v-if="expanded" class="px-3 pb-3 flex flex-col gap-2">
      <p v-if="error" class="text-[11px] text-error">{{ error }}</p>

      <!-- ── Summary ── -->
      <div class="rounded-xl border border-base-content/10 bg-base-100 px-3 py-2">
        <div class="flex items-center gap-2 mb-1">
          <span class="text-[10px] uppercase tracking-wider font-semibold text-base-content/50">Summary</span>
          <span
            v-if="summary.source"
            class="badge badge-xs border-none"
            :class="summary.source === 'auto' ? 'bg-base-content/10 text-base-content/60' : 'bg-primary/15 text-primary'"
            :title="summaryTitle"
          >{{ summaryLabel }}</span>
          <span v-if="summary.updated_at" class="text-[10px] text-base-content/40 ml-auto">{{ shortTime(summary.updated_at) }}</span>
          <button
            class="w-6 h-6 flex items-center justify-center rounded-md text-base-content/40 hover:text-primary hover:bg-primary/10 transition-colors"
            :title="summary.source === 'auto' ? 'Regenerate the summary' : 'Replace the written summary'"
            @click="refreshSummary"
          >
            <i class="fas fa-rotate text-[10px]"></i>
          </button>
          <button
            class="w-6 h-6 flex items-center justify-center rounded-md text-base-content/40 hover:text-primary hover:bg-primary/10 transition-colors"
            :title="editing ? 'Cancel' : 'Write the summary'"
            @click="editing ? cancelEdit() : startEdit()"
          >
            <i :class="editing ? 'fas fa-xmark' : 'fas fa-pen'" class="text-[10px]"></i>
          </button>
        </div>

        <textarea
          v-if="editing"
          v-model="draft"
          rows="4"
          class="w-full bg-base-content/5 border border-base-content/15 rounded-lg px-2 py-1.5 text-xs text-base-content outline-none focus:border-primary/50 resize-y"
          placeholder="What is this channel about? Decisions, open questions…"
          @keydown.esc="cancelEdit"
        ></textarea>
        <div v-if="editing" class="flex items-center justify-end gap-2 mt-1">
          <button class="btn btn-xs" @click="cancelEdit">Cancel</button>
          <button class="btn btn-xs btn-primary" :disabled="saving" @click="saveSummary">
            <span v-if="saving" class="loading loading-spinner loading-xs"></span>
            <span v-else>Save summary</span>
          </button>
        </div>
        <Document v-else class="text-xs text-base-content/80 leading-relaxed" :content="summary.text || 'No summary yet.'" />
      </div>

      <!-- ── Linked resources (same section as the summary) ── -->
      <div class="flex flex-wrap items-center gap-1.5">
        <div
          v-for="resource in resources"
          :key="resource.id"
          class="group flex items-center gap-1.5 pl-2 pr-1 py-1 rounded-lg border border-base-content/10 bg-base-100 hover:border-primary/40 transition-colors max-w-full"
        >
          <TaskLink
            v-if="isTaskResource(resource)"
            :resource="resource"
            @open="openResource(resource)"
          />
          <button
            v-else
            type="button"
            class="flex items-center gap-1.5 min-w-0 text-[11px] text-base-content/80 hover:text-primary"
            :title="resource.target"
            @click="openResource(resource)"
          >
            <i :class="resource.icon" class="text-[10px] text-primary/70"></i>
            <span class="truncate max-w-[180px]">{{ resource.label }}</span>
          </button>
          <button
            type="button"
            class="w-5 h-5 flex items-center justify-center rounded-md text-base-content/25 group-hover:text-base-content/50 hover:!text-error hover:bg-error/10 transition-colors"
            title="Unlink from this channel"
            @click="unlinkResource(resource)"
          >
            <i class="fas fa-xmark text-[9px]"></i>
          </button>
        </div>
        <button
          v-if="!resources.length"
          type="button"
          class="text-[11px] text-base-content/40 hover:text-primary"
          @click="toggleAdd"
        >No resources pinned — link a file, a URL or a codx-junior resource.</button>
      </div>

      <!-- ── Link a resource ── -->
      <div v-if="addOpen" class="rounded-xl border border-primary/20 bg-base-100 px-3 py-2 flex flex-col gap-2">
        <div class="flex flex-wrap items-center gap-1">
          <button
            v-for="entry in kinds"
            :key="entry.kind"
            type="button"
            class="flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] border transition-colors"
            :class="form.kind === entry.kind
              ? 'border-primary/50 bg-primary/15 text-primary'
              : 'border-base-content/10 text-base-content/60 hover:text-base-content'"
            @click="selectKind(entry.kind)"
          >
            <i :class="entry.icon" class="text-[10px]"></i>
            <span>{{ entry.kind }}</span>
          </button>
        </div>

        <div class="flex items-center gap-2">
          <input
            v-model="form.target"
            type="text"
            class="flex-1 bg-base-content/5 border border-base-content/15 rounded-lg px-2 py-1.5 text-xs text-base-content outline-none focus:border-primary/50"
            :placeholder="targetPlaceholder"
            @keydown.enter="addResource"
          />
          <button
            v-if="form.kind === 'file'"
            type="button"
            class="btn btn-xs"
            :title="pickerOpen ? 'Close the picker' : 'Browse the project'"
            @click="togglePicker"
          >
            <i class="fas fa-folder-open"></i>
          </button>
          <button class="btn btn-xs btn-primary" :disabled="!form.target.trim() || saving" @click="addResource">
            <span v-if="saving" class="loading loading-spinner loading-xs"></span>
            <span v-else>Pin</span>
          </button>
        </div>
        <input
          v-model="form.title"
          type="text"
          class="bg-base-content/5 border border-base-content/15 rounded-lg px-2 py-1.5 text-xs text-base-content outline-none focus:border-primary/50"
          placeholder="Label (optional)"
        />

        <!-- Compact project browser, only for files -->
        <div v-if="pickerOpen" class="rounded-lg border border-base-content/10 max-h-40 overflow-y-auto">
          <button
            v-if="picker.path"
            type="button"
            class="flex items-center gap-2 w-full px-2 py-1 text-[11px] text-base-content/60 hover:bg-base-content/5"
            @click="browse(parentPath)"
          >
            <i class="fas fa-arrow-turn-up text-[10px]"></i>
            <span>..</span>
          </button>
          <button
            v-for="entry in picker.items"
            :key="entry.path"
            type="button"
            class="flex items-center gap-2 w-full px-2 py-1 text-[11px] text-left hover:bg-base-content/5"
            @click="entry.is_dir ? browse(entry.path) : pickFile(entry.path)"
          >
            <i :class="entry.is_dir ? 'fas fa-folder text-warning/70' : 'fas fa-file-lines'" class="text-[10px]"></i>
            <span class="truncate">{{ entry.name }}</span>
          </button>
          <p v-if="picker.loading" class="px-2 py-1 text-[11px] text-base-content/40">Loading…</p>
          <p v-else-if="!picker.items.length" class="px-2 py-1 text-[11px] text-base-content/40">Empty folder</p>
        </div>
      </div>
    </div>
  </section>
</template>

<script>
import Document from '@/components/document/Document.vue'
import TaskLink from '@/components/tasks/TaskLink.vue'
import { TASK_LINK_KINDS } from '@/utils/taskLinkMeta'

// Live task links: a pinned task chip shows the state of the task, so the
// section follows the task/board socket events (and a slow clock for the "from
// now" label) instead of keeping the state it read when the channel opened.
const TASK_SOCKET_EVENTS = [
  'codx-junior-tasks',
  'codx-junior-task',
  'codx-junior-board',
  'codx-junior-chat-turns',
  'codx-junior-orchestration'
]
const LIVE_RELOAD_DELAY = 1200

/**
 * Channel section: the auto summary and the linked resources of a Messenger
 * channel, plus starting a meeting from it.
 *
 * It is the UI of `codx/junior/api/channels.py`, i.e. the same ChannelManager
 * the `channel_summary` / `channel_resources` / `channel_meeting` assistant
 * tools use: what the assistant pins appears here and vice versa.
 */
export default {
  name: 'MessengerChannelResources',
  components: { Document, TaskLink },
  props: {
    chat: { type: Object, default: null }
  },
  data() {
    return {
      expanded: false,
      loading: false,
      saving: false,
      startingMeet: false,
      error: '',
      summary: { text: '', source: '', updated_at: '', stale: false, stats: {} },
      resources: [],
      kinds: [],
      editing: false,
      draft: '',
      addOpen: false,
      pickerOpen: false,
      picker: { path: '', items: [], loading: false },
      form: { kind: 'file', target: '', title: '' },
      // Socket events the section currently follows (live task links).
      subscribedEvents: []
    }
  },
  computed: {
    api() {
      return this.$api || this.$storex?.api || this.$projects?.activeProject?.$api || null
    },
    summaryLabel() {
      if (this.summary.source === 'ai') return 'assistant'
      if (this.summary.source === 'user') return 'edited'
      return 'auto'
    },
    summaryTitle() {
      return this.summary.source === 'auto'
        ? 'Generated automatically from the channel activity'
        : 'Written by ' + (this.summary.source === 'ai' ? 'the assistant' : 'a user')
    },
    targetPlaceholder() {
      switch (this.form.kind) {
        case 'file': return 'Project path (src/main.py)'
        case 'url': return 'https://…'
        case 'chat': return 'Chat id'
        case 'task': return 'Task (chat) id'
        case 'board': return 'Board name'
        case 'calendar': return 'Calendar event id'
        case 'meet': return 'Meet id'
        case 'computer': return 'Computer session id'
        case 'workspace': return 'Workspace key'
        default: return 'Target'
      }
    },
    parentPath() {
      const path = this.picker.path || ''
      if (!path) return ''
      const parts = path.split('/').filter(Boolean)
      parts.pop()
      return parts.join('/')
    }
  },
  watch: {
    'chat.id': {
      immediate: true,
      handler() {
        this.reset()
        if (this.chat?.id) this.load()
      }
    }
  },
  mounted() {
    // The task links must react to the tasks they point at: subscribe once and
    // let the payload reload bring the new status / last message time in.
    this.subscribeTaskEvents()
  },
  beforeUnmount() {
    this.unsubscribeTaskEvents()
    clearTimeout(this._liveTimer)
    this._liveTimer = null
  },
  methods: {
    reset() {
      this.error = ''
      // Every channel starts collapsed, whatever the previous one was left at
      this.expanded = false
      this.editing = false
      this.draft = ''
      this.addOpen = false
      this.pickerOpen = false
      this.summary = { text: '', source: '', updated_at: '', stale: false, stats: {} }
      this.resources = []
    },

    async load() {
      if (!this.api?.channels?.get || !this.chat?.id) return
      this.loading = true
      try {
        const payload = await this.api.channels.get(this.chat.id)
        if (payload?.success === false) {
          this.error = payload.error || 'Could not load the channel section'
          return
        }
        this.apply(payload)
      } catch (err) {
        console.error('[ChannelResources] load error', err)
        this.error = 'Could not load the channel section'
      } finally {
        this.loading = false
      }
    },

    apply(payload) {
      if (!payload) return
      if (payload.summary) this.summary = payload.summary
      if (Array.isArray(payload.resources)) this.resources = payload.resources
      if (Array.isArray(payload.kinds)) this.kinds = payload.kinds
    },

    shortTime(value) {
      if (!value) return ''
      const text = String(value).replace('T', ' ')
      return text.slice(0, 16)
    },

    // ── summary ────────────────────────────────────────────────────────
    startEdit() {
      // The editor lives inside the collapsible body: reveal it before focusing.
      this.expanded = true
      this.draft = this.summary.text || ''
      this.editing = true
    },
    cancelEdit() {
      this.editing = false
      this.draft = ''
    },
    async saveSummary() {
      if (!this.api?.channels?.setSummary || !this.chat?.id) return
      this.saving = true
      this.error = ''
      try {
        const payload = await this.api.channels.setSummary(this.chat.id, this.draft)
        if (payload?.success === false) {
          this.error = payload.error || 'Could not save the summary'
          return
        }
        this.apply(payload)
        if (payload?.summary) this.summary = payload.summary
        this.editing = false
      } catch (err) {
        console.error('[ChannelResources] saveSummary error', err)
        this.error = 'Could not save the summary'
      } finally {
        this.saving = false
      }
    },
    async refreshSummary() {
      if (!this.api?.channels?.refreshSummary || !this.chat?.id) return
      this.saving = true
      this.error = ''
      try {
        const payload = await this.api.channels.refreshSummary(
          this.chat.id,
          this.summary.source !== 'auto'
        )
        if (payload?.success === false) {
          this.error = payload.error || 'Could not regenerate the summary'
          return
        }
        this.apply(payload)
        if (payload?.summary) this.summary = payload.summary
      } catch (err) {
        console.error('[ChannelResources] refreshSummary error', err)
        this.error = 'Could not regenerate the summary'
      } finally {
        this.saving = false
      }
    },

    // ── resources ──────────────────────────────────────────────────────
    // ── task links ─────────────────────────────────────────────────────
    // A pinned task is a LINK: its chip shows the status of the task and how
    // long ago its last message was written, so the section follows it.
    isTaskResource(resource) {
      return TASK_LINK_KINDS.includes(String(resource?.kind || '').toLowerCase())
    },
    subscribeTaskEvents() {
      const manager = this.api?.socket
      if (!manager || this.subscribedEvents.length) return false
      this.subscribedEvents = TASK_SOCKET_EVENTS.slice()
      this.subscribedEvents.forEach(event => manager.on(event, this.scheduleLiveReload))
      return true
    },
    unsubscribeTaskEvents() {
      const manager = this.api?.socket
      if (manager) this.subscribedEvents.forEach(event => manager.off(event))
      this.subscribedEvents = []
    },
    scheduleLiveReload() {
      // Debounced: one reload per burst of task events, never per token.
      clearTimeout(this._liveTimer)
      this._liveTimer = setTimeout(() => {
        this._liveTimer = null
        if (this.chat?.id) this.load()
      }, LIVE_RELOAD_DELAY)
    },

    toggleAdd() {
      this.addOpen = !this.addOpen
      // The link form lives in the collapsible body: open it with the section.
      if (this.addOpen) this.expanded = true
      if (!this.addOpen) this.pickerOpen = false
    },
    selectKind(kind) {
      this.form.kind = kind
      if (kind !== 'file') this.pickerOpen = false
    },
    async addResource() {
      const target = (this.form.target || '').trim()
      if (!target || !this.api?.channels?.link || !this.chat?.id) return
      this.saving = true
      this.error = ''
      try {
        const payload = await this.api.channels.link(this.chat.id, {
          kind: this.form.kind,
          target,
          title: (this.form.title || '').trim()
        })
        if (payload?.success === false) {
          this.error = payload.error || 'Could not pin the resource'
          return
        }
        this.apply(payload)
        this.form = { kind: this.form.kind, target: '', title: '' }
        this.addOpen = false
        this.pickerOpen = false
      } catch (err) {
        console.error('[ChannelResources] link error', err)
        this.error = 'Could not pin the resource'
      } finally {
        this.saving = false
      }
    },
    async unlinkResource(resource) {
      if (!resource?.id || !this.api?.channels?.unlink || !this.chat?.id) return
      try {
        const payload = await this.api.channels.unlink(this.chat.id, resource.id)
        if (payload?.success === false) {
          this.error = payload.error || 'Could not unlink the resource'
          return
        }
        this.apply(payload)
      } catch (err) {
        console.error('[ChannelResources] unlink error', err)
        this.error = 'Could not unlink the resource'
      }
    },
    openResource(resource) {
      const target = resource?.target || ''
      if (!target) return
      const ui = this.$storex?.ui
      try {
        switch (resource.kind) {
          case 'file':
            ui?.openFileViewer?.(target)
            break
          case 'url':
            window.open(target, '_blank', 'noopener')
            break
          case 'chat':
          case 'task':
            this.api?.chats?.loadChat
              ? ui?.openChat?.({ id: target })
              : ui?.openApp?.('tasks')
            break
          case 'board':
            ui?.openApp?.('tasks')
            break
          case 'calendar':
            ui?.openApp?.('calendar')
            break
          case 'meet':
            ui?.openMeet?.(target)
            break
          case 'computer':
            ui?.openApp?.('computer')
            break
          case 'workspace':
            ui?.openApp?.('workspaces')
            break
          default:
            ui?.addNotification?.({ text: target, type: 'info' })
        }
      } catch (err) {
        console.error('[ChannelResources] openResource error', err)
        ui?.addNotification?.({ text: target, type: 'info' })
      }
    },

    // ── project browser (files) ────────────────────────────────────────
    togglePicker() {
      this.pickerOpen = !this.pickerOpen
      if (this.pickerOpen) this.browse(this.picker.path || '')
    },
    async browse(path) {
      if (!this.api?.files?.list) return
      this.picker.loading = true
      const current = path || ''
      try {
        const response = await this.api.files.list(current)
        const entries = (response?.files || [])
          .filter(entry => !entry?.name?.startsWith('.'))
          .map(entry => ({
            name: entry.name || '',
            is_dir: !!entry.is_dir,
            path: current ? `${current}/${entry.name}` : (entry.name || '')
          }))
          .filter(entry => entry.name)
          .sort((a, b) => (a.is_dir === b.is_dir
            ? a.name.localeCompare(b.name)
            : (a.is_dir ? -1 : 1)))
        this.picker = { path: current, items: entries, loading: false }
      } catch (err) {
        console.error('[ChannelResources] browse error', err)
        this.picker = { path: current, items: [], loading: false }
      }
    },
    pickFile(path) {
      this.form.target = path
      this.pickerOpen = false
    },

    // ── meeting ────────────────────────────────────────────────────────
    async startMeeting() {
      if (!this.api?.channels?.startMeeting || !this.chat?.id) return
      this.startingMeet = true
      this.error = ''
      try {
        const payload = await this.api.channels.startMeeting(this.chat.id, {
          name: this.chat.name ? `#${this.chat.name}` : '',
          agenda: (this.summary.text || '').split('\n').slice(0, 3).join('\n')
        })
        if (payload?.success === false) {
          this.error = payload.error || 'Could not start the meeting'
          return
        }
        const meetId = payload?.meetId || payload?.meet?.meet_id
        if (meetId) this.$storex?.ui?.openMeet?.(meetId)
      } catch (err) {
        console.error('[ChannelResources] startMeeting error', err)
        this.error = 'Could not start the meeting'
      } finally {
        this.startingMeet = false
      }
    }
  }
}
</script>
