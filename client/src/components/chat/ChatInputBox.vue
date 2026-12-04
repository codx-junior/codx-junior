<script setup>
import ChatInputToolbar from './ChatInputToolbar.vue'
import EmojiPicker from './EmojiPicker.vue'
import FindReplaceBox from './FindReplaceBox.vue'
</script>

<template>
  <div
    ref="inputContainer"
    class="notion-composer flex flex-col transition-all duration-200 text-sm md:text-base"
    :class="[
      isDraggingOver
        ? 'bg-primary/10 ring-2 ring-primary rounded-lg md:rounded-xl'
        : isFocused
          ? 'ring-1 ring-base-300 shadow-md rounded-lg md:rounded-xl'
          : 'border border-base-content/50 rounded-lg md:rounded-xl hover:bg-base-200 hover:ring-1 hover:ring-base-300'
    ]"
    @dragover.prevent="isDraggingOver = true"
    @dragleave.prevent="isDraggingOver = false"
    @drop.prevent="onDrop"        
  >
    <!-- ── Collapsed pill ── -->
    <!-- Shown on every viewport: the composer collapses when the user activates
         the message section (reading intent), not only on mobile.
         `.stop`: the pill owns its own toggle, the click-outside listener must
         not duplicate it. -->
    <button
      v-if="collapsed"
      type="button"
      class="w-full flex items-center gap-3 px-4 py-3 rounded-lg md:rounded-xl text-left cursor-pointer outline-none focus-visible:ring-2 focus-visible:ring-primary/50"
      aria-label="Expand the message composer"
      title="Expand the message composer"
      @click.stop="$emit('toggle-collapsed')"
    >
      <i class="fa-solid fa-pen text-base-content/40 text-sm shrink-0"></i>
      <span class="text-base-content/40 text-sm flex-1 truncate">{{ placeholder || 'Write a message...' }}</span>
      <!-- Pending attachments / files indicator (previews are hidden while collapsed) -->
      <span
        v-if="attachmentCount || fileCount"
        class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-primary/20 text-primary text-xs font-medium shrink-0"
      >
        <i class="fa-solid fa-paperclip text-[10px]"></i>
        {{ (attachmentCount || 0) + (fileCount || 0) }}
      </span>
      <i class="fa-solid fa-chevron-up text-base-content/30 text-xs"></i>
    </button>

    <!-- ── Full input (hidden while collapsed) ── -->
    <template v-if="!collapsed">
      <!-- Slot: extra content above the textarea (e.g. project selector) -->
      <div v-if="$slots['before-textarea']" class="px-2 md:px-3 pt-2 md:pt-3 pb-1">
        <slot name="before-textarea" />
      </div>

      <!-- Find/Replace Box -->
      <FindReplaceBox
        v-if="showFindReplace"
        :editor-text="getEditorText()"
        @close="showFindReplace = false"
        @find-replace="onFindReplace"
      />

      <!-- Emoji Picker Popup -->
      <EmojiPicker
        v-if="emojiPickerOpen"
        class="px-2 md:px-3 py-2 md:py-2 border-b border-base-100/50"
        :emoji-name="cursorWord.word"
        @emoji="onEmojiSelected"
      />

      <!-- Textarea — ghost style, expands naturally -->
      <div class="relative px-2 md:px-3 pt-2 md:pt-3">
        <textarea
          ref="editor"
          data-ui="chat-input"
          :rows="isMobile ? 2 : 3"
          :title="shortcutHint"
          class="w-full bg-transparent resize-none outline-none text-sm md:text-base text-base-content placeholder:text-base-content/30 leading-relaxed max-h-[40vh]"
          :placeholder="isEditing ? 'Edit your message...' : (placeholder || 'Write something, or @ to mention a file...')"
          @keydown="onKeyDown"
          @paste="$emit('paste', $event)"
          @focus="onFocus"
          @blur="onBlur"
          @input="onInput"
        ></textarea>
      </div>

      <!-- Divider -->
      <div class="mx-2 md:mx-3 border-t border-base-100/50 mt-1"></div>

      <!-- Toolbar -->
      <!-- The voice note recorder lives in the toolbar: it only renders/emits,
           the assistant owns the microphone and the transcription, and the
           composer only uploads the two files the note produced
           (`script .txt` + audio) through the normal upload pipeline. -->
      <ChatInputToolbar
        :waiting="waiting"
        :is-editing="isEditing"
        :is-voice-session="isVoiceSession"
        :searching="searching"
        :read-only="readOnly"
        :selected-model="selectedModel"
        :ai-models="aiModels"
        :images="images"
        :profiles="profiles"
        :selected-profiles="selectedProfiles"
        :project="project"
        :chat-project="chatProject"
        :voice-language-label="voiceLanguageLabel"
        :is-recording="isRecording"
        :recording-label="recordingLabel"
        @send="onSend"
        @cancel-edit="$emit('cancel-edit')"
        @model-changed="$emit('model-changed', $event)"
        @toggle-voice="$emit('toggle-voice')"
        @start-voice-call="$emit('start-voice-call')"
        @open-voice-setup="$emit('open-voice-setup')"
        @remove-image="$emit('remove-image', $event)"
        @preview-image="$emit('preview-image', $event)"
        @profiles-selected="$emit('profiles-selected', $event)"
        @project-changed="$emit('project-changed', $event)"
        @upload-files="$emit('upload-files', $event)"
        @start-voice-note="startVoiceNoteRecording"
        @stop-voice-note="stopVoiceNoteRecording(false)"
        @cancel-voice-note="stopVoiceNoteRecording(true)"
      />
    </template>
  </div>
