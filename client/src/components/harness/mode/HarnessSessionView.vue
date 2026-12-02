<script setup>
/**
 * One harness session, rendered with the SAME transcript as every chat.
 *
 * The earlier version reimplemented the conversation as a list of "exchanges"
 * (ticket → activity → last assistant answer). That hid messages: a task chat
 * routinely has several assistant turns and the task-mode cleanup archived the
 * previous ones, so the harness showed only the last reply and the agent lost
 * its own history on the next turn.
 *
 * A harness session is a normal codx-junior task chat, so the view now uses
 * `ChatMessageList` + `ChatEntry` (the components `Chat.vue` renders) with a
 * harness lens:
 *
 *   • every persisted message is visible (never "archived"),
 *   • the appended harness contract is stripped from the ticket,
 *   • suggested replies stay clickable on every assistant turn,
 *   • attachments, images, tool timelines and the composer are the chat ones.
 *
 * Only the harness extras stay local: the effort selector, the changed-files
 * block, the optional orchestration run and the session audit log.
 */
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import ChatMessageList from '@/components/chat/ChatMessageList.vue'
import ChatInputBox from '@/components/chat/ChatInputBox.vue'
import ChatAttachmentPreview from '@/components/chat/ChatAttachmentPreview.vue'
import HarnessFiles from './HarnessFiles.vue'
import { $storex } from '@/store'
import {
  attachmentFromPaste,
  attachmentPayloads,
  attachmentsFromFiles
} from '@/utils/composerAttachments'
import {
  diffFiles,
  formatDuration,
  formatTokens,
  harnessTranscript
} from '@/utils/harnessSteps.js'
import { HARNESS_TIERS, tierHint, workspaceLabel } from '@/utils/harnessMode.js'

const props = defineProps({
  session: { type: Object, default: null },
  detail: { type: Object, default: null },
  chat: { type: Object, default: null },
  loading: { type: Boolean, default: false },
  busy: { type: Boolean, default: false },
  error: { type: String, default: '' },
  models: { type: Array, default: () => [] },
  // Effort tier selected for the NEXT turn (`standard` / `deep`). It is
  // reachable from the session header, not only from the new-session composer.
  mode: { type: String, default: 'standard' },
  // Git actions of the changed-files block: a merge is in flight / its outcome.
  merging: { type: Boolean, default: false },
  mergeResult: { type: Object, default: null }
})

const emit = defineEmits([
  'back',
  'open-sessions',
  'open-chat',
  'open-git',
  'merge',
  'open-diagnostics',
  'open-project',
  'stop',
  'send',
  'refresh',
  'update:mode'
])

const messageList = ref(null)
const composer = ref(null)

// ── Composer height on small screens ───────────────────────────────────────
// Reading intent: on a phone the composer starts COLLAPSED — only its pill is
// rendered — so the transcript owns the screen; tapping the pill expands it
// again (and focuses the editor). This is the contract every other chat has
// (Chat.vue `inputCollapsed`); the harness session view was the only chat that
// kept a three-row editor pinned at the bottom of a phone screen.
const composerCollapsed = ref($storex.ui.isMobile)

function toggleComposerCollapsed() {
  composerCollapsed.value = !composerCollapsed.value
  if (!composerCollapsed.value) {
    nextTick(() => composer.value?.focusEditor?.())
  }
}

// ── Waiting messages ───────────────────────────────────────────────────────
// A message written while the session is working is QUEUED: the backend runner
// processes it after the running turn, one after another. Until then it has no
// assistant response (the engine stamps `reply_to` on the response message it
// opens before the AI call), so it is rendered with a "Waiting…" badge and a
// "Run now" action that starts a parallel turn instead of waiting.
const isRunning = computed(() => String(props.session?.phase || '').toLowerCase() === 'running')

const answeredIds = computed(() => {
  const ids = new Set()
  for (const message of props.chat?.messages || []) {
    if (message?.role !== 'assistant') continue
    if (message.reply_to) ids.add(String(message.reply_to))
  }
  return ids
})

