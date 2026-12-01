<script setup>
/**
 * DSH-like harness sidebar: ONE project root + the chats of that project.
 *
 * The selected project is the root of the tree (`ProjectDetailt` selector in the
 * composer switches it) and every harness session is a chat under that root, so
 * the sidebar never shows the flat list of every project again: a project is
 * only added as a new root when the user picks one to create a chat in.
 *
 * Everything is a lens over existing stores:
 *   • sessions → `store/harness.js` (GET /api/harness/sessions)
 *   • chat documents → the regular chats store (unread counts, previews)
 *   • project delete → `api.chats.delete` (the same call the chat UI uses)
 *
 * Tasks are created from the "+" of a node (project or branch), never from a
 * global button: the project node opens the composer for the project and a
 * branch node for that branch. The chat search lives behind the search icon of
 * the project node, so the tree stays compact until the user asks for it.
 */
import { computed, onMounted, ref } from 'vue'
import moment from 'moment'
import ProjectDetailt from '@/components/ProjectDetailt.vue'
import { $storex } from '@/store'
import { countUnreadMessages } from '@/utils/chatUnread'
import {
  harnessTreeRows,
  sessionPreview,
  sortSessionsByCreation
} from '@/utils/harnessTree'

const props = defineProps({
  sessions: { type: Array, default: () => [] },
  activeSessionId: { type: String, default: '' },
  projects: { type: Array, default: () => [] },
  activeProject: { type: Object, default: null },
  loading: { type: Boolean, default: false },
  collapsed: { type: Boolean, default: false },
  runningCount: { type: Number, default: 0 }
})

const emit = defineEmits([
  'select-session',
  'new-session',
  'select-project',
  'toggle-collapse',
  'diagnostics',
  'refresh',
  'archive-session'
])

// Search over the chats of the current root. It is hidden behind the search
// icon of the project node, so the tree stays compact until it is requested.
const search = ref('')
const searchOpen = ref(false)
// The project root is collapsible: the tree is two levels (project → chats).
const rootCollapsed = ref(false)
// `ProjectDetailt` instance used as the "add project" chooser. Its own trigger
// button is hidden: the folder icon of the project node opens the modal.
const projectPicker = ref(null)
// Chat pending deletion confirmation, and the one currently being deleted.
const confirmId = ref('')
const deletingId = ref('')

const rootProject = computed(() => props.activeProject || null)
const rootName = computed(() => rootProject.value?.project_name || 'No project')

const username = computed(() => {
  const user = $storex.users?.user
  return user?.username || user?.id || ''
})

// Tasks keep their CREATION order inside a branch: a running turn updates its
// row in place (spinner + preview) instead of jumping it to the top.
// Only the sessions of the ACTIVE project belong to this root: the ones coming
// from a working project are rendered under their own project node.
const sortedSessions = computed(() => {
  const activeId = String(props.activeProject?.project_id || '')
  return sortSessionsByCreation((props.sessions || []).filter(
    session => String(session.project_id || activeId) === activeId
  ))
})

// ── Working projects ──────────────────────────────────────────────────────────
// The composer project selector does not switch the active project any more: it
// adds a WORKING project, rendered here as another project node with its own
// chats. Ids come from the harness store, the project objects from the projects
// store (they carry the project API, which scopes every call).
const workingProjectIds = computed(() => $storex.harness?.workingProjects || [])

const workingRoots = computed(() => {
  const byId = $storex.projects?.allProjectsById || {}
  const activeId = String(rootProject.value?.project_id || '')
  return workingProjectIds.value
    .map(id => byId[id])
    .filter(item => item?.project_id && String(item.project_id) !== activeId)
    .map(item => {
      const projectId = String(item.project_id)
      const sessions = (props.sessions || []).filter(
        session => String(session.project_id || '') === projectId
      )
      return {
        project: item,
        projectId,
        name: item.project_name || projectId,
        sessions,
        rows: harnessTreeRows(sortSessionsByCreation(sessions), {
          search: search.value,
          collapsed: collapsedBranches.value
        })
      }
    })
})

