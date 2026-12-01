<script>
import BrowserViewer from './BrowserViewer.vue'
import DesktopViewer from './DesktopViewer.vue'
import DesktopSizeSelect from './DesktopSizeSelect.vue'
import Chat from '@/components/chat/Chat.vue'
import ChatProfileSelector from '@/components/chat/ChatProfileSelector.vue'
import ConfirmDialog from '../ConfirmDialog.vue'
import VerticalSplitter from '../layout/VerticalSplitter.vue'
import CoworkingVolumeMappings from './CoworkingVolumeMappings.vue'
import CoworkingFoldersBrowser from './CoworkingFoldersBrowser.vue'
import BrowserRecorder from './BrowserRecorder.vue'
import { SESSION_LABELS, label, sessionStatus } from '@/utils/sessionLabels'

// Stable empty list for chats without profiles: a fresh `[]` in the template
// would re-arm the selector's deep watcher on every render.
const EMPTY_PROFILES = Object.freeze([])

export default {
  name: 'BrowserSessionPanel',
  components: { BrowserViewer, DesktopViewer, DesktopSizeSelect, Chat, ChatProfileSelector, ConfirmDialog, VerticalSplitter, CoworkingVolumeMappings, CoworkingFoldersBrowser, BrowserRecorder },
  props: {
    // Present when the panel is rendered inside a meeting call. It enables
    // collaborative annotations and the "share with call" action.
    meetId: { type: String, default: null },
    // Standalone "view" mode (components/browsers/CoworkingSessionView.vue):
    // the panel renders ONE session by id, outside the coworking manager. With
    // an explicit id the panel resolves that session from the store instead of
    // the manager's global selection, so a view tab never steals the selection
    // of the manager panel (or of another view tab).
    sessionId: { type: String, default: null },
    // No chat pane at all: the view tab shows the internal session view only —
    // no chat selector, no chat header, no splitter handle.
    standalone: { type: Boolean, default: false }
  },
  data() {
    return {
      editFormData: {},
      saving: false,
      showChat: false,
      chatLoading: false,
      browserChatId: null,
      showChatMenu: false,
      showChatPicker: false,
      showFolders: false,
      pickerLoading: false,
      pickerChats: [],
      pickerSearch: '',
      pickerError: null,
      // Why the selector was opened instead of a chat (no linked chat, stale
      // link, backend error). Rendered inside the dialog so the user is never
      // left wondering why a click did not open a chat.
      pickerReason: null,
      showDeleteConfirm: false,
      deleting: false,
      // Recording a human flow into a reusable recipe.
      showRecorder: false,
      recorderTab: 'record',
      recording: null,
      recorderPreview: null,
      recordingPoll: null,
      recordingClock: null,
      recordingTick: 0,
      recordingReviewing: false,
      // Presence heartbeat of this tab in the selected session.
      presenceTimer: null
    }
  },
  computed: {
    // Section/item names of the concept live in utils/sessionLabels.js
    sessionLabels() {
      return SESSION_LABELS
    },
    deleteConfirmMessage() {
      return label('deleteConfirm', { name: this.selectedSession?.name || SESSION_LABELS.untitled })
    },
    selectedSession() {
      // A view tab owns its session: resolve the id it was opened with first,
      // then fall back to the manager's selection.
      if (this.sessionId) {
        const sessions = this.$storex.browsers.allSessions || []
        const found = sessions.find(session => session.id === this.sessionId)
        if (found) return found
      }
      return this.$storex.browsers.selectedSession
    },
    selectedSessionId() {
      return this.selectedSession?.id || null
    },
    editingSessionId() {
      return this.$storex.browsers.editingSessionId
    },
    isEditing() {
      return this.editingSessionId !== null
    },
    isMobile() {
      return this.$storex.ui.isMobile
    },
    isBrowserSession() {
      return (this.selectedSession?.kind || 'browser') === 'browser'
    },
    isVmSession() {
      return ['windows', 'macos'].includes(this.selectedSession?.kind)
    },
    isRemoteSession() {
      return this.selectedSession?.kind === 'remote'
    },
    // Status reported by the API, normalised to unknown/stopped/running/
    // creating so the settings can always name the state of the co-desktop.
    coDesktopStatus() {
      return sessionStatus(this.selectedSession?.status)
    },
    // Detail of the last failed lifecycle operation, as recorded by the server
    // (docker error included). The backend clears it on a successful start.
    sessionError() {
      return this.selectedSession?.error || null
    },
    isRecordingFlow() {
      return !!this.recording?.active
    },
    recordingElapsed() {
      if (!this.recording?.active || !this.recording?.started_at) return ''
      // ``recordingTick`` re-evaluates the label once per second while active.
      void this.recordingTick
      const seconds = Math.max(
        0,
        Math.floor((Date.now() - new Date(this.recording.started_at).getTime()) / 1000)
      )
      const minutes = Math.floor(seconds / 60)
      return `${String(minutes).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`
    },
    chatLabel() {
      const chats = this.selectedSession?.chat_ids || []
      return chats.length ? `${chats.length} chat(s)` : 'No chat linked'
    },
    browserChat() {
      return this.browserChatId ? this.$storex.chats.chats[this.browserChatId] : null
    },
    browserChatHasTools() {
      return (this.browserChat?.profiles || []).some(p => p === 'browser' || p === 'computer')
    },
    // Profiles of the docked chat, as a stable list for the header selector.
    browserChatProfiles() {
      return this.browserChat?.profiles || EMPTY_PROFILES
    },
    // Project that owns the docked chat: the chat's project when it is a
    // cross-project task, otherwise the active one. The profile selector needs
    // it to list the profiles available to this conversation.
    browserChatProject() {
      const projectId = this.browserChat?.project_id || this.browserChat?.owner_project_id
      return this.$storex.projects.allProjectsById?.[projectId] ||
        this.$storex.projects.activeProject ||
        null
    },
    linkedChatIds() {
      return this.selectedSession?.chat_ids || []
    },
    linkedChats() {
      return this.linkedChatIds.map((id) => {
        const chat = this.pickerChats.find(item => item.id === id) ||
          this.$storex.chats.chats[id]
        return chat || { id, name: `Chat ${String(id).slice(0, 8)}` }
      })
    },
    // Chats of this session, most recent FIRST by last updated message. This is
    // both what the header switcher lists and where the chat opened by default
    // comes from: "latest" means the chat whose last message is the newest.
    linkedChatOptions() {
      return this.linkedChatIds
        .map((id, index) => {
          const chat = this.chatMetaById(id)
          const stamp = this.chatLastMessageAt(chat)
          return {
            id,
            index,
            name: chat?.name || `Chat ${String(id).slice(0, 8)}`,
            updatedLabel: this.formatChatDate(stamp),
            time: this.chatTimestamp(stamp)
          }
        })
        // Chats without a known message keep the session order: the backend
        // appends every chat it links, so the newest id comes last.
        .sort((a, b) => (b.time - a.time) || (b.index - a.index))
    },
    latestLinkedChatId() {
      return this.linkedChatOptions[0]?.id || null
    },
    activeChatLabel() {
      const chat = this.browserChat
      if (chat) return chat.name || 'Untitled chat'
      return this.chatLoading ? 'Opening chat…' : 'Chat with this computer'
    },
    filteredPickerChats() {
      const term = (this.pickerSearch || '').trim().toLowerCase()
      const matches = term
        ? this.pickerChats.filter(chat =>
            String(chat.name || '').toLowerCase().includes(term) ||
            String(chat.description || '').toLowerCase().includes(term)
          )
        : this.pickerChats
      // The list can contain thousands of chats; render a bounded slice.
      return matches.slice(0, 100)
    }
  },
  watch: {
    editingSessionId: {
      immediate: true,
      handler(newId) {
        if (newId) {
          const session = this.$storex.browsers.sessionById(newId)
          if (session) {
            this.editFormData = {
              id: session.id,
              name: session.name,
              image: session.image || '',
              cpu_cores: session.cpu_cores || '',
              ram_size: session.ram_size || '',
              disk_size: session.disk_size || '',
              shm_size: session.shm_size || '',
              env: this.formatEnv(session.extra_env),
              desktop_width: session.desktop_width || '',
              desktop_height: session.desktop_height || '',
              desktop_auto_resize: session.desktop_auto_resize !== false
            }
          }
        } else {
          this.editFormData = {}
        }
      }
    },
    // Keep the per-browser chat index aligned with the ranking. It moves
    // whenever a linked chat receives a message, so the next open of this
    // co-desktop reads the store instead of ranking the chats again.
    latestLinkedChatId(newId) {
      if (newId) this.reindexLatestChat()
    },
    selectedSessionId(newId, oldId) {
      if (newId === oldId) return
      this.stopPresence(oldId)
      if (newId) this.startPresence(newId)
      this.showChat = false
      this.showChatMenu = false
      this.showChatPicker = false
      this.pickerReason = null
      // A pending confirmation belongs to the session that opened it
      this.showDeleteConfirm = false
      this.browserChatId = null
      this.recording = null
      this.recorderPreview = null
      this.showRecorder = false
      this.stopRecordingPoll()
      this.loadRecordingState()
    }
  },
  methods: {
    /** Render the extra image env object as KEY=VALUE lines. */
    formatEnv(env) {
      if (!env || typeof env !== 'object') return ''
      return Object.keys(env)
        .sort()
        .map(key => `${key}=${env[key]}`)
        .join('\n')
    },
    /** Parse the KEY=VALUE textarea (comments/blank lines ignored). */
    parseEnvText(text) {
      const env = {}
      String(text || '').split('\n').forEach((raw, index) => {
        const line = raw.trim()
        if (!line || line.startsWith('#')) return
        const separator = line.indexOf('=')
        if (separator <= 0) {
          throw new Error(`Environment variable on line ${index + 1} must use KEY=VALUE`)
        }
        const key = line.slice(0, separator).trim()
        if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(key)) {
          throw new Error(`Invalid environment variable name '${key}' (line ${index + 1})`)
        }
        env[key] = line.slice(separator + 1).trim()
      })
      return env
    },
    /** Validate the advanced fields; returns a message or null. */
    validateAdvancedSettings() {
      if (this.isRemoteSession) return null
      const sizePattern = /^\d+(?:\.\d+)?\s*[KMGT](?:i?b)?$/i
      const sizeError = (label, value, example) => {
        const text = String(value || '').trim()
        if (!text) return null
        return sizePattern.test(text)
          ? null
          : `${label} must be a number with a unit, for example ${example}.`
      }
      const errors = [
        sizeError('RAM', this.editFormData.ram_size, '8G'),
        sizeError('Disk size', this.isVmSession ? this.editFormData.disk_size : '', '128G'),
        sizeError('Shared memory', this.isVmSession ? '' : this.editFormData.shm_size, '2G')
      ].filter(Boolean)
      if (errors.length) return errors[0]

      if (this.editFormData.cpu_cores) {
        const cpus = Number(this.editFormData.cpu_cores)
        if (!Number.isInteger(cpus) || cpus < 1 || cpus > 128) {
          return 'vCPUs must be a whole number between 1 and 128.'
        }
      }
      if (!this.isVmSession) {
        const width = Number(this.editFormData.desktop_width)
        const height = Number(this.editFormData.desktop_height)
        if (this.editFormData.desktop_width && (!Number.isInteger(width) || width < 640 || width > 7680)) {
          return 'Desktop width must be a whole number between 640 and 7680.'
        }
        if (this.editFormData.desktop_height && (!Number.isInteger(height) || height < 480 || height > 4320)) {
          return 'Desktop height must be a whole number between 480 and 4320.'
        }
      }
      let env = {}
      try {
        env = this.parseEnvText(this.editFormData.env)
      } catch (error) {
        return error.message
      }
      if (Object.keys(env).length > 50) return 'Use at most 50 environment variables.'
      return null
    },
    /** Advanced fields sent to the update endpoint. */
    advancedPayload() {
      if (this.isRemoteSession) return {}
      return {
        image: (this.editFormData.image || '').trim() || null,
        cpu_cores: Number(this.editFormData.cpu_cores) || null,
        ram_size: (this.editFormData.ram_size || '').trim() || null,
        disk_size: this.isVmSession
          ? ((this.editFormData.disk_size || '').trim() || null)
          : null,
        shm_size: this.isVmSession
          ? null
          : ((this.editFormData.shm_size || '').trim() || null),
        extra_env: this.parseEnvText(this.editFormData.env),
        desktop_width: this.isVmSession
          ? null
          : (Number(this.editFormData.desktop_width) || null),
        desktop_height: this.isVmSession
          ? null
          : (Number(this.editFormData.desktop_height) || null),
        // "Client size" is the default: the machine follows the viewer. A
        // fixed size pins width/height and the viewer scales the framebuffer.
        desktop_auto_resize: this.isVmSession
          ? null
          : this.editFormData.desktop_auto_resize !== false
      }
    },
    async handleSaveSession(restart = false) {
      if (!this.editFormData.name?.trim()) {
        this.$storex.ui.addNotification({
          text: 'Session name is required',
          type: 'warning'
        })
        return
      }
      const validationError = this.validateAdvancedSettings()
      if (validationError) {
        this.$storex.ui.addNotification({ text: validationError, type: 'warning' })
        return
      }

      const sessionId = this.editFormData.id
      const isContainerSession = !this.isRemoteSession
      this.saving = true
      try {
        const payload = {
          id: sessionId,
          name: this.editFormData.name,
          ...this.advancedPayload()
        }
        await this.$storex.browsers.updateSession(payload)
        if (restart && isContainerSession) {
          await this.$storex.browsers.restartSession(sessionId)
        } else if (isContainerSession) {
          this.$storex.ui.addNotification({
            text: 'Settings saved. Restart the session to apply resource changes.',
            type: 'info'
          })
        }
      } catch (error) {
        console.error('Failed to save session:', error)
      } finally {
        this.saving = false
      }
    },
    handleCancelEdit() {
      this.$storex.browsers.stopEditingSession()
      this.editFormData = {}
    },
    startEditingSession() {
      if (this.selectedSession?.id) {
        this.$storex.browsers.startEditingSession(this.selectedSession.id)
      }
    },
    handleDeleteSession() {
      if (!this.selectedSession?.id) return
      // Destructive: never delete on a single click, ask in a modal first
      this.showDeleteConfirm = true
    },
    cancelDelete() {
      if (this.deleting) return
      this.showDeleteConfirm = false
    },
    async confirmDeleteSession() {
      const sessionId = this.selectedSession?.id
      if (!sessionId || this.deleting) return

      this.deleting = true
      try {
        await this.$storex.browsers.deleteSession(sessionId)
        this.showDeleteConfirm = false
      } catch (error) {
        console.error('Failed to delete session:', error)
      } finally {
        this.deleting = false
      }
    },
    async handleRestartSession() {
      if (!this.selectedSession?.id) return
      try {
        await this.$storex.browsers.restartSession(this.selectedSession.id)
      } catch (error) {
        console.error('Failed to restart session:', error)
      }
    },
    /**
     * Rebuild the container of this co-desktop on the current machine.
     *
     * Distinct from "Save & restart": a restart recovers the container that
     * already exists, while a redeploy recreates it and re-resolves the project
     * mounts — what a project migrated to another machine needs.
     */
    async handleRedeploySession() {
      const sessionId = this.selectedSession?.id
      if (!sessionId || this.saving) return
      this.saving = true
      try {
        await this.$storex.browsers.redeploySession(sessionId)
      } catch (error) {
        console.error('Failed to redeploy session:', error)
      } finally {
        this.saving = false
      }
    },
    // ── Chat switching ─────────────────────────────────────────────────────

    /** Metadata of a chat: fetched index first, then the store cache. */
    chatMetaById(chatId) {
      if (!chatId) return null
      return this.pickerChats.find(chat => chat.id === chatId) ||
        this.$storex.chats.chats[chatId] ||
        null
    },
    /** Timestamp as a number, 0 when missing/unparseable (so sorting is stable). */
    chatTimestamp(stamp) {
      if (!stamp) return 0
      const time = new Date(stamp).getTime()
      return Number.isNaN(time) ? 0 : time
    },
    /**
     * Stamp of the chat's last UPDATED message — what "latest" is measured on.
     * A full chat carries every message, a list/search summary only carries the
     * last one, so the newest message wins in both cases. Edited messages are
     * taken into account through their `updated_at`.
     */
    chatLastMessageAt(chat) {
      if (!chat) return null
      const messages = Array.isArray(chat.messages) ? chat.messages : []
      let latestStamp = null
      let latestTime = 0
      messages.forEach((message) => {
        const stamp = message?.updated_at || message?.timestamp || message?.created_at
        const time = this.chatTimestamp(stamp)
        if (time > latestTime) {
          latestTime = time
          latestStamp = stamp
        }
      })
      if (latestStamp) return latestStamp
      // Chat without messages loaded: fall back to its own bookkeeping fields.
      return chat.lastMessageAt || chat.updated_at || chat.created_at || null
    },
    /**
     * Id of the chat with the last updated message. Null when the session has
     * no chat linked (or none of them could be resolved), so the caller opens
     * the chat selector instead of letting the backend invent a chat.
     */
    async resolveLatestChatId() {
      const ids = [...this.linkedChatIds]
      if (!ids.length) return null
      // Fast path: the chats store already knows the newest chat of this
      // co-desktop, so the pane opens without loading a single chat. The chat is
      // still checked against the linked list, so a stale entry can never open a
      // chat this session does not own.
      const indexed = this.$storex.chats.latestChatIdForBrowser(this.selectedSession?.id)
      if (indexed && ids.includes(indexed)) {
        // The labels need the metadata; it is not worth blocking the open for it.
        if (!this.chatMetaById(indexed)) this.loadPickerChats().catch(() => {})
        return indexed
      }
      // Ranking (and the switcher labels) need the metadata of every linked
      // chat. The store only holds the chats already opened here, so the index
      // is fetched once when any of them is still unknown.
      if (ids.some(id => !this.chatMetaById(id))) {
        await this.loadPickerChats()
      }
      this.reindexLatestChat()
      return this.latestLinkedChatId
    },
    /**
     * Store the winner of the ranking in the chats index, so opening this
     * co-desktop later resolves its chat with a single map lookup.
     */
    reindexLatestChat() {
      const browserId = this.selectedSession?.id
      if (!browserId) return
      const chats = this.linkedChatIds
        .map(id => this.chatMetaById(id))
        .filter(Boolean)
      this.$storex.chats.rememberLatestBrowserChat({ browserId, chats })
    },
    /**
     * Footer "Chat": dock the pane with the chat holding the last updated
     * message (focusing it when already open). When no chat can be resolved the
     * selector opens, so the user picks one or creates it — never a silent one.
     */
    async openLatestChat() {
      if (!this.selectedSession?.id || this.chatLoading) return
      if (this.showChat && this.browserChatId && !this.isMobile) {
        this.focusChat()
        return
      }
      await this.openChatWith({ latest: true })
    },
    focusChat() {
      this.showChat = true
      this.$nextTick(() => {
        // The composer is the only textarea the docked chat renders.
        const input = this.$refs.chatPane?.querySelector('textarea')
        if (input) input.focus()
      })
    },
    toggleChatMenu() {
      if (this.showChatMenu) {
        this.showChatMenu = false
        return
      }
      this.showChatMenu = true
      // The menu lists the session chats with their last-activity label, so the
      // metadata must be there before it is rendered.
      if (this.linkedChatIds.some(id => !this.chatMetaById(id))) {
        this.loadPickerChats()
      }
    },
    closeChatMenu() {
      this.showChatMenu = false
    },
    switchChat(chatId) {
      this.showChatMenu = false
      if (!chatId || chatId === this.browserChatId) {
        if (chatId) this.focusChat()
        return
      }
      this.openChatWith({ chatId })
    },
    newChatFromMenu() {
      this.showChatMenu = false
      this.createNewBrowserChat()
    },
    browseChatsFromMenu() {
      this.showChatMenu = false
      this.openChatPicker()
    },
    handleDocumentMousedown(event) {
      if (!this.showChatMenu) return
      const menu = this.$refs.chatMenu
      const title = this.$refs.chatMenuTrigger
      const switcher = this.$refs.chatSwitchTrigger
      if (menu?.contains(event.target) ||
          title?.contains(event.target) ||
          switcher?.contains(event.target)) return
      this.showChatMenu = false
    },
    handleWindowKeydown(event) {
      if (event.key === 'Escape' && this.showChatMenu) {
        this.showChatMenu = false
      }
    },
    /**
     * Profiles of the docked chat, edited from the header.
     *
     * The chat strip that owns this selector in a normal chat is hidden here
     * (`hide-files-header`), so the header is the only place to see and change
     * who takes part in the coworking conversation. The chat is the same store
     * record the embedded <Chat> renders: updating it and persisting the chat
     * keeps both views in sync.
     */
    async onBrowserChatProfilesChanged(selectedProfiles) {
      const chat = this.browserChat
      if (!chat) return
      chat.profiles = (selectedProfiles || []).map(profile => profile.name || profile)
      await this.$storex.chats.saveChatInfo(chat)
    },

    // ── Chat picker / opening ──────────────────────────────────────────────

    /**
     * Open the chat selector.
     *
     * This is the single fallback for every "no chat could be opened" path: the
     * selector is the only place where the user can link an existing chat or
     * create a new one, so a failed click must always end here.
     */
    promptChatSelection(reason = null) {
      if (!this.selectedSession?.id) return
      this.pickerReason = reason
      this.showChat = false
      this.showChatPicker = true
      this.loadPickerChats()
    },
    openChatPicker() {
      if (!this.selectedSession?.id) return
      this.showChatMenu = false
      this.promptChatSelection()
    },
    closeChatPicker() {
      this.showChatPicker = false
      this.pickerReason = null
    },
    async loadPickerChats() {
      if (this.pickerLoading) return
      this.pickerLoading = true
      this.pickerError = null
      try {
        const project = this.$storex.projects.activeProject
        const api = project?.$api
        if (api?.chats?.list) {
          const response = await api.chats.list()
          const chats = Array.isArray(response) ? response : (response?.chats || [])
          // Same ordering rule as the switcher: newest last updated message first
          this.pickerChats = [...chats].sort((a, b) =>
            this.chatTimestamp(this.chatLastMessageAt(b)) -
            this.chatTimestamp(this.chatLastMessageAt(a))
          )
        } else {
          this.pickerChats = this.$storex.chats.allChats || []
        }
      } catch (error) {
        console.error('Failed to load chats for the picker:', error)
        this.pickerError = error.message || 'Could not load chats'
        this.pickerChats = this.$storex.chats.allChats || []
      } finally {
        this.pickerLoading = false
      }
    },
    /**
     * Open a chat in the docked pane.
     *
     * `latest` resolves the chat with the last updated message. The selector
     * opens whenever no chat can be opened — no linked chat, a linked chat that
     * was deleted (404) or a backend that returned nothing — so the user always
     * decides between an existing chat and a new one, and the button never
     * appears to do nothing.
     */
    async onAskAiAboutPage(context = {}) {
      if (!this.selectedSession?.id) return
      try {
        if (!this.showChat || !this.browserChatId) {
          await this.openChatWith({ latest: true })
        }
        if (!this.browserChatId) {
          // openChatWith opened the picker because no chat was linked.
          return
        }
        await this.$nextTick()
        const chat = this.$refs.browserChat
        if (!chat?.setEditorText) {
          this.$storex.ui.addNotification({
            text: 'Open the browser chat to ask the AI about this page',
            type: 'info'
          })
          return
        }
        const lines = [
          this.isBrowserSession
            ? 'I am looking at this page in the shared browser:'
            : 'I am looking at this shared computer screen:'
        ]
        if (context.url) lines.push(`URL: ${context.url}`)
        if (context.title) lines.push(`Title: ${context.title}`)
        if (context.selection) {
          lines.push(
            this.isBrowserSession
              ? `Selected text: "${String(context.selection).slice(0, 600)}"`
              : `Visible text (OCR):\n${String(context.selection).slice(0, 2000)}`
          )
        }
        if (context.active?.name || context.active?.text) {
          lines.push(`I was editing: ${context.active.name || context.active.text}`)
        }
        lines.push('', 'Please help me with: ')
        chat.setEditorText(lines.join('\n'))
        this.focusChat()
      } catch (error) {
        console.error('[BrowserSessionPanel] Could not prepare the AI question:', error)
        this.$storex.ui.addNotification({
          text: error.message || 'Could not prepare the question',
          type: 'error'
        })
      }
    },
    /**
     * Send the annotated browser screenshot.
     *
     * The board's "Send" action asks for two things: copy the PNG to the
     * clipboard, and — when a chat pane is open — post it as a NEW message
     * (not a composer draft) with the generated visual instructions.
     */
    async onSendAnnotations(payload = {}) {
      if (!payload?.dataUrl) return
      const copied = await this.copyAnnotatedImage(payload.dataUrl)
      const stamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19)
      const fileName = `browser-annotations-${stamp}.png`
      const chat = this.showChat ? this.$refs.browserChat : null

      if (chat?.sendAnnotatedMessage) {
        try {
          const sent = await chat.sendAnnotatedMessage({
            content: this.buildAnnotationPrompt(payload),
            dataUrl: payload.dataUrl,
            fileName
          })
          if (sent) {
            this.$storex.ui.addNotification({
              text: copied
                ? 'Annotated screenshot copied to the clipboard and sent to the chat.'
                : 'Annotated screenshot sent to the chat (clipboard copy was not available).',
              type: 'success'
            })
            return
          }
        } catch (error) {
          console.error('[BrowserSessionPanel] Could not send annotations:', error)
          this.$storex.ui.addNotification({
            text: error.message || 'Could not send the annotated screenshot to the chat',
            type: 'error'
          })
        }
      }

      if (copied) {
        this.$storex.ui.addNotification({
          text: 'Annotated screenshot copied to the clipboard. Open the chat to send it.',
          type: 'info'
        })
      } else {
        this.downloadAnnotations(payload)
      }
    },
    /** Prompt that accompanies the annotated screenshot in the chat. */
    buildAnnotationPrompt(payload = {}) {
      const lines = [
        'I annotated the shared browser page to give you visual instructions.',
        'The annotated screenshot is attached to this message.'
      ]
      if (payload.pageUrl) lines.push(`URL: ${payload.pageUrl}`)
      if (payload.pageTitle) lines.push(`Title: ${payload.pageTitle}`)
      if (['none', 'error'].includes(payload.captureKind)) {
        lines.push('(The live page screenshot could not be captured; rely on the URL and the notes below.)')
      }
      if (payload.summary) {
        lines.push('', 'What the drawing shows:', payload.summary)
      }
      lines.push(
        '',
        'Use the attached image together with these notes as the instructions for what to do on the page.'
      )
      return lines.join('\n')
    },
    /**
     * Copy the annotated PNG to the system clipboard.
     * The ClipboardItem is created inside the click task (before any await) so
     * browsers keep the user activation required by `clipboard.write`.
     */
    async copyAnnotatedImage(dataUrl) {
      try {
        const blob = this.dataUrlToBlob(dataUrl)
        if (!navigator.clipboard?.write || typeof ClipboardItem === 'undefined') {
          throw new Error('Clipboard image copy is not supported here')
        }
        await navigator.clipboard.write([
          new ClipboardItem({ 'image/png': blob })
        ])
        return true
      } catch (error) {
        console.warn('[BrowserSessionPanel] Could not copy annotations to clipboard:', error)
        return false
      }
    },
    /** Convert a data URL to a Blob without an async fetch (keeps activation). */
    dataUrlToBlob(dataUrl) {
      const comma = String(dataUrl).indexOf(',')
      if (comma < 0) throw new Error('Invalid annotated image data')
      const header = dataUrl.slice(0, comma)
      const base64 = dataUrl.slice(comma + 1)
      const mime = /data:([^;]+)/i.exec(header)?.[1] || 'image/png'
      const binary = atob(base64)
      const bytes = new Uint8Array(binary.length)
      for (let index = 0; index < binary.length; index += 1) {
        bytes[index] = binary.charCodeAt(index)
      }
      return new Blob([bytes], { type: mime })
    },
    downloadAnnotations(payload) {
      try {
        const link = document.createElement('a')
        const stamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19)
        link.href = payload.dataUrl
        link.download = `browser-annotations-${stamp}.png`
        document.body.appendChild(link)
        link.click()
        link.remove()
        this.$storex.ui.addNotification({
          text: 'Clipboard access is unavailable, so the annotated image was downloaded.',
          type: 'warning'
        })
      } catch (error) {
        this.$storex.ui.addNotification({
          text: error.message || 'Could not prepare the annotated image',
          type: 'error'
        })
      }
    },
    /**
     * Share the session with the meeting.
     *
     * The meet store persists it on the meet (so participants that join later
     * open the same session) and announces it over the WebRTC data channel for
     * the peers already connected.
     */
    async onShareSession(session = {}) {
      if (!this.meetId || !session.sessionId) return
      try {
        await this.$storex.meets.shareBrowserSession({
          meetId: this.meetId,
          session: {
            id: session.sessionId,
            name: session.name || this.selectedSession?.name || 'Browser session',
            kind: this.selectedSession?.kind || 'browser'
          }
        })
        this.$storex.ui.addNotification({
          text: `Browser session "${session.name || 'session'}" shared with the call`,
          type: 'success'
        })
      } catch (error) {
        console.error('[BrowserSessionPanel] Could not share the session', error)
        this.$storex.ui.addNotification({
          text: error.message || 'Could not share the session with the call',
          type: 'error'
        })
      }
    },

    async openChatWith({ chatId = null, createNew = false, latest = false } = {}) {
      if (!this.selectedSession?.id || this.chatLoading) return
      this.chatLoading = true
      try {
        const targetChatId = latest ? await this.resolveLatestChatId() : chatId

        if (!targetChatId && !createNew) {
          // No chat found → let the user choose
          this.promptChatSelection(
            this.linkedChatIds.length
              ? 'The chat linked to this session is no longer available.'
              : null
          )
          return
        }

        this.showChatPicker = false
        this.pickerReason = null
        const chat = await this.$storex.browsers.ensureChat({
          sessionId: this.selectedSession.id,
          chatId: targetChatId,
          createNew
        })

        if (!chat?.id) {
          // The backend returned no chat: offer the selection instead of
          // docking an empty pane the user cannot use.
          this.promptChatSelection('No chat could be opened for this session.')
          return
        }

        this.browserChatId = chat.id
        this.showChat = true
        // The backend connects the chat to THIS session and disconnects it from
        // any other one (chat ↔ co-desktop is exclusive). Verify the binding that
        // came back, so a chat still pointing at another browser is never driven
        // silently from this pane.
        this.warnIfChatBoundElsewhere(chat)
        // Indexed with its OWN stamp, so opening an older chat never rewrites
        // the winner of the ranking.
        this.$storex.chats.rememberLatestBrowserChat({
          browserId: this.selectedSession.id,
          chats: [chat]
        })
      } catch (error) {
        console.error('Failed to open browser chat:', error)
        // A linked chat that no longer exists must not be a dead end: fall back
        // to the selector, which is where the chat can be linked or created.
        const status = error?.response?.status
        this.promptChatSelection(
          status === 404
            ? 'That chat no longer exists. Pick another one or create a new chat.'
            : 'The chat could not be opened. Pick another one or create a new chat.'
        )
        this.$storex.ui.addNotification({
          text: error.message || 'Failed to open the browser chat',
          type: 'error'
        })
      } finally {
        this.chatLoading = false
      }
    },
    /**
     * Guard the chat ↔ co-desktop binding (0..1 : 1).
     *
     * Opening a chat here re-links it to this session on the backend; the chat
     * object that comes back must therefore carry THIS session id in
     * `meta_data.browser`. When it still names another one, the tool call would
     * drive a browser the user is not looking at, which is dangerous: the pane
     * says so out loud instead of failing silently.
     */
    warnIfChatBoundElsewhere(chat) {
      const boundId = chat?.meta_data?.browser?.id || null
      const sessionId = this.selectedSession?.id
      if (!boundId || !sessionId || boundId === sessionId) return
      this.$storex.ui.addNotification({
        text: `This chat is still bound to another co-desktop (${String(boundId).slice(0, 8)}). Reopen it to re-link it here.`,
        type: 'error'
      })
    },
    selectPickerChat(chat) {
      if (!chat?.id) return
      this.openChatWith({ chatId: chat.id })
    },
    createNewBrowserChat() {
      this.openChatWith({ createNew: true })
    },
    closeChat() {
      this.showChat = false
      this.showChatMenu = false
    },
    formatChatDate(value) {
      if (!value) return ''
      try {
        return new Date(value).toLocaleString()
      } catch (e) {
        return value
      }
    },
    formatDate(value) {
      if (!value) return ''
      try {
        return new Date(value).toLocaleString()
      } catch (e) {
        return value
      }
    },

    // ── Record & replay ──────────────────────────────────────────────────
    recordingApi() {
      return this.$storex.api.computers
    },
    notify(type, text) {
      this.$storex.ui.addNotification({ text, type })
    },
    async loadRecordingState() {
      const sessionId = this.selectedSession?.id
      if (!sessionId || !this.isBrowserSession) {
        this.recording = null
        this.stopRecordingPoll()
        return
      }
      try {
        const response = await this.recordingApi().recording(sessionId)
        this.recording = response?.recording || null
        if (this.recording?.active) this.startRecordingPoll()
        else this.stopRecordingPoll()
      } catch (error) {
        // Recording is an enhancement: a failure must not break the panel.
        console.warn('[BrowserSessionPanel] Could not load recording state', error)
      }
    },
    startRecordingPoll() {
      this.stopRecordingPoll()
      this.recordingClock = setInterval(() => { this.recordingTick += 1 }, 1000)
      this.recordingPoll = setInterval(async () => {
        const sessionId = this.selectedSession?.id
        if (!sessionId || !this.recording?.active) return
        try {
          const response = await this.recordingApi().recording(sessionId)
          if (response?.recording) this.recording = response.recording
          if (!this.recording?.active) this.stopRecordingPoll()
        } catch (error) {
          console.warn('[BrowserSessionPanel] Recording poll failed', error)
        }
      }, 4000)
    },
    stopRecordingPoll() {
      if (this.recordingPoll) {
        clearInterval(this.recordingPoll)
        this.recordingPoll = null
      }
      if (this.recordingClock) {
        clearInterval(this.recordingClock)
        this.recordingClock = null
      }
    },
    openRecorder(tab = 'record') {
      if (!this.selectedSession) return
      this.recorderTab = tab
      this.showRecorder = true
      if (!this.recording && !this.recorderPreview) this.loadRecordingState()
    },
    closeRecorder() {
      this.showRecorder = false
      this.recorderTab = 'record'
    },
    onRecorderStarted(state) {
      this.recording = state || this.recording
      this.recorderPreview = null
      this.showRecorder = false
      this.startRecordingPoll()
      this.notify('success', 'Recording started — use the live browser, then press Stop & review')
    },
    onRecorderStopped(preview) {
      // Stop in the recorder dialog: review the trace, then show the result.
      this.recording = preview?.recording || this.recording
      this.stopRecordingPoll()
      return this.analyzeStoppedRecording(preview)
    },
    /**
     * Ask codx-junior to review the Selenium/Playwright-like trace.
     *
     * A recording started from a recipe card (script_id present) is updated
     * automatically; a new flow gets the reviewed steps in the save dialog.
     */
    async analyzeStoppedRecording(preview) {
      const sessionId = this.selectedSession?.id
      if (!sessionId || !preview) return
      const targetScriptId = preview?.recording?.script_id || null
      this.recordingReviewing = true
      try {
        const analysis = await this.recordingApi().analyzeRecording(sessionId, {
          save: !!targetScriptId,
          script_id: targetScriptId,
          use_ai: true
        })
        // The user may have switched sessions while the model was reviewing.
        if (this.selectedSession?.id !== sessionId) return
        this.recorderPreview = {
          ...preview,
          ...analysis,
          recording: analysis?.recording || preview.recording
        }
        this.recording = this.recorderPreview.recording
        if (analysis?.script) {
          this.notify(
            'success',
            `codx-junior reviewed the trace and updated "${analysis.script.title}" to v${analysis.script.version}`
          )
        } else if (analysis?.analysis?.used_ai) {
          this.notify('info', 'codx-junior reviewed the trace — save the recipe to keep it')
        } else {
          this.notify('warning', 'AI review unavailable; deterministic recorder steps are ready')
        }
      } catch (error) {
        if (this.selectedSession?.id !== sessionId) return
        // Keep the deterministic preview usable even if the review endpoint
        // failed (provider outage, timeout, etc.).
        this.recorderPreview = preview
        this.notify('warning', error.message || 'Could not ask codx-junior to review the recording')
      } finally {
        this.recordingReviewing = false
        this.showRecorder = true
        this.recorderTab = 'record'
      }
    },
    onRecorderSaved(script) {
      this.recording = null
      this.recorderPreview = null
      this.showRecorder = false
      this.recordingReviewing = false
      this.stopRecordingPoll()
      if (script?.title) {
        this.notify('success', `Recipe "${script.title}" is ready for the AI to repeat`)
      }
    },
    onRecorderCancelled() {
      this.recording = null
      this.recorderPreview = null
      this.showRecorder = false
      this.recordingReviewing = false
      this.stopRecordingPoll()
    },
    /**
     * Floating recording icon: stop, review with codx-junior and update the
     * recipe if this recording targets one.
     */
    async finishRecordingFlow() {
      const sessionId = this.selectedSession?.id
      if (!sessionId || this.recordingReviewing) return
      try {
        const preview = await this.recordingApi().stopRecording(sessionId)
        await this.onRecorderStopped(preview)
      } catch (error) {
        this.notify('error', error.message || 'Could not stop the recording')
      }
    },
    async stopRecordingFromBanner() {
      return this.finishRecordingFlow()
    },
    async discardRecordingFromBanner() {
      const sessionId = this.selectedSession?.id
      if (!sessionId) return
      const confirmed = typeof window === 'undefined' || !window.confirm
        || window.confirm('Discard this recording? Nothing will be saved as a recipe.')
      if (!confirmed) return
      try {
        await this.recordingApi().cancelRecording(sessionId)
        this.onRecorderCancelled()
        this.notify('info', 'Recording discarded')
      } catch (error) {
        this.notify('error', error.message || 'Could not discard the recording')
      }
    },

    // ── Shared-session presence ────────────────────────────────────────────
    /**
     * Register this tab in the session participant list and keep it fresh.
     *
     * The heartbeat is what makes "who is watching" and "who drives" visible
     * to every client; the backend drops the participant after ~45 s without
     * one, so a closed tab cannot block the lease forever.
     */
    startPresence(sessionId) {
      if (this.presenceTimer) {
        window.clearInterval(this.presenceTimer)
        this.presenceTimer = null
      }
      if (!sessionId) return
      this.$storex.browsers.joinSession({ sessionId })
      this.presenceTimer = window.setInterval(() => {
        if (!this.selectedSessionId) return
        this.$storex.browsers.joinSession({ sessionId: this.selectedSessionId })
      }, 15000)
    },
    stopPresence(sessionId = this.selectedSessionId) {
      if (this.presenceTimer) {
        window.clearInterval(this.presenceTimer)
        this.presenceTimer = null
      }
      if (sessionId) {
        this.$storex.browsers.leaveSession(sessionId)
      }
    }
  },
  mounted() {
    document.addEventListener('mousedown', this.handleDocumentMousedown)
    window.addEventListener('keydown', this.handleWindowKeydown)
    this.loadRecordingState()
    this.$storex.browsers.loadDesktopSizes()
    if (this.selectedSessionId) this.startPresence(this.selectedSessionId)
  },
  beforeUnmount() {
    document.removeEventListener('mousedown', this.handleDocumentMousedown)
    window.removeEventListener('keydown', this.handleWindowKeydown)
    this.stopRecordingPoll()
    this.stopPresence()
  }
}
</script>