const waitingMessages = computed(() => {
  if (!isRunning.value) return []
  return (props.chat?.messages || [])
    .filter(message => message?.role === 'user')
    .filter(message => !message.unsent && !message.hide)
    .filter(message => !answeredIds.value.has(String(message.doc_id || '')))
    .filter(message => String(message.content || '').trim())
})

/** One-line preview of a waiting message (the badge/action stay on the row). */
function waitingPreview(message) {
  const text = String(message?.content || '').trim().replace(/\s+/g, ' ')
  return text.length > 120 ? `${text.slice(0, 117)}…` : text
}

/** "Run now": process this waiting message in PARALLEL with the running turn. */
async function runWaitingNow(message) {
  const id = props.session?.session_id || props.chat?.id
  if (!id || !message?.doc_id) return
  try {
    await $storex.harness.runNow({ id, message_id: message.doc_id })
    emit('refresh')
  } catch (error) {
    notifyError(`Could not run the message now: ${error?.message || error}`)
  }
}
const followModel = ref('')

/**
 * Messages of the chat with the harness contract removed and archived flags
 * cleared. The chats store owns the original objects (streaming updates keep
 * arriving); this list is only the transcript projection.
 */
const messages = computed(() =>
  harnessTranscript(props.chat?.messages?.length
    ? props.chat.messages
    : (props.detail?.chat?.messages || []))
)

const summary = computed(() => props.session || props.detail?.session || null)
const metrics = computed(() => props.detail?.metrics || {})
const files = computed(() => diffFiles(props.detail?.diff))

// Where the persisted chat runs. `worktree` (default for legacy sessions) has
// its own task branch; `current` runs in the project checkout on the ticket
// branch and leaves the changes in the working tree.
const workspaceMode = computed(() =>
  String(summary.value?.workspace_mode || 'worktree').toLowerCase() === 'current'
    ? 'current'
    : 'worktree'
)
// The branch with the delivered work: the task branch of the worktree, or the
// ticket branch when the session runs in the checkout.
const sessionBranch = computed(() =>
  props.detail?.workspace?.branch ||
  summary.value?.branch ||
  ''
)
// Header label: the REAL branch name for a `current` session (the composer has
// no branch selector, so the header must name the branch), `Worktree` otherwise.
const workspaceLabelText = computed(() =>
  workspaceLabel(workspaceMode.value, workspaceMode.value === 'current' ? sessionBranch.value : '')
)
const reviewBranch = computed(() => props.detail?.workspace?.branch || '')

const phase = computed(() => String(summary.value?.phase || '').toLowerCase())
const lastMessage = computed(() => messages.value[messages.value.length - 1] || null)

// ── "Working" must mean a turn is really running ────────────────────────────
// The session used to read a trailing USER message as work in progress forever:
// a message queued when the background turn never started (or a stop nobody
// closed) left the header on "Working" while nothing executed, and the stop
// button cancelled a turn that did not exist — it looked dead. The newest
// unanswered message only counts as running for a short grace window; after that
// the session is `stalled` and the header offers Reset, which closes the stuck
// turn so a new message starts a fresh one.
const STOP_GRACE_MS = 120000
const clock = ref(Date.now())
let clockTimer = null
onMounted(() => {
  clockTimer = setInterval(() => { clock.value = Date.now() }, 15000)
})
onUnmounted(() => {
  if (clockTimer) clearInterval(clockTimer)
  clockTimer = null
})

/** Age of a message in ms (0 when it carries no usable timestamp). */
function messageAge(message) {
  const stamp = message?.updated_at || message?.created_at || ''
  const at = stamp ? new Date(stamp).getTime() : 0
  if (!at || Number.isNaN(at)) return 0
  return Math.max(0, clock.value - at)
}

const live = computed(() => {
  // The backend is authoritative: a real turn in progress is always live.
  if (phase.value === 'running') return true
  const last = lastMessage.value
  if (!last) return false
  if (last.role === 'assistant') return last.done === false && phase.value !== 'failed'
  if (last.role !== 'user' || phase.value === 'failed') return false
  // A just-sent ticket/follow-up is pending until its assistant turn starts.
  const age = messageAge(last)
  return age > 0 && age < STOP_GRACE_MS
})

/** An unanswered message left behind by a turn that never ran. */
const stalled = computed(() => !live.value && lastMessage.value?.role === 'user')