/** "+" of a working project node: a new task in THAT project. */
function newTaskIn(projectId) {
  emit('new-session', { branch: '', project_id: String(projectId || '') })
}

/** Drop a working project node from the left bar (the project is untouched). */
function removeWorkingRoot(projectId) {
  $storex.harness.removeWorkingProject(String(projectId || ''))
}

const filteredSessions = computed(() => {
  const term = search.value.trim().toLowerCase()
  if (!term) return sortedSessions.value
  return sortedSessions.value.filter(session => [
    session.name,
    session.description,
    session.preview,
    session.model
  ].some(value => String(value || '').toLowerCase().includes(term)))
})

// ── Branch tree (project → branch → tasks) ──────────────────────────────────
// A session is bound to a ticket branch and that value is saved in the chat
// model (backend `branch`), so the left bar groups the tasks by it and several
// tickets can run per branch. A ticket WITHOUT a recorded branch is never
// guessed: it lands in the "Unknown" node of its project. A collapsed branch
// renders only its header row.
const branches = ref([])
const currentBranch = ref('')
const collapsedBranches = ref([])
const menuBranch = ref('')
const projectMenuOpen = ref(false)
const branchBusy = ref('')

function notify(text, type = 'error') {
  $storex.ui?.addNotification?.({ text: String(text || ''), type })
}

function apiError(error) {
  return error?.response?.data?.detail || error?.message || String(error)
}

function projectApi() {
  return rootProject.value?.$api || $storex.api
}

/** Branches of the project and the one checked out (the merge target). */
async function loadBranches() {
  const api = projectApi()
  if (!api?.repo?.branches) return
  try {
    const payload = await api.repo.branches()
    const list = (payload?.branches || payload || [])
      .filter(item => typeof item === 'string' || !item?.type || item.type === 'local')
      .map(item => (typeof item === 'string' ? item : item?.name))
      .filter(Boolean)
    branches.value = [...new Set(list)]
    currentBranch.value = String(payload?.active_branch || '').trim() || currentBranch.value
  } catch (error) {
    branches.value = []
  }
}

onMounted(() => {
  loadBranches()
})

// Branch nodes come from the chats only: a branch without tasks (an empty
// worktree, the base branch nobody worked on) is never listed under the project.
const treeRows = computed(() => harnessTreeRows(sortedSessions.value, {
  currentBranch: currentBranch.value,
  search: search.value,
  collapsed: collapsedBranches.value
}))

// ── Branch node actions ─────────────────────────────────────────────────────

function toggleBranch(branch) {
  collapsedBranches.value = collapsedBranches.value.includes(branch)
    ? collapsedBranches.value.filter(item => item !== branch)
    : [...collapsedBranches.value, branch]
}

function toggleBranchMenu(branch) {
  projectMenuOpen.value = false
  menuBranch.value = menuBranch.value === branch ? '' : branch
}

function toggleProjectMenu() {
  menuBranch.value = ''
  projectMenuOpen.value = !projectMenuOpen.value
}

function closeMenus() {
  menuBranch.value = ''
  projectMenuOpen.value = false
}

/** View diff: the Git view, Review (compare) tab, branch vs the current one. */
function viewBranchDiff(branch) {
  closeMenus()
  $storex.ui.openGitView({
    tab: 'review',
    compareBranch: String(branch || ''),
    compareTo: currentBranch.value || ''
  })
}

