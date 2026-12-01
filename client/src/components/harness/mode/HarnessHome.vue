<script setup>
/**
 * Harness-mode home: the "Into the Unknown" composer.
 *
 * It reuses the standard chat composer (ChatInputBox + its model/profile
 * selectors and attachment handling) and adds only what harness mode needs:
 * where the chat runs (isolated worktree, or the project checkout shown with
 * the real name of the branch it runs on) and the two execution tiers
 * (Standard / Deep).
 *
 * There is no branch selector: the ticket is bound to the current branch of the
 * project (a `?branch=` deep link still preselects another one), so the
 * `Current branch` toggle is labelled with the real branch name instead.
 */
import { computed, ref } from 'vue'
import ChatInputBox from '@/components/chat/ChatInputBox.vue'
import ChatAttachmentPreview from '@/components/chat/ChatAttachmentPreview.vue'
import ProjectDetailt from '@/components/ProjectDetailt.vue'
import { $storex } from '@/store'
import {
  attachmentFromPaste,
  attachmentPayloads,
  attachmentsFromFiles
} from '@/utils/composerAttachments'
import {
  HARNESS_TIERS,
  HARNESS_WORKSPACES,
  workspaceHint,
  workspaceLabel
} from '@/utils/harnessMode.js'

const props = defineProps({
  // The project the ticket is created in. The picker is the shared
  // `ProjectDetailt` selector, so it reads the project catalogue itself and
  // only reports the chosen project back here.
  project: { type: Object, default: null },
  // The branch the ticket is bound to and the one checked out in the project.
  // With the `worktree` workspace it is the base branch of the task worktree;
  // with `current` the branch checked out in the project checkout.
  branch: { type: String, default: '' },
  currentBranch: { type: String, default: '' },
  // Where the chats run: `worktree` (isolated task branch) or `current`
  // (the project checkout on the selected branch).
  workspaceMode: { type: String, default: 'worktree' },
  mode: { type: String, default: 'standard' },
  profiles: { type: Array, default: () => [] },
  selectedProfiles: { type: Array, default: () => [] },
  models: { type: Array, default: () => [] },
  selectedModel: { type: String, default: '' },
  creating: { type: Boolean, default: false },
  error: { type: String, default: '' }
})

const emit = defineEmits([
  'select-project',
  'update:workspace-mode',
  'update:mode',
  'update:profiles',
  'update:model',
  'submit'
])

const composer = ref(null)

// The branch the ticket runs on: the one it is bound to (a `?branch=` deep
// link, or the "+" of a branch node), falling back to the branch checked out in
// the project. It labels the `current` workspace instead of a branch selector.
const baseBranch = computed(() => String(props.branch || props.currentBranch || '').trim())

/**
 * Label of a workspace button: the real branch name for the `current` checkout,
 * the built-in label (`Worktree`) otherwise.
 */
function workspaceLabelText(workspace) {
  return workspaceLabel(workspace?.id, baseBranch.value)
}

/**
 * Project chosen in the shared `ProjectDetailt` picker.
 *
 * The active project stays untouched: the chosen project becomes a WORKING
 * project of the harness (a node in the left bar) and the project the next
 * ticket is created in. The picker emits the project object; the view (and the
 * API) address it by its id.
 */
function onProjectSelected(target) {
  const id = String(target?.project_id || (typeof target === 'string' ? target : '') || '').trim()
  if (!id || id === String(props.project?.project_id || '').trim()) return
  emit('select-project', id)
}

function onSend() {
  const text = String(composer.value?.getEditorText?.() || '').trim()
  const attachments = attachmentPayloads(pendingAttachments.value)
  if ((!text && !attachments.length) || props.creating) return
  emit('submit', { text, attachments })
  pendingAttachments.value = []
}

function clear() {
  composer.value?.setEditorText?.('')
  pendingAttachments.value = []
}

// Pending attachments of the ticket (pasted screenshot / uploaded file).
// `ChatInputBox` only EMITS `paste` and `upload-files`; converting them into
// chat attachments is the host's job, like Chat.vue does for a full chat.
const pendingAttachments = ref([])
function notifyError(text) {
  $storex.ui?.addNotification?.({ text, type: 'error' })
}

async function onUploadFiles(files) {
  const prepared = await attachmentsFromFiles(files, notifyError)
  if (!prepared.length) return
  pendingAttachments.value = [...pendingAttachments.value, ...prepared]
}

async function onPaste(event) {
  const attachment = await attachmentFromPaste(event, notifyError)
  if (!attachment) return
  event?.preventDefault?.()
  event?.stopPropagation?.()
  pendingAttachments.value = [...pendingAttachments.value, attachment]
}

function removeAttachment(index) {
  pendingAttachments.value = pendingAttachments.value.filter((_, ix) => ix !== index)
}

function onAttachmentUpdated({ index, attachment }) {
  if (!attachment || index < 0) return
  pendingAttachments.value = pendingAttachments.value.map((item, ix) =>
    ix === index ? attachment : item
  )
}

async function onDrop(event) {
  const files = Array.from(event?.dataTransfer?.files || [])
  if (files.length) await onUploadFiles(files)
}

// Enter sends, Shift+Enter adds a newline (the chat composer convention).
function onKeyDown(event) {
  if (event.key !== 'Enter' || event.shiftKey || event.isComposing) return
  event.preventDefault()
  onSend()
}

defineExpose({ clear })
</script>