/** Stop is offered whenever there is something to stop OR to reset. */
const canStop = computed(() => (
  live.value || stalled.value || phase.value === 'running' || phase.value === 'failed'
))
const stopTitle = computed(() => (
  live.value
    ? 'Stop the running turn'
    : 'Reset this task: close the stuck turn so a new message can restart it'
))

// ── Header metadata ────────────────────────────────────────────────────────
// The mobile pass pushed effort/branch/model behind `hidden sm:inline`, so the
// phone header ended up with nothing but the project name. Effort and branch are
// what the header is read for, so they are rendered on every screen; the verbose
// facts (model, profiles, tools) stay desktop only.
const effortTier = computed(() => (
  HARNESS_TIERS.find(tier => tier.id === props.mode) || HARNESS_TIERS[0] || null
))
const effortLabel = computed(() => effortTier.value?.shortLabel || props.mode || 'standard')
const branchLabel = computed(() => sessionBranch.value || workspaceLabelText.value)

const processing = computed(() => props.busy || live.value)

const status = computed(() => {
  if (live.value) {
    return { label: 'Working', icon: 'fa-solid fa-circle-notch fa-spin', badge: 'badge-info' }
  }
  if (phase.value === 'failed') {
    return { label: 'Failed', icon: 'fa-solid fa-circle-xmark', badge: 'badge-error' }
  }
  if (phase.value === 'done') {
    return { label: 'Completed', icon: 'fa-solid fa-circle-check', badge: 'badge-success' }
  }
  if (stalled.value) {
    return { label: 'Stalled', icon: 'fa-solid fa-circle-pause', badge: 'badge-warning' }
  }
  return { label: 'Ready', icon: 'fa-regular fa-clock', badge: 'badge-ghost' }
})

const durationSeconds = computed(() => {
  const value = summary.value?.duration_seconds ?? metrics.value?.duration_seconds
  return Number(value) || 0
})

const durationLabel = computed(() => {
  if (!durationSeconds.value) return ''
  if (live.value) return `Working for ${formatDuration(durationSeconds.value)}`
  if (phase.value === 'failed') return `Failed after ${formatDuration(durationSeconds.value)}`
  if (phase.value === 'done') return `Completed in ${formatDuration(durationSeconds.value)}`
  return formatDuration(durationSeconds.value)
})

const tokenLabel = computed(() => {
  const total = (Number(metrics.value?.input_tokens) || 0) + (Number(metrics.value?.output_tokens) || 0)
  return total ? `${formatTokens(total)} tokens` : ''
})

const toolCount = computed(() => Number(metrics.value?.tool_calls) || 0)

const projectName = computed(() => {
  const current = $storex.projects?.activeProject
  return current?.project_name || ''
})

// ── Composer (follow-up turn) ─────────────────────────────────────────────

const pendingAttachments = ref([])

function notifyError(text) {
  $storex.ui?.addNotification?.({ text, type: 'error' })
}

// ── Phone header (one row) ────────────────────────────────────────────────
// A phone cannot afford the desktop action row: wrapped over two or three
// lines it occupied a third of the screen. The secondary actions live in a
// `<details>` dropdown that has to be closed after the action runs.
const overflowMenu = ref(null)

function runFromOverflow(action) {
  if (overflowMenu.value) overflowMenu.value.open = false
  if (typeof action === 'function') action()
}

async function onUploadFiles(files) {
  const prepared = await attachmentsFromFiles(files, notifyError)
  if (!prepared.length) return
  pendingAttachments.value = [...pendingAttachments.value, ...prepared]
}

async function onPaste(event) {
  const attachment = await attachmentFromPaste(event, notifyError)
  if (!attachment) return
  // The image IS the message: do not let the paste also dump markup.
  event?.preventDefault?.()
  event?.stopPropagation?.()
  pendingAttachments.value = [...pendingAttachments.value, attachment]
}