/** Merge a branch into the checked out one. No worktree to delete. */
async function mergeBranch(branch, { close = false } = {}) {
  closeMenus()
  const source = String(branch || '').trim()
  const target = String(currentBranch.value || '').trim()
  if (!source || !target) return
  if (source === target) {
    notify(`'${source}' is already the current branch.`, 'warning')
    return
  }
  branchBusy.value = source
  try {
    const result = await projectApi().repo.merge({
      from_branch: source,
      to_branch: target,
      delete_branch: !!close,
      delete_worktree: false
    })
    if (result?.conflicted) {
      notify(`Merge of '${source}' has conflicts: resolve them in the Git view.`, 'warning')
    }
    await loadBranches()
    await $storex.harness?.loadSessions?.({ limit: 50 })
  } catch (error) {
    notify(apiError(error))
  } finally {
    branchBusy.value = ''
  }
}

/** Archive every task of a branch. */
async function archiveBranch(branch) {
  closeMenus()
  const name = String(branch || '').trim()
  if (!name) return
  branchBusy.value = name
  try {
    await $storex.harness.archiveSessions({ branch: name })
  } catch (error) {
    notify(apiError(error))
  } finally {
    branchBusy.value = ''
  }
}

/**
 * Project node menu: archive the done tasks of THIS project, or every task.
 *
 * The archive is scoped to the project of the node (the harness API is the
 * project API), so it never touches the chats of another project.
 */
async function archiveProject({ all = false } = {}) {
  closeMenus()
  try {
    await $storex.harness.archiveSessions(all ? { allSessions: true } : { phase: 'done' })
  } catch (error) {
    notify(apiError(error))
  }
}

function chatDocument(sessionId) {
  return $storex.chats?.chats?.[sessionId] || null
}

/** Unread messages of one chat, using the shared unread rule. */
function unreadCount(session) {
  const doc = chatDocument(session.session_id)
  const messages = doc?.messages || []
  if (!messages.length || !username.value) return 0
  const count = countUnreadMessages(messages, username.value)
  return Number(count) || 0
}

/** Time elapsed since the session's last update, e.g. "5m ago". */
function relativeTime(value) {
  if (!value) return ''
  const time = moment(value)
  if (!time.isValid()) return ''
  const seconds = Math.max(0, moment().diff(time, 'seconds'))
  if (seconds < 45) return 'just now'
  if (seconds < 3600) return `${Math.round(seconds / 60)}m ago`
  if (seconds < 86400) return `${Math.round(seconds / 3600)}h ago`
  if (seconds < 604800) return `${Math.round(seconds / 86400)}d ago`
  return time.fromNow()
}

/** Full tooltip of the last update ("2 hours ago"). */
function relativeTitle(value) {
  if (!value) return ''
  const time = moment(value)
  if (!time.isValid()) return ''
  return time.fromNow()
}

function phaseDotClass(phase) {
  if (phase === 'running') return 'bg-success animate-pulse'
  if (phase === 'failed') return 'bg-error'
  if (phase === 'done') return 'bg-base-content/30'
  return 'bg-base-content/20'
}

function phaseLabel(phase) {
  if (phase === 'running') return 'Running'
  if (phase === 'failed') return 'Failed'
  if (phase === 'done') return 'Done'
  return 'Idle'
}

function projectIcon(project) {
  return project?.project_icon || project?.icon || ''
}

// ── Actions ──────────────────────────────────────────────────────────────────

function toggleRoot() {
  rootCollapsed.value = !rootCollapsed.value
}

/** Search icon of the project node: show/hide the chat search field. */
function toggleSearch() {
  searchOpen.value = !searchOpen.value
  if (!searchOpen.value) search.value = ''
}

/**
 * "+" of a node: a new task.
 *
 * The project node starts it on the project (composer defaults) and a branch
 * node binds it to that branch. Creating a chat is a node action now, so the
 * header has no global "New chat" button any more.
 */
function newTask(branch = '') {
  closeMenus()
  rootCollapsed.value = false
  emit('new-session', { branch: String(branch || '').trim() })
}

/**
 * Add a project: the chooser is `ProjectDetailt`, the same component the rest
 * of the UI uses (hierarchy + search). Its own trigger is hidden, so the folder
 * icon of the project header opens the modal through the instance.
 */