<template>
  <div class="h-full overflow-y-auto flex flex-col">
    <div class="flex-1 flex flex-col items-center justify-center px-4 py-10 sm:py-16">
      <div class="w-full max-w-3xl flex flex-col gap-6">
        <!-- Title -->
        <div class="flex items-center justify-center gap-2 flex-wrap">
          <h1 class="text-2xl sm:text-4xl font-semibold tracking-tight text-center">Into the Unknown</h1>
          <span class="badge badge-xs bg-primary/15 border-0 text-primary text-[9px] font-bold uppercase tracking-widest">
            Preview
          </span>
        </div>
        <p class="text-center text-xs sm:text-sm text-base-content/50 -mt-3">
          Give the harness a ticket. It investigates, fixes, tests and writes the report.
        </p>

        <!-- Composer (standard chat composer + harness controls) -->
        <ChatInputBox
          ref="composer"
          :waiting="creating"
          :ai-models="models"
          :profiles="profiles"
          :selected-profiles="selectedProfiles"
          :selected-model="selectedModel"
          :project="null"
          :chat-project="null"
          placeholder="Describe the ticket — what is broken, expected behaviour, acceptance…"
          :attachment-count="pendingAttachments.length"
          @send="onSend"
          @keydown="onKeyDown"
          @paste="onPaste"
          @drop="onDrop"
          @upload-files="onUploadFiles"
          @model-changed="emit('update:model', $event)"
          @profiles-selected="emit('update:profiles', $event)"
        >
          <template #before-textarea>
            <div class="flex flex-wrap items-center gap-2">
              <!-- Where the chat runs: isolated worktree or the current checkout -->
              <div class="flex items-center rounded-lg border border-base-content/15 bg-base-100/40 p-0.5" role="group" aria-label="Workspace">
                <button
                  v-for="workspace in HARNESS_WORKSPACES"
                  :key="workspace.id"
                  type="button"
                  class="flex items-center gap-1.5 rounded-md px-2 py-1 text-[11px] transition-colors"
                  :class="workspaceMode === workspace.id
                    ? 'bg-primary/20 text-primary font-semibold'
                    : 'text-base-content/45 hover:text-base-content/80'"
                  :title="workspaceHint(workspace.id, baseBranch)"
                  :aria-pressed="workspaceMode === workspace.id"
                  @click="emit('update:workspace-mode', workspace.id)"
                >
                  <i :class="workspace.icon" class="text-[10px]"></i>
                  {{ workspaceLabelText(workspace) }}
                </button>
              </div>

              <!-- Project: the workspace the ticket is created in. It reuses
                   the shared `ProjectDetailt` selector (the same picker the
                   chat toolbar and the sidebar use) instead of a dropdown. -->
              <div class="shrink-0 w-36 sm:w-44">
                <ProjectDetailt
                  :model-value="project"
                  placeholder="Project"
                  @select="onProjectSelected"
                />
              </div>

              <!-- Execution tier -->
              <div class="flex items-center rounded-lg border border-base-content/15 bg-base-100/40 p-0.5" role="group" aria-label="Harness tier">
                <button
                  v-for="tier in HARNESS_TIERS"
                  :key="tier.id"
                  type="button"
                  class="flex items-center gap-1.5 rounded-md px-2 py-1 text-[11px] transition-colors"
                  :class="mode === tier.id
                    ? 'bg-base-content/10 text-base-content font-medium'
                    : 'text-base-content/45 hover:text-base-content/80'"
                  :title="tier.hint"
                  :aria-pressed="mode === tier.id"
                  @click="emit('update:mode', tier.id)"
                >
                  <i :class="tier.icon" class="text-[10px]"></i>
                  {{ tier.label }}
                </button>
              </div>

              <span class="text-[10px] text-base-content/30 truncate">{{ workspaceHint(workspaceMode, baseBranch) }}</span>
            </div>
          </template>
        </ChatInputBox>

        <!-- Pasted / uploaded attachments of the ticket. The standard preview
             renders real image thumbnails (data: URL) and the full-size modal. -->
        <ChatAttachmentPreview
          v-if="pendingAttachments.length"
          :attachments="pendingAttachments"
          size="sm"
          @remove-attachment="removeAttachment"
          @update-attachment="onAttachmentUpdated"
        />

        <div v-if="error" class="alert alert-error text-xs py-2">
          <i class="fa-solid fa-triangle-exclamation"></i>
          {{ error }}
        </div>

        <!-- What the harness does, in one line each -->
        <div class="flex flex-wrap items-center justify-center gap-1.5 text-[10px] text-base-content/40">
          <span class="inline-flex items-center gap-1 rounded-full border border-base-content/10 px-2 py-0.5">
            <i class="fa-solid fa-magnifying-glass"></i> investigates
          </span>
          <span class="inline-flex items-center gap-1 rounded-full border border-base-content/10 px-2 py-0.5">
            <i class="fa-solid fa-pen-to-square"></i> implements
          </span>
          <span class="inline-flex items-center gap-1 rounded-full border border-base-content/10 px-2 py-0.5">
            <i class="fa-solid fa-flask-vial"></i> tests
          </span>
          <span class="inline-flex items-center gap-1 rounded-full border border-base-content/10 px-2 py-0.5">
            <i class="fa-solid fa-file-lines"></i> reports
          </span>
        </div>
      </div>
    </div>
  </div>
</template>