<template>
  <div class="flex flex-col h-full bg-base-100 overflow-hidden">
    <!-- Empty State -->
    <div v-if="!selectedSession && !isEditing" class="flex items-center justify-center h-full text-base-content/50">
      <div class="text-center">
        <i class="fa-solid fa-desktop text-4xl mb-3 block opacity-25"></i>
        <p class="text-sm">{{ sessionLabels.noSelection }}</p>
        <p class="text-xs opacity-60 mt-1">The AI and you control the same computer.</p>
      </div>
    </div>

    <!-- Edit Mode -->
    <div v-else-if="isEditing" class="flex flex-col h-full">
      <div class="sticky top-0 bg-base-100 border-b border-base-content/10 p-4">
        <div class="flex flex-wrap items-center gap-2">
          <h3 class="text-lg font-bold">{{ sessionLabels.settingsTitle }}</h3>
          <!-- Live status of this co-desktop: unknown / stopped / running /
               creating, never a state the API did not report. -->
          <span
            class="badge badge-sm gap-1"
            :class="coDesktopStatus.className"
            :title="sessionLabels.statusHint"
            data-testid="coworking-session-status"
          >
            <span class="h-1.5 w-1.5 rounded-full bg-current opacity-70"></span>
            {{ coDesktopStatus.label }}
          </span>
        </div>
        <p class="text-xs opacity-60 mt-0.5">{{ selectedSession?.name }}</p>
      </div>
      <div class="p-4 space-y-4 flex-1 overflow-y-auto">
        <!-- Feedback of the last lifecycle operation: the server records why a
             start or a redeploy failed, so the settings show the real detail
             (docker error included) instead of a spinner that says nothing. -->
        <div
          v-if="sessionError"
          class="alert alert-error alert-soft py-2 px-3 text-xs items-start gap-2"
          data-testid="coworking-session-error"
        >
          <i class="fa-solid fa-triangle-exclamation mt-0.5"></i>
          <div class="min-w-0 flex-1">
            <p class="font-semibold">{{ sessionLabels.errorDetails }}</p>
            <pre class="whitespace-pre-wrap break-words font-mono text-[10px] mt-1 max-h-32 overflow-y-auto">{{ sessionError }}</pre>
            <p class="opacity-70 mt-1">{{ sessionLabels.errorDetailsHint }}</p>
          </div>
        </div>
        <div class="form-control">
          <label class="label">
            <span class="label-text font-semibold">{{ sessionLabels.nameField }} *</span>
          </label>
          <input
            v-model="editFormData.name"
            type="text"
            placeholder="Session name"
            class="input input-bordered input-sm"
            @keyup.enter="handleSaveSession(false)"
          />
        </div>

        <!-- Volume mappings: what the container sees of the project. Binds are
             fixed at creation, so this is read-only information. -->
        <CoworkingVolumeMappings :session="selectedSession" />

        <template v-if="!isRemoteSession">
          <div class="divider text-[10px] font-semibold uppercase tracking-wide opacity-50 my-1">
            Image and resources
          </div>

          <div class="grid grid-cols-2 gap-3">
            <div class="form-control">
              <label class="label py-1">
                <span class="label-text text-xs font-semibold">vCPUs</span>
              </label>
              <input
                v-model.number="editFormData.cpu_cores"
                type="number"
                min="1"
                max="128"
                step="1"
                class="input input-bordered input-sm w-full"
                :placeholder="isVmSession ? 'default (4)' : 'host default'"
              />
            </div>
            <div class="form-control">
              <label class="label py-1">
                <span class="label-text text-xs font-semibold">RAM</span>
              </label>
              <input
                v-model="editFormData.ram_size"
                type="text"
                class="input input-bordered input-sm w-full font-mono"
                :placeholder="isVmSession ? 'default (8G)' : 'e.g. 2G'"
                spellcheck="false"
              />
            </div>
            <div v-if="isVmSession" class="form-control">
              <label class="label py-1">
                <span class="label-text text-xs font-semibold">Disk size</span>
              </label>
              <input
                v-model="editFormData.disk_size"
                type="text"
                class="input input-bordered input-sm w-full font-mono"
                :placeholder="selectedSession?.kind === 'macos' ? 'default (128G)' : 'default (64G)'"
                spellcheck="false"
              />
            </div>
            <div v-else class="form-control">
              <label class="label py-1">
                <span class="label-text text-xs font-semibold">Shared memory</span>
              </label>
              <input
                v-model="editFormData.shm_size"
                type="text"
                class="input input-bordered input-sm w-full font-mono"
                placeholder="default (2G)"
                spellcheck="false"
              />
            </div>
          </div>

          <div v-if="isVmSession" class="flex flex-wrap items-center gap-1">
            <span class="text-[11px] opacity-60">Disk presets:</span>
            <button
              v-for="preset in ['64G', '128G', '256G']"
              :key="preset"
              type="button"
              class="btn btn-xs"
              :class="editFormData.disk_size === preset ? 'btn-primary' : 'btn-ghost'"
              @click="editFormData.disk_size = preset"
            >{{ preset }}</button>
          </div>

          <DesktopSizeSelect
            v-if="!isVmSession"
            :key="editingSessionId || 'new'"
            v-model:auto="editFormData.desktop_auto_resize"
            v-model:width="editFormData.desktop_width"
            v-model:height="editFormData.desktop_height"
            :options="$storex.browsers.desktopSizeOptions"
            :disabled="saving"
          />

          <div class="form-control">
            <label class="label py-1">
              <span class="label-text text-xs font-semibold">Docker image</span>
            </label>
            <input
              v-model="editFormData.image"
              type="text"
              class="input input-bordered input-sm w-full font-mono"
              :placeholder="selectedSession?.image || 'default image'"
              spellcheck="false"
            />
            <span class="text-[10px] opacity-60 mt-1">
              Leave empty to use the default image for this machine kind.
            </span>
          </div>

          <div class="form-control">
            <label class="label py-1">
              <span class="label-text text-xs font-semibold">Environment variables</span>
            </label>
            <textarea
              v-model="editFormData.env"
              rows="3"
              class="textarea textarea-bordered textarea-sm w-full font-mono text-[11px]"
              placeholder="KEY=VALUE (one per line)"
              spellcheck="false"
            ></textarea>
            <span class="text-[10px] opacity-60 mt-1">
              Variables managed by codx-junior (SUBFOLDER, VERSION, RAM_SIZE…) cannot be overridden.
            </span>
          </div>

          <p v-if="isVmSession" class="text-[11px] rounded-lg bg-info/10 text-info p-2">
            Increasing the disk size and using <strong>Save &amp; restart</strong> expands the VM disk
            without losing data. macOS may still need <code>diskutil repairDisk disk2</code> and
            <code>diskutil apfs resizeContainer disk3 0</code> inside the guest to use the extra space.
          </p>
          <p class="text-[11px] opacity-60">
            Resource changes are saved on the session and take effect when it restarts
            (the container is recreated; the browser profile and VM disk are preserved).
          </p>
        </template>
        <p v-else class="text-xs opacity-60">
          {{ sessionLabels.remoteSettingsHint }}
        </p>
      </div>
      <!-- Compact action bar. The old stacked full-width buttons filled the
           whole pane; the rebuilds are outlined small buttons on the left and
           Save (the only filled primary action) + Cancel on the right. -->
      <div class="border-t border-base-content/10 px-4 py-3 flex flex-col gap-2">
        <p v-if="!isRemoteSession" class="text-[11px] opacity-60">
          {{ sessionLabels.redeployHint }}
        </p>
        <p
          v-if="coDesktopStatus.key === 'creating'"
          class="text-[11px] text-info"
          data-testid="coworking-session-progress"
        >
          {{ sessionLabels.creatingHint }}
        </p>
        <div class="flex flex-wrap items-center gap-2">
          <button
            v-if="!isRemoteSession"
            class="btn btn-sm btn-outline btn-warning"
            :title="sessionLabels.redeployHint"
            :disabled="saving"
            @click="handleRedeploySession"
          >
            <span v-if="saving" class="loading loading-spinner loading-xs"></span>
            <i v-else class="fa-solid fa-cubes"></i>
            {{ sessionLabels.redeploy }}
          </button>
          <button
            v-if="!isRemoteSession"
            class="btn btn-sm btn-outline btn-success"
            :disabled="saving"
            @click="handleSaveSession(true)"
          >
            <span v-if="saving" class="loading loading-spinner loading-xs"></span>
            <i v-else class="fa-solid fa-rotate"></i>
            Save &amp; restart
          </button>
          <div class="ml-auto flex items-center gap-2">
            <button
              class="btn btn-sm btn-primary"
              :disabled="saving"
              @click="handleSaveSession(false)"
            >
              <span v-if="saving" class="loading loading-spinner loading-xs"></span>
              <i v-else class="fa-solid fa-save"></i>
              Save
            </button>
            <button class="btn btn-sm btn-ghost" :disabled="saving" @click="handleCancelEdit">
              Cancel
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- Co-browsing view + optional chat with the shared browser.
         ONE splitter owns the layout: left = live browser, right = the session
         chat. `show-right` removes the chat pane (and its drag handle) while no
         chat is open, so the live view takes the full width instead of leaving
         an empty column. On mobile there is no splitter: one pane at a time. -->
    <template v-else>
      <VerticalSplitter
        class="flex-1 min-h-0"
        :split="!isMobile && !standalone"
        :show-handle="!standalone"
        persist-key="browsers.session.chat"
        :show-left="!isMobile || !showChat"
        :show-right="showChat && !standalone"
        :panels="{
          left: { minSize: 35, defaultSize: 68, class: 'h-full' },
          right: { minSize: 25, defaultSize: 32, class: 'h-full' }
        }"
      >
        <template #left>
          <div class="relative h-full min-w-0 min-h-0">
            <BrowserViewer
              v-if="isBrowserSession"
              :session="selectedSession"
              :meet-id="meetId"
              @ask-ai="onAskAiAboutPage"
              @send-annotations="onSendAnnotations"
              @share-session="onShareSession"
            />
            <DesktopViewer
              v-else
              :session="selectedSession"
              @ask-ai="onAskAiAboutPage"
            />

            <!-- Floating recording control: the human records the task here,
                 presses this icon, and codx-junior reviews the Selenium-like
                 trace and updates the recipe. `pointer-events-none` keeps the
                 page usable everywhere except the buttons. -->
            <div
              v-if="isBrowserSession && (isRecordingFlow || recordingReviewing)"
              class="absolute right-3 top-3 z-30 flex items-center gap-1.5 pointer-events-none"
            >
              <button
                class="pointer-events-auto btn btn-sm btn-error rounded-full shadow-xl gap-2 border-2 border-base-100"
                :disabled="recordingReviewing"
                :title="recordingReviewing
                  ? 'codx-junior is reviewing the recorded actions…'
                  : 'Stop recording and let codx-junior review and update the recipe'"
                @click.stop="finishRecordingFlow"
              >
                <span class="relative flex h-2.5 w-2.5 flex-shrink-0">
                  <span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-white opacity-70"></span>
                  <span class="relative inline-flex rounded-full h-2.5 w-2.5 bg-white"></span>
                </span>
                <span class="font-mono text-xs">{{ recordingElapsed }}</span>
                <span class="text-xs hidden sm:inline">
                  {{ recordingReviewing ? 'codx-junior reviewing…' : `${recording?.event_count || 0} actions` }}
                </span>
                <span v-if="recordingReviewing" class="loading loading-spinner loading-xs"></span>
                <i v-else class="fa-solid fa-stop"></i>
              </button>
              <button
                v-if="!recordingReviewing"
                class="pointer-events-auto btn btn-sm btn-circle btn-ghost bg-base-100/90 shadow-lg"
                title="Discard this recording"
                @click.stop="discardRecordingFromBanner"
              >
                <i class="fa-solid fa-xmark"></i>
              </button>
            </div>
          </div>
        </template>

        <template #right>
          <div ref="chatPane" class="h-full min-h-0 flex flex-col bg-base-300 border-base-content/10 md:border-l">
            <div class="flex flex-wrap items-center gap-2 px-3 py-2 border-b border-base-content/10 bg-base-200/70 flex-shrink-0">
              <button v-if="isMobile" class="btn btn-xs btn-ghost btn-circle" @click="closeChat" title="Back">
                <i class="fa-solid fa-arrow-left"></i>
              </button>
              <i class="fa-regular fa-comments text-primary"></i>

              <!-- Chat identity: the pane opens the session's latest chat, and
                   both this title and the switch icon below open the switcher. -->
              <div class="min-w-0 flex-1 relative">
                <button
                  ref="chatMenuTrigger"
                  class="flex items-center gap-1 min-w-0 max-w-full rounded px-1 -mx-1 py-0.5 text-left hover:bg-base-content/5 focus:outline-none focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-primary transition-colors duration-150"
                  :aria-expanded="showChatMenu ? 'true' : 'false'"
                  aria-haspopup="menu"
                  title="Change chat"
                  @click="toggleChatMenu"
                >
                  <span class="text-sm font-semibold leading-tight truncate">{{ activeChatLabel }}</span>
                  <i
                    class="fa-solid fa-chevron-down text-[9px] opacity-50 flex-shrink-0 transition-transform duration-150"
                    :class="showChatMenu && 'rotate-180'"
                    aria-hidden="true"
                  ></i>
                </button>
                <p class="text-[11px] opacity-60 truncate">{{ selectedSession.name }}</p>

                <!-- Menu: chats of this session, newest last-updated message first -->
                <div
                  v-if="showChatMenu"
                  ref="chatMenu"
                  class="absolute left-0 top-full z-40 mt-1 w-72 max-w-[calc(100vw-2rem)] rounded-lg border border-base-content/10 bg-base-200 shadow-xl p-1"
                  role="menu"
                  aria-label="Chats of this session"
                >
                  <p class="flex items-center justify-between gap-2 px-2 py-1 text-[10px] font-bold uppercase tracking-wide opacity-50">
                    <span>Chats of this session</span>
                    <span v-if="linkedChatOptions.length">{{ linkedChatOptions.length }}</span>
                  </p>

                  <div v-if="pickerLoading" class="flex items-center gap-2 px-2 py-1.5 text-xs opacity-70">
                    <span class="loading loading-spinner loading-xs"></span> Loading chats...
                  </div>

                  <div v-else class="max-h-64 overflow-y-auto">
                    <button
                      v-for="chat in linkedChatOptions"
                      :key="chat.id"
                      role="menuitem"
                      class="w-full flex items-center gap-2 px-2 py-1.5 rounded text-left hover:bg-base-300 focus:outline-none focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary transition-colors duration-150"
                      @click="switchChat(chat.id)"
                    >
                      <i
                        class="fa-regular fa-comments text-[10px] flex-shrink-0"
                        :class="chat.id === browserChatId ? 'text-primary' : 'opacity-40'"
                        aria-hidden="true"
                      ></i>
                      <span class="flex-1 min-w-0">
                        <span
                          class="block text-sm truncate"
                          :class="chat.id === browserChatId ? 'font-semibold text-primary' : 'text-base-content/80'"
                        >
                          {{ chat.name }}
                        </span>
                        <span class="block text-[10px] opacity-50 truncate">
                          {{ chat.updatedLabel || 'No activity yet' }}
                        </span>
                      </span>
                      <i
                        v-if="chat.id === browserChatId"
                        class="fa-solid fa-check text-[10px] text-primary flex-shrink-0"
                        aria-hidden="true"
                      ></i>
                    </button>

                    <p v-if="!linkedChatOptions.length" class="px-2 py-2 text-xs opacity-60">
                      No chat linked yet — pick one below.
                    </p>
                  </div>

                  <div class="my-1 border-t border-base-content/10"></div>
                  <button
                    role="menuitem"
                    class="w-full flex items-center gap-2 px-2 py-1.5 rounded text-sm text-left hover:bg-base-300 focus:outline-none focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary transition-colors duration-150"
                    @click="browseChatsFromMenu"
                  >
                    <i class="fa-solid fa-list text-[10px] opacity-60 w-3 text-center" aria-hidden="true"></i>
                    All chats…
                  </button>
                  <button
                    role="menuitem"
                    class="w-full flex items-center gap-2 px-2 py-1.5 rounded text-sm text-left hover:bg-base-300 focus:outline-none focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary transition-colors duration-150"
                    @click="newChatFromMenu"
                  >
                    <i class="fa-solid fa-plus text-[10px] opacity-60 w-3 text-center" aria-hidden="true"></i>
                    New chat
                  </button>
                </div>
              </div>

              <!-- Profiles in this coworking conversation. The embedded chat
                   hides its files/profiles strip, so the header is where the
                   active profiles stay visible (avatars + tooltip names) and
                   can be changed. Compact on mobile: avatars only. -->
              <ChatProfileSelector
                v-if="browserChat"
                class="shrink-0"
                :project="browserChatProject"
                :selected-profiles="browserChatProfiles"
                :compact="isMobile"
                label="Profiles"
                icon="fa-solid fa-user-group"
                @profiles-changed="onBrowserChatProfilesChanged"
              />

              <span
                class="badge badge-xs"
                :class="browserChatHasTools ? 'badge-success' : 'badge-ghost'"
                :title="browserChatHasTools ? 'Browser tools active' : 'Browser profile not active'"
              >
                {{ browserChatHasTools ? 'browser tools' : 'AI' }}
              </span>

              <!-- Switch chat: explicit affordance, icon first -->
              <button
                ref="chatSwitchTrigger"
                class="btn btn-xs btn-ghost btn-circle"
                :class="showChatMenu && 'btn-active'"
                title="Switch chat"
                aria-label="Switch chat"
                aria-haspopup="menu"
                :aria-expanded="showChatMenu ? 'true' : 'false'"
                :disabled="chatLoading"
                @click="toggleChatMenu"
              >
                <span v-if="chatLoading" class="loading loading-spinner loading-xs"></span>
                <i v-else class="fa-solid fa-arrow-right-arrow-left text-[11px]"></i>
              </button>
              <button class="btn btn-xs btn-ghost btn-circle" @click="closeChat" title="Close chat" aria-label="Close chat">
                <i class="fa-solid fa-xmark"></i>
              </button>
            </div>
            <div class="flex-1 min-h-0">
              <Chat
                v-if="browserChat"
                ref="browserChat"
                :chat="browserChat"
                :hide-files-header="true"
              />
              <div v-else class="h-full flex items-center justify-center">
                <div class="text-center text-sm opacity-60">
                  <span v-if="chatLoading" class="loading loading-spinner loading-md block mx-auto mb-2"></span>
                  <span>{{ chatLoading ? 'Opening chat...' : 'Chat unavailable' }}</span>
                </div>
              </div>
            </div>
          </div>
        </template>
      </VerticalSplitter>

      <!-- ONE row, never wrapping: the secondary metadata hides on narrow
           panels instead of pushing the actions onto a second line. Only the
           metadata is dimmed — the buttons keep full contrast. -->
      <div class="border-t border-base-content/10 px-2 py-1 flex flex-nowrap items-center gap-1.5 overflow-x-auto overflow-y-hidden whitespace-nowrap text-[11px]">
        <span class="flex-shrink-0 text-base-content/60" :title="chatLabel">
          <i class="fa-solid fa-comments mr-1"></i>{{ chatLabel }}
        </span>
        <span class="flex-shrink-0 hidden lg:inline text-base-content/60">
          <i class="fa-regular fa-clock mr-1"></i>{{ formatDate(selectedSession.last_active) }}
        </span>
        <a
          v-if="selectedSession.vnc_url"
          :href="selectedSession.vnc_url"
          target="_blank"
          rel="noopener noreferrer"
          class="link link-hover flex-shrink-0 hidden xl:inline text-base-content/60"
        >
          <i class="fa-solid fa-up-right-from-square mr-1"></i>Live view
        </a>
        <span class="flex-1"></span>
        <button
          v-if="isBrowserSession"
          class="btn btn-xs flex-shrink-0 gap-1"
          :class="isRecordingFlow ? 'btn-error' : 'btn-outline'"
          :title="isRecordingFlow ? 'Recording in progress — review and save' : 'Record a flow the AI can repeat'"
          aria-haspopup="dialog"
          @click="openRecorder('record')"
        >
          <i class="fa-solid fa-circle-dot" :class="isRecordingFlow ? 'animate-pulse' : ''"></i>
          <span class="hidden md:inline">{{ isRecordingFlow ? 'Recording' : 'Record' }}</span>
        </button>
        <button
          v-if="isBrowserSession"
          class="btn btn-xs btn-ghost flex-shrink-0 gap-1"
          title="Saved recipes and recorded flows"
          aria-haspopup="dialog"
          @click="openRecorder('scripts')"
        >
          <i class="fa-solid fa-book"></i>
          <span class="hidden md:inline">Recipes</span>
        </button>
        <button
          class="btn btn-xs btn-outline gap-1 flex-shrink-0"
          title="Browse the folders this computer has mounted"
          aria-haspopup="dialog"
          @click="showFolders = true"
        >
          <i class="fa-solid fa-folder-open"></i>
          <span class="hidden md:inline">Mapped folders</span>
        </button>
        <button
          class="btn btn-xs btn-secondary flex-shrink-0"
          :disabled="chatLoading"
          :aria-busy="chatLoading ? 'true' : 'false'"
          :title="showChat
            ? 'Focus the chat input'
            : 'Open the chat with the last updated message, or pick one'"
          @click="openLatestChat"
        >
          <span v-if="chatLoading" class="loading loading-spinner loading-xs"></span>
          <i v-else class="fa-regular fa-comments"></i>
          <span class="hidden md:inline">{{ showChat ? 'Focus chat' : 'Chat' }}</span>
        </button>
        <button class="btn btn-xs btn-ghost flex-shrink-0" title="Session settings" @click="startEditingSession">
          <i class="fa-solid fa-gear"></i>
          <span class="hidden md:inline">Settings</span>
        </button>
        <button class="btn btn-xs btn-ghost flex-shrink-0" title="Restart the session" @click="handleRestartSession">
          <i class="fa-solid fa-rotate"></i>
          <span class="hidden md:inline">Restart</span>
        </button>
        <button class="btn btn-xs btn-ghost text-error flex-shrink-0" title="Delete the session" @click="handleDeleteSession">
          <i class="fa-solid fa-trash"></i>
          <span class="hidden md:inline">Delete</span>
        </button>
      </div>
    </template>

    <!-- Mounted folders: the binds of this computer, browsable in place.
         Uses the global <modal>, which re-parents itself to the app root; a
         plain div.modal stays inside this dockview panel and gets clipped. -->
    <modal
      v-if="showFolders"
      close
      title="Mapped folders"
      @close="showFolders = false"
    >
      <CoworkingFoldersBrowser :session="selectedSession" />
    </modal>

    <!-- Record a flow / manage the recipe library. The generated steps are
         the same data `run_browser_script` executes, so the AI can replay a
         recorded flow without re-learning the page. -->
    <modal
      v-if="showRecorder && selectedSession"
      close
      title="Record a flow for the AI to repeat"
      @close="closeRecorder"
    >
      <BrowserRecorder
        :session="selectedSession"
        :recording="recording"
        :preview="recorderPreview"
        :analyzing="recordingReviewing"
        :initial-tab="recorderTab"
        @close="closeRecorder"
        @started="onRecorderStarted"
        @stopped="onRecorderStopped"
        @saved="onRecorderSaved"
        @cancelled="onRecorderCancelled"
        @changed="loadRecordingState"
      />
    </modal>

    <!-- Chat selector: open an existing chat or create a new one.
         Rendered with the global <modal>, which re-parents itself to the app
         root on mount. A plain `div.modal` stays inside this panel, whose
         `overflow-hidden`/transformed ancestors (dockview panels) clipped or
         stacked it behind the panel — the dialog opened but could not be seen,
         which looked exactly like "clicking Chat does nothing". -->
    <modal
      v-if="showChatPicker"
      close
      title="Chat with this computer"
      @close="closeChatPicker"
    >
      <div class="flex flex-col gap-3 md:w-[34rem]">
        <p class="flex items-center gap-1.5 text-xs text-base-content/60 min-w-0">
          <i class="fa-solid fa-window-restore flex-shrink-0" aria-hidden="true"></i>
          <span class="truncate">{{ selectedSession?.name }}</span>
        </p>

        <!-- Why the selector opened instead of a chat -->
        <p
          v-if="pickerReason"
          role="status"
          class="flex items-start gap-1.5 rounded-lg bg-info/10 px-2.5 py-2 text-[11px] text-info"
        >
          <i class="fa-solid fa-circle-info mt-0.5 flex-shrink-0" aria-hidden="true"></i>
          <span class="min-w-0">{{ pickerReason }}</span>
        </p>

        <!-- Chats already linked to this session -->
        <div v-if="linkedChats.length" class="flex flex-col gap-1">
          <p class="text-[10px] font-bold uppercase tracking-wide opacity-50">Linked to this session</p>
          <div class="flex flex-wrap gap-1">
            <button
              v-for="chat in linkedChats"
              :key="chat.id"
              class="btn btn-xs btn-success"
              @click="selectPickerChat(chat)"
            >
              <i class="fa-regular fa-comments" aria-hidden="true"></i>
              {{ chat.name }}
            </button>
          </div>
        </div>

        <label class="flex flex-col gap-1">
          <span class="sr-only">Search existing chats</span>
          <input
            v-model="pickerSearch"
            type="search"
            class="input input-sm input-bordered w-full"
            placeholder="Search existing chats..."
          />
        </label>

        <div class="max-h-64 overflow-y-auto border border-base-content/10 rounded-lg divide-y divide-base-content/10">
          <div v-if="pickerLoading" class="p-6 flex items-center justify-center gap-2 text-sm opacity-70">
            <span class="loading loading-spinner loading-sm"></span> Loading chats...
          </div>
          <div v-else-if="filteredPickerChats.length === 0" class="p-6 text-center text-sm opacity-60">
            {{ pickerError || 'No chats found. Create a new one below.' }}
          </div>
          <button
            v-for="chat in filteredPickerChats"
            :key="chat.id"
            class="w-full text-left px-3 py-2 hover:bg-base-200 transition-colors duration-150"
            @click="selectPickerChat(chat)"
          >
            <div class="flex items-center gap-2">
              <i class="fa-regular fa-comments text-base-content/40" aria-hidden="true"></i>
              <span class="font-medium truncate flex-1">{{ chat.name || 'Untitled chat' }}</span>
              <span
                v-if="linkedChatIds.includes(chat.id)"
                class="badge badge-xs badge-success"
              >linked</span>
            </div>
            <div class="text-[11px] opacity-50 truncate mt-0.5">
              {{ chat.description || chat.board || '' }}
              <span v-if="chatLastMessageAt(chat)"> · {{ formatChatDate(chatLastMessageAt(chat)) }}</span>
            </div>
          </button>
        </div>
      </div>

      <template #footer>
        <button class="btn btn-sm btn-ghost" @click="closeChatPicker">Cancel</button>
        <button class="btn btn-sm btn-primary gap-1" :disabled="chatLoading" @click="createNewBrowserChat">
          <span v-if="chatLoading" class="loading loading-spinner loading-xs"></span>
          <i v-else class="fa-solid fa-plus" aria-hidden="true"></i>
          New chat
        </button>
      </template>
    </modal>

    <!-- Delete confirmation: a <modal> instead of window.confirm(), so the
         dialog is styled, focus-trapped, ESC/backdrop-closable and consistent
         with the confirmation used by the session list. -->
    <ConfirmDialog
      v-if="showDeleteConfirm && selectedSession"
      :title="sessionLabels.deleteTitle"
      :message="deleteConfirmMessage"
      :details="selectedSession.url ? [selectedSession.url] : []"
      hint="The session, its container and the live browser state will be removed. This cannot be undone."
      icon="fa-trash"
      icon-class="text-error"
      confirm-label="Delete"
      confirm-icon="fa-trash"
      confirm-class="btn-error"
      :busy="deleting"
      @confirm="confirmDeleteSession"
      @cancel="cancelDelete"
    />
  </div>
</template>