async function onDrop(event) {
  const files = Array.from(event?.dataTransfer?.files || [])
  if (files.length) await onUploadFiles(files)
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

/**
 * Send the follow-up currently in the composer (or the payload of a clicked
 * suggested reply).
 *
 * @param {{text?: string, attachments?: object[]}|null} [explicit] Reply to
 *   send instead of the composer content.
 */
function sendFollowUp(explicit = null) {
  const text = String(
    explicit?.text ?? composer.value?.getEditorText?.() ?? ''
  ).trim()
  const attachments = explicit?.attachments ?? attachmentPayloads(pendingAttachments.value)
  // A running turn never blocks the composer: the message is appended and the
  // runner processes it as soon as the current turn finishes.
  if (!text && !attachments.length) return
  emit('send', { text, model: followModel.value, attachments })
  if (!explicit) pendingAttachments.value = []
}

function onSend() {
  sendFollowUp()
}

/**
 * A suggested reply was clicked. It is sent as the next user message when the
 * composer is idle; with a draft or pending attachment it is appended to the
 * composer instead, so nothing typed by the user is lost.
 */
function onAnswerOption({ option } = {}) {
  const value = String(option?.value ?? option?.label ?? '').trim()
  if (!value || props.busy || live.value) return
  const draft = String(composer.value?.getEditorText?.() || '').trim()
  if (draft || pendingAttachments.value.length) {
    composer.value?.setEditorText?.(draft ? `${draft} ${value}` : value)
    return
  }
  sendFollowUp({ text: value, attachments: [] })
}

function clearComposer() {
  composer.value?.setEditorText?.('')
  pendingAttachments.value = []
}

function scrollToBottom() {
  nextTick(() => messageList.value?.scrollToBottom?.(true))
}

defineExpose({ clearComposer, scrollToBottom })

// A completed session opens at the top (the ticket + the report); only a live
// session follows the stream to the bottom.
watch(
  () => messages.value.length,
  () => {
    if (live.value) scrollToBottom()
  }
)
watch(
  () => messages.value[messages.value.length - 1]?.content,
  () => {
    if (live.value) scrollToBottom()
  }
)
</script>

<template>
  <div class="h-full min-h-0 flex flex-col">
    <!-- Header. On a phone the session OWNS the top bar: the harness view hides
         its own bar while a session is open, so the drawer button, the title and
         the actions live here and the whole bar stays ONE ~44px row. The
         metadata block and the full action row are `sm:` and up. -->
    <header class="shrink-0 flex flex-nowrap items-center gap-1.5 px-2 py-1 border-b border-base-content/10 bg-base-200/30 sm:flex-wrap sm:gap-2 sm:px-5 sm:py-2.5">
      <button
        v-if="$storex.ui.isMobile"
        type="button"
        class="btn btn-ghost btn-xs btn-square"
        title="Sessions"
        aria-label="Open the sessions"
        @click="emit('open-sessions')"
      >
        <i class="fa-solid fa-bars"></i>
      </button>
      <div class="min-w-0 flex-1">
        <div class="flex items-center gap-1.5 min-w-0 sm:gap-2">
          <h2 class="text-[13px] font-semibold truncate sm:text-sm">{{ summary?.name || 'Harness session' }}</h2>
          <span class="badge badge-sm gap-1 shrink-0" :class="status.badge">
            <i :class="status.icon" class="text-[9px]"></i>
            {{ status.label }}
          </span>
        </div>
        <!-- Phone: project · duration · tokens · effort · branch on ONE
             clipped line; desktop: the complete metadata set, wrapping freely.
             Effort and branch are NEVER hidden: they are what the header is read
             for, and the mobile pass had dropped them entirely. -->
        <div class="flex items-center gap-2 text-[11px] text-base-content/40 mt-0.5 flex-nowrap overflow-hidden whitespace-nowrap sm:flex-wrap sm:overflow-visible sm:whitespace-normal">
          <button
            v-if="projectName"
            type="button"
            class="inline-flex min-w-0 items-center gap-1 hover:text-base-content/70"
            @click="emit('open-project')"
          >
            <i class="fa-regular fa-folder shrink-0"></i><span class="truncate">{{ projectName }}</span>
          </button>
          <span v-if="durationLabel" class="shrink-0">{{ durationLabel }}</span>
          <span v-if="tokenLabel" class="shrink-0">· {{ tokenLabel }}</span>
          <span v-if="toolCount" class="hidden shrink-0 sm:inline">· {{ toolCount }} tools</span>
          <span v-if="summary?.profiles?.length" class="hidden shrink-0 font-mono sm:inline">· {{ summary.profiles.join(', ') }}</span>
          <!-- Effort: the tier the NEXT turn runs with. -->
          <span class="shrink-0 inline-flex items-center gap-1" :title="`Effort: ${tierHint(mode)}`">
            · <i :class="effortTier?.icon" class="text-[9px]"></i> {{ effortLabel }}
          </span>
          <!-- Branch / workspace: the worktree task branch, or the branch a
               `current` session runs in. -->
          <span
            v-if="branchLabel"
            class="shrink-0 inline-flex min-w-0 items-center gap-1 max-w-44"
            :title="branchLabel"
          >
            · <i
              :class="workspaceMode === 'worktree' ? 'fa-solid fa-code-fork' : 'fa-solid fa-code-branch'"
              class="text-[9px]"
            ></i>
            <span class="truncate">{{ branchLabel }}</span>
          </span>
          <span v-if="summary?.model" class="hidden shrink-0 truncate font-mono max-w-40 sm:inline" :title="summary.model">· {{ summary.model }}</span>
        </div>
      </div>

      <!-- Desktop: every action inline. -->
      <div class="hidden items-center gap-1 shrink-0 sm:flex">
        <!-- Effort: always reachable, also while continuing a session. -->
        <div class="join" role="group" aria-label="Effort">
          <button
            v-for="tier in HARNESS_TIERS"
            :key="tier.id"
            type="button"
            class="join-item btn btn-xs gap-1"
            :class="mode === tier.id ? 'btn-primary' : 'btn-ghost'"
            :title="tier.hint"
            :aria-pressed="mode === tier.id"
            @click="emit('update:mode', tier.id)"
          >
            <i :class="tier.icon" class="text-[9px]"></i>
            <span class="hidden sm:inline">{{ tier.shortLabel }}</span>
          </button>
        </div>
        <button
          v-if="canStop"
          type="button"
          class="btn btn-xs gap-1"
          :class="live ? 'btn-error btn-outline' : 'btn-warning btn-outline'"
          :title="stopTitle"
          @click="emit('stop')"
        >
          <span v-if="busy" class="loading loading-spinner loading-xs"></span>
          <i v-else :class="live ? 'fa-solid fa-stop text-[9px]' : 'fa-solid fa-rotate-left text-[9px]'"></i>
          {{ live ? 'Stop' : 'Reset' }}
        </button>
        <button
          v-if="chat"
          type="button"
          class="btn btn-xs btn-ghost gap-1"
          title="Open the task card with its full chat UI"
          @click="emit('open-chat')"
        >
          <i class="fa-solid fa-up-right-from-square text-[10px]"></i>
          <span class="hidden sm:inline">Task</span>
        </button>
        <button
          type="button"
          class="btn btn-xs btn-ghost gap-1"
          :disabled="!reviewBranch"
          :title="reviewBranch
            ? `Review ${reviewBranch} in the Git view`
            : 'This session runs in the current checkout: review its changes in the Git view'"
          @click="emit('open-git')"
        >
          <i class="fa-solid fa-code-branch text-[10px]"></i>
          <span class="hidden sm:inline">Git</span>
        </button>
        <button
          type="button"
          class="btn btn-xs btn-ghost btn-square"
          title="Refresh the session"
          :disabled="loading"
          @click="emit('refresh')"
        >
          <i class="fa-solid fa-rotate text-[10px]" :class="{ 'animate-spin': loading }"></i>
        </button>
        <button
          type="button"
          class="btn btn-xs btn-ghost btn-square"
          title="Harness diagnostics"
          @click="emit('open-diagnostics')"
        >
          <i class="fa-solid fa-heart-pulse text-[10px]"></i>
        </button>
      </div>

      <!-- Phone: only Stop stays inline (it must be one tap away); everything
           else is in the overflow menu, so the bar never wraps. -->
      <div class="flex items-center gap-1 shrink-0 sm:hidden">
        <!-- Stop / Reset is ONE tap away and is never disabled: it is the only
             control that rescues a session stuck on "Working" with no turn
             running, and disabling it while a send is in flight made the button
             look dead on a phone. -->
        <button
          v-if="canStop"
          type="button"
          class="btn btn-xs btn-square"
          :class="live ? 'btn-error btn-outline' : 'btn-warning btn-outline'"
          :title="stopTitle"
          :aria-label="stopTitle"
          @click="emit('stop')"
        >
          <span v-if="busy" class="loading loading-spinner loading-xs"></span>
          <i v-else :class="live ? 'fa-solid fa-stop text-[9px]' : 'fa-solid fa-rotate-left text-[9px]'"></i>
        </button>
        <details ref="overflowMenu" class="dropdown dropdown-end">
          <summary
            class="btn btn-ghost btn-xs btn-square"
            title="Session actions"
            aria-label="Session actions"
          >
            <i class="fa-solid fa-ellipsis-vertical"></i>
          </summary>
          <ul class="menu dropdown-content z-40 mt-1 w-56 rounded-box bg-base-100 p-1 shadow">
            <li>
              <button type="button" @click="runFromOverflow(() => emit('back'))">
                <i class="fa-solid fa-plus w-4"></i>New task
              </button>
            </li>
            <li v-if="chat">
              <button type="button" @click="runFromOverflow(() => emit('open-chat'))">
                <i class="fa-solid fa-up-right-from-square w-4"></i>Task card
              </button>
            </li>
            <li>
              <button
                type="button"
                :disabled="!reviewBranch"
                @click="runFromOverflow(() => emit('open-git'))"
              >
                <i class="fa-solid fa-code-branch w-4"></i>Git
              </button>
            </li>
            <li>
              <button type="button" @click="runFromOverflow(() => emit('refresh'))">
                <i class="fa-solid fa-rotate w-4"></i>Refresh
              </button>
            </li>
            <li>
              <button type="button" @click="runFromOverflow(() => emit('open-diagnostics'))">
                <i class="fa-solid fa-heart-pulse w-4"></i>Diagnostics
              </button>
            </li>
            <li class="menu-title">Effort</li>
            <li v-for="tier in HARNESS_TIERS" :key="tier.id">
              <button
                type="button"
                :class="mode === tier.id ? 'active' : ''"
                :aria-pressed="mode === tier.id"
                :title="tier.hint"
                @click="runFromOverflow(() => emit('update:mode', tier.id))"
              >
                <i :class="tier.icon" class="w-4"></i>{{ tier.shortLabel }}
              </button>
            </li>
          </ul>
        </details>
      </div>
    </header>

    <div v-if="error" class="shrink-0 alert alert-error text-xs py-2 mx-3 mt-2">
      <i class="fa-solid fa-triangle-exclamation"></i>
      {{ error }}
    </div>

    <!-- The transcript is the standard chat list + entry components. -->
    <ChatMessageList
      v-if="chat"
      ref="messageList"
      class="flex-1 min-h-0"
      :chat="chat"
      :messages="messages"
      :harness="true"
      :processing="processing"
      @answer-option="onAnswerOption"
    >
      <template #transcript-header>
        <div
          v-if="loading && !messages.length"
          class="flex items-center gap-2 text-xs text-base-content/40 py-10 justify-center"
        >
          <span class="loading loading-spinner loading-sm"></span>
          Loading session…
        </div>
      </template>

      <template #transcript-footer>
        <!-- Files changed on the session branch. -->
        <HarnessFiles
          v-if="detail"
          :files="files"
          :branch="sessionBranch"
          :workspace="detail.workspace"
          :diff="detail.diff"
          :merging="merging"
          :merge-result="mergeResult"
          class="mt-4"
          @view-diff="emit('open-git')"
          @merge="emit('merge')"
        />

        <!-- Orchestration run (when the session promoted itself to a run). -->
        <div v-if="detail?.run" class="mt-3 rounded-xl border border-base-content/10 bg-base-200/30 px-3 py-2">
          <div class="flex items-center gap-2 text-xs">
            <i class="fa-solid fa-diagram-project text-base-content/40"></i>
            <span class="font-semibold">Run</span>
            <span class="badge badge-ghost badge-xs">{{ detail.run.status }}</span>
            <span class="text-[11px] text-base-content/40">{{ detail.run.progress }}%</span>
          </div>
          <div class="mt-2 flex flex-col gap-1">
            <div
              v-for="step in detail.run.steps"
              :key="step.id"
              class="flex items-center gap-2 text-[11px] text-base-content/60"
            >
              <i
                class="w-3 text-center text-[9px]"
                :class="step.status === 'done'
                  ? 'fa-solid fa-circle-check text-success'
                  : step.status === 'failed'
                    ? 'fa-solid fa-circle-xmark text-error'
                    : 'fa-regular fa-clock text-base-content/30'"
              ></i>
              <span class="truncate">{{ step.title }}</span>
            </div>
          </div>
        </div>

        <!-- Audit trail of this session. -->
        <details v-if="detail?.audit?.length" class="mt-3 rounded-xl border border-base-content/10 bg-base-200/20 px-3 py-2">
          <summary class="text-[11px] text-base-content/45 cursor-pointer select-none">
            Session log ({{ detail.audit.length }})
          </summary>
          <div class="mt-2 flex flex-col gap-1 max-h-56 overflow-y-auto">
            <div
              v-for="(entry, index) in detail.audit.slice(0, 60)"
              :key="`${entry.ts}-${index}`"
              class="flex items-start gap-2 text-[10px] text-base-content/45"
            >
              <span class="font-mono shrink-0">{{ String(entry.ts || '').slice(11, 19) }}</span>
              <span class="font-semibold shrink-0">{{ entry.event }}</span>
              <span class="truncate">{{ entry.message || entry.request || '' }}</span>
            </div>
          </div>
        </details>
      </template>

      <template #input>
        <ChatInputBox
          ref="composer"
          :waiting="loading"
          :ai-models="models"
          :profiles="[]"
          :selected-model="followModel"
          :project="null"
          :chat-project="null"
          :collapsed="composerCollapsed"
          :attachment-count="pendingAttachments.length"
          placeholder="Message or run a task…"
          @send="onSend"
          @toggle-collapsed="toggleComposerCollapsed"
          @paste="onPaste"
          @drop="onDrop"
          @upload-files="onUploadFiles"
          @model-changed="followModel = $event"
        />

        <!-- Waiting messages: written while a previous one is being processed.
             They run one after another unless the user runs one now, in which
             case the turn starts immediately in parallel. -->
        <div
          v-if="waitingMessages.length"
          class="mt-2 rounded-lg border border-warning/30 bg-warning/5 px-3 py-2 space-y-1.5"
          role="status"
          aria-live="polite"
        >
          <div class="flex items-center gap-1.5 text-[10px] uppercase tracking-widest text-warning/80">
            <i class="fa-solid fa-hourglass-half"></i>
            Waiting for the current turn
          </div>
          <div
            v-for="message in waitingMessages"
            :key="message.doc_id"
            class="flex items-center gap-2 text-[11px]"
          >
            <span class="badge badge-xs bg-warning/20 border-0 text-warning font-semibold shrink-0">
              Waiting…
            </span>
            <span class="flex-1 min-w-0 truncate text-base-content/60">{{ waitingPreview(message) }}</span>
            <button
              type="button"
              class="btn btn-xs btn-ghost text-[10px] gap-1 shrink-0"
              title="Process this message now, in parallel with the running turn"
              @click="runWaitingNow(message)"
            >
              <i class="fa-solid fa-bolt"></i>
              Run now
            </button>
          </div>
        </div>
        <!-- Pending attachments use the chat preview: image thumbnails, the
             full-size modal and the remove action are the standard ones. -->
        <ChatAttachmentPreview
          v-if="pendingAttachments.length"
          :attachments="pendingAttachments"
          size="sm"
          @remove-attachment="removeAttachment"
          @update-attachment="onAttachmentUpdated"
        />
      </template>
    </ChatMessageList>

    <div v-else class="flex-1 flex items-center justify-center gap-2 text-sm text-base-content/50">
      <span class="loading loading-spinner loading-sm"></span>
      Loading session…
    </div>
  </div>
</template>