function addProject() {
  closeMenus()
  projectPicker.value?.$el?.querySelector?.('button')?.click()
}

function pickProject(project) {
  if (!project?.project_id) return
  rootCollapsed.value = false
  emit('select-project', project)
  emit('new-session', { branch: '' })
}

function askRemove(session) {
  confirmId.value = session.session_id
}

function cancelRemove() {
  confirmId.value = ''
}

/**
 * Archive a chat (session).
 *
 * A harness session *is* a task chat, so it is ARCHIVED, never deleted: the
 * task is compressed out of the live tree and can be restored from the project
 * archive. The store drops it from the list as soon as the API confirms.
 */
async function archiveSession(session) {
  const id = session.session_id
  if (!id || deletingId.value) return
  deletingId.value = id
  confirmId.value = ''
  try {
    await $storex.harness.archiveSessions({ sessionIds: [id] })
    emit('archive-session', id)
  } catch (error) {
    notify(apiError(error))
  } finally {
    deletingId.value = ''
  }
}
</script>

<template>
  <aside
    class="h-full flex flex-col shrink-0 border-r border-base-content/10 bg-base-200/60 transition-all duration-200"
    :class="collapsed ? 'w-16' : 'w-[264px]'"
  >
    <!-- Header: logo + HARNESS badge + collapse -->
    <div class="shrink-0 px-2 py-3 flex items-center gap-2">
      <button
        type="button"
        class="btn btn-ghost btn-xs btn-square shrink-0"
        :title="collapsed ? 'Expand sidebar' : 'Collapse sidebar'"
        @click="emit('toggle-collapse')"
      >
        <i :class="collapsed ? 'fa-solid fa-angles-right' : 'fa-solid fa-angles-left'" class="text-[11px] text-base-content/50"></i>
      </button>
      <template v-if="!collapsed">
        <span class="font-semibold text-sm tracking-tight truncate">codx-junior</span>
        <span class="badge badge-xs bg-base-content/15 border-0 text-[9px] font-bold tracking-widest">HARNESS</span>
        <span class="grow"></span>
      </template>
    </div>

    <div class="flex-1 min-h-0 overflow-y-auto px-1.5 pb-2">
      <!-- Project root header -->
      <div class="flex items-center gap-1 px-1.5 pt-2 pb-1">
        <button
          v-if="!collapsed"
          type="button"
          class="btn btn-ghost btn-xs btn-square"
          :title="rootCollapsed ? 'Expand project' : 'Collapse project'"
          @click="toggleRoot"
        >
          <i :class="rootCollapsed ? 'fa-solid fa-chevron-right' : 'fa-solid fa-chevron-down'" class="text-[9px] text-base-content/40"></i>
        </button>
        <span v-if="!collapsed" class="text-[10px] font-bold uppercase tracking-widest text-base-content/40">Project</span>
        <span class="grow"></span>
        <button
          v-if="!collapsed"
          type="button"
          class="btn btn-ghost btn-xs btn-square"
          :title="searchOpen ? 'Hide chat search' : 'Search chats'"
          :aria-pressed="searchOpen"
          @click="toggleSearch"
        >
          <i class="text-[10px]" :class="searchOpen ? 'fa-solid fa-xmark' : 'fa-solid fa-magnifying-glass'"></i>
        </button>
        <button
          v-if="!collapsed"
          type="button"
          class="btn btn-ghost btn-xs btn-square"
          title="Add a project to create a chat in"
          @click="addProject"
        >
          <i class="fa-solid fa-folder-plus text-[10px]"></i>
        </button>
        <button
          v-if="!collapsed"
          type="button"
          class="btn btn-ghost btn-xs btn-square"
          title="Refresh chats"
          :disabled="loading"
          @click="emit('refresh')"
        >
          <i class="fa-solid fa-rotate text-[10px]" :class="{ 'animate-spin': loading }"></i>
        </button>
      </div>

      <!-- Add project: the shared ProjectDetailt chooser. Its own trigger is
           hidden (the folder icon of the project header opens the modal), so
           the sidebar keeps one line per project. -->
      <div class="hidden">
        <ProjectDetailt
          ref="projectPicker"
          :model-value="null"
          placeholder="Add project"
          @select="pickProject"
        />
      </div>

      <!-- Project node: the project menu belongs to THIS node, not to the header -->
      <div class="group/project">
        <div class="flex items-center gap-1 rounded-md px-2 py-1.5 bg-base-content/10 text-base-content">
          <button
            type="button"
            class="flex items-center gap-2 min-w-0 flex-1 text-left"
            :title="rootName"
            @click="toggleRoot"
          >
            <img
              v-if="!collapsed && projectIcon(rootProject)"
              :src="projectIcon(rootProject)"
              alt=""
              class="w-4 h-4 rounded shrink-0 object-cover"
            />
            <i v-else class="fa-solid fa-folder-open text-[11px] shrink-0"></i>
            <span v-if="!collapsed" class="text-xs truncate grow">{{ rootName }}</span>
            <span v-if="!collapsed && sessions.length" class="text-[10px] text-base-content/40 tabular-nums">{{ sessions.length }}</span>
            <span v-if="runningCount" class="badge badge-success badge-xs border-0 text-[9px]">{{ runningCount }}</span>
          </button>
          <button
            v-if="!collapsed"
            type="button"
            class="btn btn-ghost btn-xs btn-square opacity-0 group-hover/project:opacity-100 focus:opacity-100"
            :title="`New task in ${rootName}`"
            @click.stop="newTask()"
          >
            <i class="fa-solid fa-plus text-[10px] text-base-content/40"></i>
          </button>
          <button
            v-if="!collapsed"
            type="button"
            class="btn btn-ghost btn-xs btn-square opacity-0 group-hover/project:opacity-100 focus:opacity-100"
            :title="`Project actions: ${rootName}`"
            @click.stop="toggleProjectMenu"
          >
            <i class="fa-solid fa-ellipsis text-[10px] text-base-content/40"></i>
          </button>
        </div>

        <!-- Project node menu: archives the chats of THIS project only -->
        <div
          v-if="!collapsed && projectMenuOpen"
          class="mx-1.5 mb-1 rounded-md border border-base-content/10 bg-base-100/90 py-0.5 shadow-sm"
        >
          <button
            type="button"
            class="w-full flex items-center gap-2 px-2 py-1 text-left text-[11px] text-base-content/70 hover:bg-base-content/10"
            @click="archiveProject()"
          >
            <i class="fa-solid fa-box-archive text-[9px]"></i> Archive done
          </button>
          <button
            type="button"
            class="w-full flex items-center gap-2 px-2 py-1 text-left text-[11px] text-base-content/70 hover:bg-base-content/10"
            @click="archiveProject({ all: true })"
          >
            <i class="fa-solid fa-boxes-stacked text-[9px]"></i> Archive all
          </button>
        </div>
      </div>

      <template v-if="!collapsed && !rootCollapsed">
        <!-- Chat search: only while the search icon of the project node is on -->
        <div v-if="searchOpen" class="px-1.5 pt-2">
          <input
            v-model="search"
            type="search"
            class="input input-xs w-full bg-base-100/70 border border-base-content/10 rounded-md text-[11px]"
            placeholder="Search chats"
            aria-label="Search chats"
          />
        </div>

        <!-- Chats under the project root -->
        <div class="mt-1 flex flex-col">
          <div
            v-for="session in treeRows"
            :key="session.session_id"
            class="group rounded-md transition-colors"
            :class="session.__branchHeader
              ? ''
              : (session.session_id === activeSessionId ? 'bg-base-content/10' : 'hover:bg-base-content/5')"
          >
            <!-- Branch node: collapsible, with its own submenu -->
            <template v-if="session.__branchHeader">
              <div class="flex items-center gap-1 rounded-md px-1.5 py-1 hover:bg-base-content/5">
                <button
                  type="button"
                  class="flex items-center gap-1.5 min-w-0 flex-1 text-left"
                  :title="session.__branchLabel"
                  @click="toggleBranch(session.__branchKey)"
                >
                  <i
                    :class="session.__branchCollapsed ? 'fa-solid fa-chevron-right' : 'fa-solid fa-chevron-down'"
                    class="text-[8px] text-base-content/35 shrink-0"
                  ></i>
                  <i class="fa-solid fa-code-branch text-[10px] text-base-content/40 shrink-0"></i>
                  <span
                    class="text-[11px] font-medium truncate"
                    :class="session.__branchCurrent ? 'text-base-content' : 'text-base-content/70'"
                  >{{ session.__branchLabel }}</span>
                  <span class="text-[10px] text-base-content/35 tabular-nums">{{ session.__branchCount }}</span>
                  <span v-if="session.__branchRunning" class="badge badge-success badge-xs border-0 text-[9px]">{{ session.__branchRunning }}</span>
                </button>
                <button
                  type="button"
                  class="btn btn-ghost btn-xs btn-square opacity-0 group-hover:opacity-100 focus:opacity-100"
                  :title="`New task in ${session.__branchLabel}`"
                  @click.stop="newTask(session.__branch)"
                >
                  <i class="fa-solid fa-plus text-[10px] text-base-content/40"></i>
                </button>
                <button
                  v-if="!session.__branchUnknown"
                  type="button"
                  class="btn btn-ghost btn-xs btn-square opacity-0 group-hover:opacity-100 focus:opacity-100"
                  :title="`Branch actions: ${session.__branchLabel}`"
                  @click.stop="toggleBranchMenu(session.__branchKey)"
                >
                  <i class="fa-solid fa-ellipsis text-[10px] text-base-content/40"></i>
                </button>
              </div>

              <!-- Branch submenu -->
              <div
                v-if="menuBranch === session.__branchKey"
                class="mx-1.5 mb-1 rounded-md border border-base-content/10 bg-base-100/90 py-0.5 shadow-sm"
              >
                <button type="button" class="w-full flex items-center gap-2 px-2 py-1 text-left text-[11px] text-base-content/70 hover:bg-base-content/10" @click="viewBranchDiff(session.__branch)">
                  <i class="fa-solid fa-code-compare text-[9px]"></i> View diff
                </button>
                <button type="button" class="w-full flex items-center gap-2 px-2 py-1 text-left text-[11px] text-base-content/70 hover:bg-base-content/10" :disabled="!!branchBusy" @click="mergeBranch(session.__branch)">
                  <i class="fa-solid fa-code-merge text-[9px]"></i> Merge
                </button>
                <button type="button" class="w-full flex items-center gap-2 px-2 py-1 text-left text-[11px] text-base-content/70 hover:bg-base-content/10" :disabled="!!branchBusy" @click="mergeBranch(session.__branch, { close: true })">
                  <i class="fa-solid fa-code-merge text-[9px]"></i> Merge and close
                </button>
                <div class="my-0.5 border-t border-base-content/10"></div>
                <button type="button" class="w-full flex items-center gap-2 px-2 py-1 text-left text-[11px] text-base-content/50 hover:bg-base-content/10" :disabled="!!branchBusy" @click="archiveBranch(session.__branch)">
                  <i class="fa-solid fa-box-archive text-[9px]"></i> Archive
                </button>
              </div>
            </template>

            <template v-else>
            <div class="flex items-start gap-2 px-2 py-1.5">
              <button
                type="button"
                class="flex items-start gap-2 min-w-0 flex-1 text-left"
                :title="`${session.name}${sessionPreview(session) ? `\n${sessionPreview(session)}` : ''}`"
                @click="emit('select-session', session.session_id)"
              >
                <!-- A running turn is processing: spinner instead of the phase dot. -->
                <span
                  v-if="session.phase === 'running'"
                  class="mt-0.5 shrink-0 loading loading-spinner loading-xs text-success"
                  title="Processing"
                  aria-label="Processing"
                ></span>
                <span
                  v-else
                  class="mt-1.5 w-1.5 h-1.5 rounded-full shrink-0"
                  :class="phaseDotClass(session.phase)"
                  :title="phaseLabel(session.phase)"
                ></span>
                <span class="min-w-0 flex-1">
                  <span class="flex items-center gap-1.5 min-w-0">
                    <span class="block text-xs truncate" :class="session.phase === 'failed' ? 'text-error/90' : 'text-base-content/80'">
                      {{ session.name }}
                    </span>
                    <!-- Last update: right after the name, same row. -->
                    <span
                      v-if="relativeTime(session.last_activity_at || session.updated_at)"
                      class="shrink-0 whitespace-nowrap text-[10px] text-base-content/35 tabular-nums"
                      :title="`Last update ${relativeTitle(session.last_activity_at || session.updated_at)}`"
                    >· {{ relativeTime(session.last_activity_at || session.updated_at) }}</span>
                    <span
                      v-if="unreadCount(session)"
                      class="badge badge-warning badge-xs border-0 text-[9px] shrink-0"
                      :title="`${unreadCount(session)} unread message(s)`"
                    >{{ unreadCount(session) }}</span>
                  </span>
                  <!-- Below the name: the beginning of the last message. -->
                  <span
                    class="block text-[10px] text-base-content/35 truncate"
                    :title="session.preview || session.description || ''"
                  >{{ sessionPreview(session) || 'No messages yet' }}</span>
                </span>
              </button>
              <button
                type="button"
                class="btn btn-ghost btn-xs btn-square opacity-0 group-hover:opacity-100 focus:opacity-100"
                title="Archive chat"
                :disabled="deletingId === session.session_id"
                @click.stop="askRemove(session)"
              >
                <i class="fa-solid fa-box-archive text-[9px] text-base-content/40"></i>
              </button>
            </div>

            <!-- Confirm archive: the chat is compressed, never deleted -->
            <div
              v-if="confirmId === session.session_id"
              class="mx-2 mb-1.5 rounded-md border border-base-content/20 bg-base-content/5 px-2 py-1.5"
            >
              <div class="text-[10px] text-base-content/60 mb-1">Archive this chat?</div>
              <div class="flex items-center gap-1 justify-end">
                <button type="button" class="btn btn-ghost btn-xs text-[10px]" @click="cancelRemove">Cancel</button>
                <button type="button" class="btn btn-xs text-[10px]" @click="archiveSession(session)">Archive</button>
              </div>
            </div>
            </template>
          </div>

          <div v-if="!filteredSessions.length && !loading" class="px-2 py-3 text-[11px] text-base-content/35 leading-relaxed">
            {{ search ? 'No chat matches the search.' : 'No chats yet. Write a ticket to start one.' }}
          </div>
          <div v-if="loading && !sessions.length" class="px-2 py-3">
            <span class="loading loading-spinner loading-xs"></span>
          </div>
        </div>
      </template>

      <!-- Collapsed: one dot per chat -->
      <template v-else-if="!collapsed">
        <button
          v-for="session in sortedSessions.slice(0, 14)"
          :key="session.session_id"
          type="button"
          class="w-full flex justify-center py-1.5"
          :title="session.name"
          @click="emit('select-session', session.session_id)"
        >
          <span class="w-2 h-2 rounded-full" :class="phaseDotClass(session.phase)"></span>
        </button>
      </template>
    </div>

    <!-- Working projects: one node per project the composer selector added.
         The active project is the root above; choosing another one appends it
         here instead of switching the active workspace. -->
    <div
      v-if="!collapsed && workingRoots.length"
      class="shrink-0 border-t border-base-content/10 px-1.5 pt-1 pb-2 max-h-[45%] overflow-y-auto"
    >
      <div class="px-1.5 pb-1 text-[10px] font-bold uppercase tracking-widest text-base-content/30">
        Working projects
      </div>
      <div v-for="root in workingRoots" :key="root.projectId" class="mt-1">
        <div class="group/project flex items-center gap-1 rounded-md px-2 py-1.5 bg-base-content/5 text-base-content">
          <img
            v-if="projectIcon(root.project)"
            :src="projectIcon(root.project)"
            alt=""
            class="w-4 h-4 rounded shrink-0 object-cover"
          />
          <i v-else class="fa-solid fa-folder-open text-[11px] shrink-0"></i>
          <span class="text-xs truncate grow" :title="root.name">{{ root.name }}</span>
          <span v-if="root.rows.length" class="text-[10px] text-base-content/40 tabular-nums">{{ root.sessions.length }}</span>
          <button
            type="button"
            class="btn btn-ghost btn-xs btn-square opacity-0 group-hover/project:opacity-100 focus:opacity-100"
            :title="`New task in ${root.name}`"
            @click.stop="newTaskIn(root.projectId)"
          >
            <i class="fa-solid fa-plus text-[10px] text-base-content/40"></i>
          </button>
          <button
            type="button"
            class="btn btn-ghost btn-xs btn-square opacity-0 group-hover/project:opacity-100 focus:opacity-100"
            :title="`Remove ${root.name} from the working projects`"
            @click.stop="removeWorkingRoot(root.projectId)"
          >
            <i class="fa-solid fa-xmark text-[10px] text-base-content/40"></i>
          </button>
        </div>
        <div class="mt-0.5 flex flex-col">
          <div
            v-for="session in root.rows"
            :key="`${root.projectId}:${session.session_id}`"
            class="group rounded-md transition-colors"
            :class="session.__branchHeader
              ? ''
              : (session.session_id === activeSessionId ? 'bg-base-content/10' : 'hover:bg-base-content/5')"
          >
            <div
              v-if="session.__branchHeader"
              class="flex items-center gap-1 rounded-md px-2 py-1 text-[10px] text-base-content/40"
              :title="session.__branchLabel"
            >
              <i class="fa-solid fa-code-branch text-[9px]"></i>
              <span class="truncate">{{ session.__branchLabel }}</span>
            </div>
            <button
              v-else
              type="button"
              class="w-full flex items-start gap-1.5 rounded-md px-2 py-1 text-left"
              :title="session.name || session.session_id"
              @click="emit('select-session', session.session_id)"
            >
              <span class="mt-1 w-1.5 h-1.5 rounded-full shrink-0" :class="phaseDotClass(session.phase)"></span>
              <span class="flex-1 min-w-0">
                <span
                  class="block text-[11px] truncate"
                  :class="session.session_id === activeSessionId ? 'text-base-content' : 'text-base-content/70'"
                >{{ session.name || 'Untitled task' }}</span>
                <span v-if="sessionPreview(session)" class="block text-[10px] text-base-content/35 truncate">
                  {{ sessionPreview(session) }}
                </span>
              </span>
              <span class="text-[9px] text-base-content/30 shrink-0">{{ relativeTime(session.updated_at) }}</span>
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- Footer: harness diagnostics only (settings and workspace mode live in the apps menu) -->
    <div class="shrink-0 border-t border-base-content/10 px-2 py-2 flex flex-col gap-1">
      <button
        type="button"
        class="w-full flex items-center gap-2 rounded-md px-2 py-1.5 text-left text-base-content/50 hover:bg-base-content/5 hover:text-base-content transition-colors"
        title="Harness diagnostics (runs, worker, audit)"
        @click="emit('diagnostics')"
      >
        <i class="fa-solid fa-heart-pulse text-[11px] shrink-0"></i>
        <span v-if="!collapsed" class="text-[11px]">Diagnostics</span>
      </button>
    </div>
  </aside>
</template>