</template>

<script>
import {
  COMPOSER_ENTER,
  COMPOSER_SHORTCUT_HINT,
  COMPOSER_SHORTCUT_HINT_TOUCH,
  composerKeepsKeyDefault,
  resolveComposerEnterAction
} from '@/utils/composerKeyboard.js'
import { NOTE_MAX_SECONDS, formatNoteTime } from '@/utils/voice/note.js'

export default {
  props: {
    waiting: Boolean,
    isEditing: Boolean,
    isVoiceSession: Boolean,
    searching: Boolean,
    readOnly: Boolean,
    selectedModel: String,
    aiModels: { type: Array, default: () => [] },
    images: { type: Array, default: () => [] },
    voiceLanguageLabel: String,
    profiles: { type: Array, default: () => [] },
    selectedProfiles: { type: Array, default: () => [] },
    // Project the message is addressed to (message.project_id) and the chat's
    // project used as default / override detection.
    project: { type: Object, default: null },
    chatProject: { type: Object, default: null },
    // Chat that owns the composer's unsent draft. It is OPTIONAL and only an
    // explicit value enables the draft feature: a NEW-CHAT composer (quick chat
    // dialogs, "New Task") has no chat yet, so it must never persist its text as
    // the draft of the currently active — and unrelated — chat.
    chatId: { type: [String, Number], default: null },
    // Empty-state hint of the editor. Hosts with a different contract (the
    // harness composer, which starts a ticket rather than a chat turn) pass
    // their own so the composer explains what Enter will do.
    placeholder: { type: String, default: '' },
    cursorWord: { type: Object, default: () => ({}) },
    // Collapsed composer: only the pill is rendered (mobile reading mode, or any
    // viewport after the user activates the message section).
    collapsed: { type: Boolean, default: false },
    // Counters shown on the collapsed pill (previews are hidden while collapsed)
    attachmentCount: { type: Number, default: 0 },
    fileCount: { type: Number, default: 0 }
  },
  emits: [
    'send', 'add-message', 'cancel-edit', 'model-changed',
    'toggle-voice', 'start-voice-call', 'open-voice-setup', 'remove-image', 'preview-image', 'keydown', 'paste',
    'drop', 'profiles-selected', 'project-changed', 'upload-files',
    'focus', 'blur', 'toggle-collapsed', 'update:cursor-word'
  ],
  data() {
    return {
      isFocused: false,
      isDraggingOver: false,
      showFindReplace: false,
      // Draft kept in memory while the composer is collapsed
      collapsedDraft: '',
      // ── Server draft (unsent message) ──
      // Text last synchronised with the server, so identical content is not
      // re-saved on every keystroke.
      draftSavedContent: '',
      // True once the user typed: hydration never overwrites in-progress text.
      draftDirty: false,
      draftTimer: null,
      draftDebounceMs: 700
    }
  },
  computed: {
    isMobile() {
      return this.$ui.isMobile
    },
    // The emoji popup owns Enter: it completes an emoji, it never sends.
    emojiPickerOpen() {
      return Boolean(this.cursorWord?.word?.startsWith(':'))
    },
    // Chat whose unsent draft the composer owns. ONLY the explicit `chatId` prop
    // counts: never the active chat of the store. Falling back to the active chat
    // leaked the text typed while creating a chat/task into an unrelated
    // conversation, which could then hydrate it or overwrite it.
    draftChatId() {
      return this.chatId || null
    },
    // ── Voice note (recorded by the assistant, only mirrored here) ──
    voiceNote() {
      return this.$store?.state?.voice?.note || {}
    },
    isRecording() {
      return Boolean(this.voiceNote.active)
    },
    noteSeconds() {
      return this.voiceNote.seconds || 0
    },
    noteMaxSeconds() {
      return this.voiceNote.maxSeconds || NOTE_MAX_SECONDS
    },
    // Label rendered by the toolbar while recording: "0:12 / 5:00"
    recordingLabel() {
      return `${formatNoteTime(this.noteSeconds)} / ${formatNoteTime(this.noteMaxSeconds)}`
    },
    // Discoverable shortcut hint of the composer (tooltip of the textarea).
    // Mobile has no send shortcut: Enter is a line break there and the send
    // button is the only way to send, so the desktop hint would lie.
    shortcutHint() {
      return this.isMobile ? COMPOSER_SHORTCUT_HINT_TOUCH : COMPOSER_SHORTCUT_HINT
    }
  },
  watch: {
    // The note is taken by the assistant: the composer only mirrors its clock
    // and closes it at the cap, so a forgotten note cannot grow unbounded.
    noteSeconds(seconds) {
      if (!this.isRecording) return
      if (seconds >= this.noteMaxSeconds) this.stopVoiceNoteRecording(false)
    },
    collapsed(collapsed) {
      if (collapsed) {
        // The editor is unmounted while collapsed, keep the draft in memory
        this.collapsedDraft = this.$refs.editor?.value || ''
        // The textarea disappears without firing blur: drop the focus styling
        // so the pill never renders with the editor's focus ring
        this.isFocused = false
        // The recorder controls disappear with the toolbar, never keep the microphone open
        if (this.isRecording) this.stopVoiceNoteRecording(true)
        // Keep the server draft in sync while the textarea is unmounted
        this.scheduleDraftSync()
      } else {
        // Put the draft back as soon as the editor is mounted again
        this.$nextTick(() => this.restoreCollapsedDraft())
      }
    },
    // Chat switched: persist what is still pending for the chat being left, then
    // hydrate the composer with the draft of the chat that is opening.
    draftChatId(chatId, previousChatId) {
      const hadPending = !!this.draftTimer
      const pendingContent = this.getEditorText()
      this.cancelDraftTimer()
      if (hadPending && previousChatId && previousChatId !== chatId) {
        // The pending write belonged to the chat we are leaving
        this.draftWrite(previousChatId, pendingContent)
      }
      this.draftDirty = false
      this.draftSavedContent = ''
      this.hydrateChatDraft()
    }
  },
  mounted() {
    // Mobile: toggle the composer when the user taps inside (expand) or outside (collapse).
    // Desktop collapses on demand (see the `collapsed` prop), so no global listener there.
    document.addEventListener('click', this.onDocumentClick)
    // Recover the draft the user left unsent in this chat
    this.hydrateChatDraft()
  },
  unmounted() {
    document.removeEventListener('click', this.onDocumentClick)
    // Never leave a debounce timer writing for a destroyed composer
    this.cancelDraftTimer()
    // Never leave the assistant recording for a destroyed composer
    if (this.isRecording) this.$store.dispatch('voice/stopVoiceNote', { cancel: true })
  },
  methods: {
    // ── Mobile collapse ─────────────────────────────────────

    // Single authority for the inside/outside transitions.
    // The pill handles its own toggle with `.stop`, so a pill tap never reaches here.
    onDocumentClick(event) {
      if (!this.isMobile || this.isEditing) return
      const insideComposer = this.isInsideComposer(event.target)
      if (this.collapsed) {
        // Tapping the composer area (pill, attachment or files preview) expands it
        if (insideComposer) this.$emit('toggle-collapsed')
      } else if (!insideComposer) {
        // Tapping outside while reading the messages collapses it
        this.$emit('toggle-collapsed')
      }
    },
    isInsideComposer(target) {
      const container = this.$refs.inputContainer
      if (!container || !target) return false
      // The composer also hosts parent rendered items (attachments, message files,
      // intellisense) inside the wrapper marked with data-chat-composer
      const composer = container.closest('[data-chat-composer]') || container
      return composer.contains(target)
    },
    restoreCollapsedDraft() {
      const editor = this.$refs.editor
      if (!editor) return
      editor.value = this.collapsedDraft
      this.autoResize()
    },

    // ── Server draft (unsent message) ──────────────────────

    // Fill the composer with the draft the user left unsent in this chat.
    // It is loaded on its own and NEVER pushed into the message list.
    hydrateChatDraft() {
      const chatId = this.draftChatId
      if (!chatId || this.isEditing || this.readOnly) return
      this.$chats.getChatDraft({ chatId }).then(draft => {
        // The chat may have changed while the request was in flight
        if (this.draftChatId !== chatId) return
        const content = (draft && draft.content) || ''
        this.draftSavedContent = content
        if (!content) return
        // Never overwrite what the user already typed
        if (this.draftDirty) return
        this.$nextTick(() => {
          if (this.draftChatId !== chatId || this.draftDirty) return
          if (this.getEditorText()) return
          this.setEditorText(content)
        })
      }).catch(() => {})
    },
    // Debounced write: at most one request per `draftDebounceMs` while typing.
    scheduleDraftSync() {
      // No owning chat (new-chat composer) ⇒ there is no draft to persist
      if (!this.draftChatId || this.isEditing || this.readOnly) return
      this.cancelDraftTimer()
      this.draftTimer = setTimeout(() => {
        this.draftTimer = null
        this.syncDraftNow()
      }, this.draftDebounceMs)
    },
    cancelDraftTimer() {
      if (this.draftTimer) clearTimeout(this.draftTimer)
      this.draftTimer = null
    },
    // Persist the current composer text when it differs from the last saved one.
    // The store wrapper never throws, so typing is never blocked by a failure.
    syncDraftNow() {
      const chatId = this.draftChatId
      // Without an explicit chatId nothing is read, written or deleted
      if (!chatId || this.isEditing || this.readOnly) return
      const content = this.getEditorText()
      if (content === this.draftSavedContent) return
      this.draftSavedContent = content
      this.draftWrite(chatId, content)
    },
    // Empty text removes the draft, anything else upserts it.
    draftWrite(chatId, content) {
      if (!chatId) return
      if (content) {
        this.$chats.saveChatDraft({ chatId, content })
      } else {
        this.$chats.deleteChatDraft({ chatId })
      }
    },

    // ── Focus handling ──────────────────────────────────────

    onFocus() {
      this.isFocused = true
      this.$emit('focus')
    },
    onBlur(event) {
      const relatedTarget = event.relatedTarget
      const inputContainer = this.$refs.inputContainer

      if (!relatedTarget || !inputContainer?.contains(relatedTarget)) {
        this.isFocused = false
        this.$emit('blur')
      }
    },
    onKeyDown(event) {
      // Check for Ctrl+H to toggle find/replace
      if (event.key === 'h' && (event.ctrlKey || event.metaKey) && !event.shiftKey) {
        event.preventDefault()
        this.showFindReplace = !this.showFindReplace
        if (this.showFindReplace) {
          this.$nextTick(() => this.$refs.findReplace?.focusFindInput())
        }
        return
      }

      // The host gets the FIRST chance to claim the key (the mention popup, edit
      // mode, a host shortcut): a host that wants it calls preventDefault().
      this.$emit('keydown', event)
      if (event.defaultPrevented) {
        event.stopPropagation()
        return
      }

      // Enter sends, Ctrl/Cmd+Enter adds a new line (see utils/composerKeyboard).
      // Mobile inverts it: Enter adds a new line and the send button sends.
      const action = resolveComposerEnterAction(event, {
        suggestionsOpen: this.emojiPickerOpen,
        disabled: this.readOnly || this.waiting,
        mobile: this.isMobile
      })
      if (action === COMPOSER_ENTER.none) return
      // A line break is what the textarea does by default: it is never cancelled,
      // it is only kept away from the host shortcut it used to trigger.
      if (composerKeepsKeyDefault(action)) {
        event.stopPropagation()
        return
      }
      event.preventDefault()
      event.stopPropagation()
      if (action === COMPOSER_ENTER.addMessage) {
        this.$emit('add-message')
        return
      }
      this.onSend()
    },
    onSend() {
      // The API deletes the draft atomically when the message is sent: cancel the
      // pending write so it never re-creates a draft right after sending.
      this.cancelDraftTimer()
      this.draftSavedContent = ''
      this.draftDirty = false
      this.$emit('send')
    },
    onDrop(event) {
      this.isDraggingOver = false
      this.$emit('drop', event)
    },
    onInput() {
      this.autoResize()
      this.updateCursorWord()
      // The user is typing: never let hydration overwrite the composer
      this.draftDirty = true
      this.scheduleDraftSync()
    },
    getEditorText() {
      // While collapsed the editor is unmounted, return the kept draft
      if (!this.$refs.editor) return this.collapsedDraft
      return this.$refs.editor.value || ''
    },
    setEditorText(text) {
      if (this.$refs.editor) {
        this.$refs.editor.value = text
        this.autoResize()
      } else {
        // Composer is collapsed: keep the text so it is restored when expanded
        this.collapsedDraft = text || ''
      }
      // Programmatic change from the parent (send / clear / mention): keep the
      // server draft in sync as well.
      this.scheduleDraftSync()
    },
    appendEditorText(text) {
      if (!this.$refs.editor) {
        // Composer is collapsed: keep the text so it is restored when expanded
        this.collapsedDraft += text || ''
      } else {
        this.$refs.editor.value += text
        this.autoResize()
      }
      this.draftDirty = true
      this.scheduleDraftSync()
    },
    focusEditor() {
      this.$refs.editor?.focus()
    },
    autoResize() {
      const el = this.$refs.editor
      if (!el) return
      el.style.height = 'auto'
      // Small screens: the composer starts at 2 rows and never grows past ~40%
      // of the viewport, so the conversation keeps the reading area. The editor
      // still expands, but only as far as the draft needs on a phone.
      const maxHeight = this.isMobile ? 160 : 320
      el.style.height = Math.min(el.scrollHeight, maxHeight) + 'px'
    },
    getCaretWordInfo() {
      const textarea = this.$refs.editor
      if (!textarea) return {}
      const caretIndex = textarea.selectionStart
      const text = textarea.value
      let wordStart = caretIndex
      while (wordStart > 0 && /\S/.test(text[wordStart - 1])) {
        wordStart--
      }
      return {
        word: text.slice(wordStart, caretIndex),
        caretIndex
      }
    },
    updateCursorWord() {
      const wordInfo = this.getCaretWordInfo()
      this.$emit('update:cursor-word', wordInfo)
    },
    onEmojiSelected({ emoji }) {
      const textarea = this.$refs.editor
      if (!textarea) return

      const text = textarea.value
      const caretIndex = textarea.selectionStart
      
      let emojiStart = caretIndex
      while (emojiStart > 0 && /\S/.test(text[emojiStart - 1])) {
        emojiStart--
      }
      
      const newText = text.slice(0, emojiStart) + emoji + text.slice(caretIndex)
      textarea.value = newText
      
      const newCursorPos = emojiStart + emoji.length
      textarea.selectionStart = newCursorPos
      textarea.selectionEnd = newCursorPos
      
      this.autoResize()
      this.updateCursorWord()
      textarea.focus()
    },
    onFindReplace(payload) {
      const textarea = this.$refs.editor
      if (!textarea) return

      const { type, match, replaceText, findText } = payload

      if (type === 'replace-one' && match) {
        const text = textarea.value
        const newText = text.slice(0, match.index) + replaceText + text.slice(match.index + match.length)
        textarea.value = newText
        textarea.selectionStart = match.index
        textarea.selectionEnd = match.index + replaceText.length
        this.autoResize()
      } else if (type === 'replace-all') {
        const text = textarea.value
        const regex = new RegExp(this.escapeRegex(findText), 'g')
        const newText = text.replace(regex, replaceText)
        textarea.value = newText
        this.autoResize()
      } else if (type === 'scroll' && payload.index !== undefined) {
        textarea.selectionStart = payload.index
        textarea.selectionEnd = payload.index + payload.length
        textarea.focus()
      }
    },
    escapeRegex(str) {
      return str.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    },

    // ── Voice notes (recorded by the assistant) ─────────

    /**
     * The mic never opens its own MediaRecorder: it asks the VOICE ASSISTANT to
     * take the note, so the component that owns the microphone is also the one
     * that writes the script (`POST /api/voice/transcribe`) and produces the two
     * attachments (script + audio). The composer only uploads them.
     */
    async startVoiceNoteRecording() {
      if (this.isRecording || this.readOnly) return
      const chat = this.draftChatId ? this.$storex?.chats?.chats?.[this.draftChatId] : null
      const result = await this.$store.dispatch('voice/startVoiceNote', { chat })
      if (!result?.started) return
      // Escape cancels the recording, matching the rest of the composer shortcuts
      document.addEventListener('keydown', this.onRecordingKeyDown)
    },
    /**
     * Stop (or cancel) the assistant's note and publish what it produced.
     *
     * The assistant resolves with its files, and the composer uploads them
     * through the normal pipeline, so the script and the audio are stored,
     * previewed and removable exactly like any other attachment.
     */
    async stopVoiceNoteRecording(cancel = false) {
      document.removeEventListener('keydown', this.onRecordingKeyDown)
      const result = await this.$store.dispatch('voice/stopVoiceNote', { cancel })
      if (cancel) return
      if (result?.files?.length) this.$emit('upload-files', result.files)
    },
    onRecordingKeyDown(event) {
      if (event.key === 'Escape') {
        event.preventDefault()
        this.stopVoiceNoteRecording(true)
      }
    }
  },
  expose: [
    'getEditorText',
    'setEditorText',
    'appendEditorText',
    'focusEditor',
    'getCaretWordInfo'
  ]
}
</script>
