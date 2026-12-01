<script setup>
/**
 * Planning — the roadmap of the CURRENT project.
 *
 * The view answers the three questions a business needs to see, not the ones a
 * card list answers:
 *
 *   • ROADMAP   — where the work sits around the deadlines (overdue → today →
 *                 next 7 days → next 14 days → later → no deadline), real time.
 *   • PREDICTION— at the pace of the last days, when does the open backlog
 *                 clear and does that pace reach the upcoming deadlines.
 *   • ALARMS    — the tasks that are already late or about to be, so a problem
 *                 is visible before the deadline passes and not after.
 *
 * Everything comes from `/api/tasks/plan`, which is derived from the same rows
 * as `/api/tasks` scoped to this project, so the roadmap can never disagree
 * with the task table. The project scope is preselected to the CURRENT project:
 * reading every project of the installation is what made the old screens fail
 * once there were many tasks.
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { API } from '@/api/api'
import { $storex } from '@/store'

const PLAN_REFRESH_MS = 60000
const URGENT_LIMIT = 40
const ALARM_LIMIT = 12

const SEVERITY = {
  critical: { label: 'Critical', badge: 'badge-error', bar: 'bg-error', dot: 'text-error' },
  high: { label: 'High', badge: 'badge-warning', bar: 'bg-warning', dot: 'text-warning' },
  medium: { label: 'Medium', badge: 'badge-info', bar: 'bg-info', dot: 'text-info' },
  low: { label: 'Low', badge: 'badge-ghost', bar: 'bg-base-content/30', dot: 'text-base-content/40' }
}

const HEALTH = {
  critical: { label: 'Off track', badge: 'badge-error', icon: 'fa-solid fa-circle-exclamation' },
  at_risk: { label: 'At risk', badge: 'badge-warning', icon: 'fa-solid fa-triangle-exclamation' },
  on_track: { label: 'On track', badge: 'badge-success', icon: 'fa-solid fa-circle-check' }
}

const STATUS_LABEL = {
  todo: 'To do',
  doing: 'In progress',
  onhold: 'On hold',
  done: 'Done',
  rejected: 'Rejected'
}

const PRIORITY_ORDER = ['high', 'medium', 'low']

// Filters of the board navigator: a manager follows the whole scope, or only
// the boards that ask for a decision, or the sprints of the running cycle.
const FLOW_FILTERS = [
  { key: 'all', label: 'All' },
  { key: 'boards', label: 'Boards' },
  { key: 'sprints', label: 'Sprints' },
  { key: 'attention', label: 'Attention' }
]

const plan = ref(null)
const urgent = ref([])
const loading = ref(false)
const error = ref('')
// Scope: the current project by default (see the header note in the template).
const projectId = ref('')
const horizonDays = ref(14)
const flowFilter = ref('all')

let refreshTimer = null
let subscribedEvents = []

const activeProject = computed(() => $storex.projects.activeProject || null)

const scopeProjectIds = computed(() => {
  const id = projectId.value || activeProject.value?.project_id || ''
  return id ? [String(id)] : []
})

const projectOptions = computed(() => plan.value?.projects || [])

const prediction = computed(() => plan.value?.prediction || {})
const buckets = computed(() => plan.value?.buckets || [])
const alarms = computed(() => plan.value?.alarms || [])
const visibleAlarms = computed(() => alarms.value.slice(0, ALARM_LIMIT))
const alarmCounts = computed(() => plan.value?.alarm_counts || {})
const health = computed(() => HEALTH[prediction.value.status] || HEALTH.on_track)

// ── Boards and sprints: the flow of the hybrid team ─────────────────────────
// Every board of the scope with where its work sits, who is carrying it and
// its own health. The card navigates to the Kanban board (sprints included).
const boards = computed(() => plan.value?.boards || [])

const filteredBoards = computed(() => {
  if (flowFilter.value === 'boards') return boards.value.filter(board => !board.is_sprint)
  if (flowFilter.value === 'sprints') return boards.value.filter(board => board.is_sprint)
  if (flowFilter.value === 'attention') {
    return boards.value.filter(
      board => board.health !== 'on_track' || board.blocked || board.unassigned
    )
  }
  return boards.value
})

// The AI/human split of the scope: the hybrid team in one line.
const hybrid = computed(() => {
  const totals = boards.value.reduce(
    (acc, board) => ({
      ai: acc.ai + (board.ai_open || 0),
      human: acc.human + (board.human_open || 0),
      unassigned: acc.unassigned + (board.unassigned || 0),
      open: acc.open + (board.open || 0)
    }),
    { ai: 0, human: 0, unassigned: 0, open: 0 }
  )
  const load = totals.ai + totals.human
  return { ...totals, aiShare: load ? Math.round((totals.ai / load) * 100) : 0 }
})

// The urgent list is grouped by priority so the most important work is on top,
// exactly like the rest of the product reads a task list.
const priorityGroups = computed(() => {
  const groups = { high: [], medium: [], low: [] }
  urgent.value.forEach(task => {
    (groups[task.priority] || groups.low).push(task)
  })
  return groups
})

function severityMeta(severity) {
  return SEVERITY[severity] || SEVERITY.low
}

function statusLabel(status) {
  return STATUS_LABEL[status] || status || '—'
}

function initials(name) {
  return String(name || '?')
    .split(/[\s._-]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map(part => part[0].toUpperCase())
    .join('')
}

function dueLabel(task) {
  const due = task.due_date
  if (!due) return { label: 'No deadline', class: 'text-base-content/30' }
  const days = Math.round(
    (new Date(`${due}T00:00:00`).getTime() - new Date(new Date().toISOString().slice(0, 10) + 'T00:00:00').getTime()) / 86400000
  )
  if (days < 0) return { label: `${Math.abs(days)}d overdue`, class: 'text-error' }
  if (days === 0) return { label: 'Due today', class: 'text-warning' }
  if (days <= 3) return { label: `Due in ${days}d`, class: 'text-warning' }
  return { label: due, class: 'text-base-content/40' }
}

function bucketWidth(bucket) {
  const total = plan.value?.total || 0
  if (!total || !bucket.total) return 0
  return Math.max(3, Math.round((bucket.total / total) * 100))
}

async function loadPlan({ silent = false } = {}) {
  if (!scopeProjectIds.value.length) {
    plan.value = null
    urgent.value = []
    return
  }
  if (!silent) loading.value = true
  error.value = ''
  const params = {
    project_ids: scopeProjectIds.value.join(','),
    horizon_days: horizonDays.value
  }
  try {
    const [planResponse, listResponse] = await Promise.all([
      API.tasks.plan(params),
      API.tasks.list({
        ...params,
        include_done: false,
        page: 1,
        page_size: URGENT_LIMIT,
        sort: 'due_date',
        direction: 'asc'
      })
    ])
    plan.value = planResponse || null
    urgent.value = (listResponse?.tasks || []).filter(task => task.status !== 'done')
  } catch (ex) {
    error.value = ex?.response?.data?.detail || ex?.message || String(ex)
  } finally {
    loading.value = false
  }
}

function setProject(value) {
  projectId.value = value
  loadPlan({ silent: true })
}

function refresh() {
  loadPlan({ silent: true })
}

// Follow the same socket contract as the rest of the task screens: every card
// is a projection of the chat / board state, so any of these events means the
// roadmap may be stale.
function subscribeEvents() {
  const manager = API.socket
  if (!manager || subscribedEvents.length) return
  subscribedEvents = [
    'codx-junior-tasks',
    'codx-junior-task',
    'codx-junior-board',
    'codx-junior-chat-turns'
  ]
  subscribedEvents.forEach(event => manager.on(event, refresh))
}

function unsubscribeEvents() {
  const manager = API.socket
  if (manager) subscribedEvents.forEach(event => manager.off(event))
  subscribedEvents = []
}

// ── Navigation: from the manager cockpit to the real board canvas ──────────
// The scope is a manager FILTER, so a board of the list may belong to a project
// that is not the active one. The board canvas always renders the boards of the
// ACTIVE project, so navigating means activating the target project first:
// without it a click lands on a same-named board of another project (or on an
// empty canvas), which is exactly what a manager cannot afford.
async function activateProjectOf(projectId) {
  const id = String(projectId || '')
  if (!id) return
  if (id === String(activeProject.value?.project_id || '')) return
  const target = $storex.projects.allProjectsById?.[id] ||
    ($storex.projects.allProjects || []).find(project => project.project_id === id)
  if (!target) return
  await $storex.projects.activeProjectChanged(target)
}

// Sprints are boards too: they open on the TIMELINE (their flow in time), the
// plain boards on the board canvas (their design, column by column).
async function openBoard(board) {
  const title = board?.title || ''
  if (!title) return
  await activateProjectOf(board.project_id)
  $storex.ui.openApp({
    appKey: 'tasks',
    payload: {
      board: title,
      boardName: title,
      ...(board.is_sprint ? { view: 'gantt' } : {})
    }
  })
}

async function openTask(task) {
  const board = task?.board || ''
  await activateProjectOf(task?.project_id)
  // A task of a sprint opens the sprint timeline, everything else the board.
  const isSprint = boards.value.some(item => item.title === board && item.is_sprint)
  $storex.ui.openApp({
    appKey: 'tasks',
    payload: {
      board,
      boardName: board,
      ...(isSprint ? { view: 'gantt' } : {})
    }
  })
}

function boardHealth(board) {
  return HEALTH[board?.health] || HEALTH.on_track
}

// Height of a column bar: the share of the board open work it holds.
function flowHeight(column) {
  if (!column?.share) return 0
  return Math.max(6, Math.min(100, column.share))
}

onMounted(() => {
  projectId.value = activeProject.value?.project_id || ''
  loadPlan()
  subscribeEvents()
  refreshTimer = setInterval(refresh, PLAN_REFRESH_MS)
})

onBeforeUnmount(() => {
  clearInterval(refreshTimer)
  refreshTimer = null
  unsubscribeEvents()
})
</script>

<template>
  <div class="planning-view flex flex-col h-full bg-base-100 overflow-hidden">

    <!-- ── Header: health of the roadmap + scope ── -->
    <section class="shrink-0 px-4 py-3 border-b border-base-100 bg-base-200">
      <div class="flex flex-wrap items-center gap-2">
        <div class="flex flex-col mr-auto min-w-0">
          <div class="flex items-center gap-2">
            <h1 class="font-semibold text-sm">Planning</h1>
            <span class="badge badge-sm gap-1" :class="health.badge">
              <i :class="health.icon" class="text-[10px]"></i>
              {{ health.label }}
            </span>
            <span v-if="loading" class="loading loading-spinner loading-xs text-primary"></span>
          </div>
          <span class="text-xs text-base-content/40">
            Roadmap, pace prediction and early alarms · updates live
          </span>
        </div>

        <!-- The work area STARTS at the Work overview (the recap of the period):
             Planning is its forward-looking half, so the way back is here. -->
        <button
          class="btn btn-ghost btn-sm gap-1"
          data-ui="planning-back-overview"
          @click="$storex.ui.openWorkOverview()"
        >
          <i class="fa-solid fa-arrow-left text-[10px]"></i>
          Work overview
        </button>

        <!-- The scope defaults to the CURRENT project, never the whole company. -->
        <select
          class="select select-sm select-bordered text-xs max-w-[16rem]"
          :value="projectId"
          @change="setProject($event.target.value)"
        >
          <option value="">Current project</option>
          <option v-for="project in projectOptions" :key="project.id" :value="String(project.id)">
            {{ project.name }}
          </option>
        </select>

        <select
          class="select select-sm select-bordered text-xs"
          :value="horizonDays"
          @change="horizonDays = Number($event.target.value); loadPlan({ silent: true })"
        >
          <option :value="7">7 days ahead</option>
          <option :value="14">14 days ahead</option>
          <option :value="30">30 days ahead</option>
        </select>

        <button class="btn btn-ghost btn-sm btn-circle" title="Refresh" @click="refresh">
          <i class="fa-solid fa-rotate text-xs"></i>
        </button>
      </div>

      <p v-if="error" class="mt-2 text-xs text-error">
        <i class="fa-solid fa-circle-exclamation mr-1"></i>{{ error }}
      </p>
    </section>

    <div class="flex-1 overflow-y-auto p-4 flex flex-col gap-4">

      <!-- ── Prediction: does the current pace reach the deadlines? ── -->
      <section class="rounded-xl border border-base-content/10 bg-base-200 p-4">
        <div class="flex flex-wrap items-start gap-4">
          <div class="min-w-0 flex-1">
            <div class="text-[10px] font-semibold uppercase tracking-widest text-base-content/30">
              Prediction
            </div>
            <h2 class="text-base font-semibold mt-1">{{ prediction.headline || 'No data yet' }}</h2>
            <p class="text-xs text-base-content/50 mt-1">{{ prediction.detail }}</p>
          </div>

          <div class="grid grid-cols-2 sm:grid-cols-4 gap-3 text-center">
            <div>
              <div class="text-lg font-semibold">{{ prediction.open_tasks || 0 }}</div>
              <div class="text-[10px] uppercase tracking-wide text-base-content/40">Open</div>
            </div>
            <div>
              <div class="text-lg font-semibold text-error">{{ prediction.overdue_tasks || 0 }}</div>
              <div class="text-[10px] uppercase tracking-wide text-base-content/40">Overdue</div>
            </div>
            <div>
              <div class="text-lg font-semibold text-warning">{{ prediction.at_risk_tasks || 0 }}</div>
              <div class="text-[10px] uppercase tracking-wide text-base-content/40">At risk</div>
            </div>
            <div>
              <div class="text-lg font-semibold">{{ prediction.velocity_per_day || 0 }}</div>
              <div class="text-[10px] uppercase tracking-wide text-base-content/40">
                Tasks/day
              </div>
            </div>
          </div>
        </div>

        <div class="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-base-content/40">
          <span>
            <i class="fa-solid fa-flag-checkered mr-1"></i>
            {{ prediction.completed_in_window || 0 }} done in the last
            {{ prediction.velocity_window_days || 14 }} days
          </span>
          <span v-if="prediction.projected_clear_date">
            <i class="fa-solid fa-calendar-check mr-1"></i>
            Backlog clears on {{ prediction.projected_clear_date }}
          </span>
          <span v-else>
            <i class="fa-solid fa-hourglass-half mr-1"></i>
            No clear date: nothing has been completed in the window
          </span>
          <span>
            <i class="fa-solid fa-hourglass-end mr-1"></i>
            {{ prediction.due_in_horizon || 0 }} deadline(s) in the next
            {{ prediction.horizon_days || 14 }} days
          </span>
        </div>
      </section>

      <!-- ── Roadmap: the periods around the deadlines ── -->
      <section>
        <div class="flex items-center gap-2 mb-2">
          <span class="text-[10px] font-semibold uppercase tracking-widest text-base-content/30">
            Roadmap
          </span>
          <span class="text-[11px] text-base-content/30">{{ plan?.total || 0 }} task(s) in scope</span>
        </div>

        <div class="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-2">
          <div
            v-for="bucket in buckets"
            :key="bucket.key"
            class="rounded-lg border p-2.5 flex flex-col gap-1"
            :class="bucket.overdue ? 'border-error/30 bg-error/5' : 'border-base-content/10 bg-base-200'"
          >
            <div class="flex items-center justify-between gap-1">
              <span class="text-[11px] font-semibold">{{ bucket.label }}</span>
              <span class="text-xs font-bold">{{ bucket.total }}</span>
            </div>
            <div class="h-1.5 rounded-full bg-base-content/10 overflow-hidden">
              <div
                class="h-full rounded-full"
                :class="bucket.overdue ? 'bg-error' : 'bg-primary'"
                :style="{ width: `${bucketWidth(bucket)}%` }"
              ></div>
            </div>
            <div class="flex flex-wrap gap-x-2 text-[10px] text-base-content/40">
              <span>{{ bucket.open }} open</span>
              <span v-if="bucket.overdue" class="text-error">{{ bucket.overdue }} late</span>
              <span v-if="bucket.at_risk" class="text-warning">{{ bucket.at_risk }} at risk</span>
              <span v-if="bucket.done" class="text-success">{{ bucket.done }} done</span>
            </div>
          </div>
        </div>
      </section>

      <!-- ── Boards and sprints: the flow a manager follows ── -->
      <section>
        <div class="flex flex-wrap items-center gap-2 mb-2">
          <span class="text-[10px] font-semibold uppercase tracking-widest text-base-content/30">
            Boards &amp; sprints
          </span>
          <span class="text-[11px] text-base-content/30">
            {{ boards.length }} board(s) · {{ hybrid.open }} open
          </span>
          <span
            class="badge badge-xs badge-primary gap-1"
            title="Share of the open work carried by AI profiles"
          >
            <i class="fa-solid fa-robot text-[9px]"></i>{{ hybrid.aiShare }}% AI
          </span>
          <span class="badge badge-xs badge-ghost gap-1" title="Open work carried by humans">
            <i class="fa-solid fa-user text-[9px]"></i>{{ hybrid.human }} human
          </span>
          <span v-if="hybrid.unassigned" class="badge badge-xs badge-warning">
            {{ hybrid.unassigned }} unassigned
          </span>

          <div class="ml-auto flex items-center gap-1" data-ui="planning-board-filter">
            <button
              v-for="option in FLOW_FILTERS"
              :key="option.key"
              class="btn btn-xs"
              :class="flowFilter === option.key ? 'btn-primary' : 'btn-ghost'"
              @click="flowFilter = option.key"
            >
              {{ option.label }}
            </button>
          </div>
        </div>

        <div
          v-if="!filteredBoards.length"
          class="rounded-lg border border-base-content/10 bg-base-200 p-4 text-center text-xs text-base-content/30"
        >
          No board matches this filter.
        </div>

        <div
          v-else
          class="grid grid-cols-1 lg:grid-cols-2 2xl:grid-cols-3 gap-2"
          data-ui="planning-boards"
        >
          <article
            v-for="board in filteredBoards"
            :key="board.id"
            class="rounded-lg border p-3 flex flex-col gap-2 cursor-pointer hover:border-primary/40"
            :class="board.health === 'critical'
              ? 'border-error/30 bg-error/5'
              : board.health === 'at_risk'
                ? 'border-warning/30 bg-warning/5'
                : 'border-base-content/10 bg-base-200'"
            @click="openBoard(board)"
          >
            <div class="flex items-start gap-2">
              <div class="min-w-0 flex-1">
                <div class="flex items-center gap-1.5 min-w-0">
                  <span class="text-xs font-semibold truncate" :title="board.title">
                    {{ board.title }}
                  </span>
                  <span
                    v-if="board.is_sprint"
                    class="badge badge-xs badge-info shrink-0"
                    :title="`Sprint of ${board.parent_title}`"
                  >sprint</span>
                </div>
                <div class="text-[10px] text-base-content/40 truncate">
                  <span v-if="board.is_sprint && board.parent_title">{{ board.parent_title }} · </span>
                  {{ board.project_name }} · {{ board.flow }}
                  <span v-if="board.responsible"> · {{ board.responsible }}</span>
                </div>
              </div>
              <span class="badge badge-xs shrink-0" :class="boardHealth(board).badge">
                {{ boardHealth(board).label }}
              </span>
            </div>

            <div class="text-[11px] text-base-content/60">{{ board.headline }}</div>

            <!-- Flow: the work in progress of each column of the board design -->
            <div class="flex items-end gap-1 h-7">
              <div
                v-for="column in board.columns"
                :key="column.title"
                class="flex-1 h-full rounded-sm bg-base-content/10 relative overflow-hidden"
                :title="`${column.title}: ${column.open} open`"
              >
                <div
                  class="absolute bottom-0 left-0 right-0 rounded-sm"
                  :class="column.blocked ? 'bg-warning' : 'bg-primary'"
                  :style="{ height: `${flowHeight(column)}%` }"
                ></div>
              </div>
            </div>

            <!-- Design: every column of the board with its open work -->
            <div class="flex flex-wrap gap-1 text-[9px] text-base-content/50">
              <span
                v-for="column in board.columns"
                :key="column.title"
                class="px-1.5 py-0.5 rounded bg-base-content/5 whitespace-nowrap"
                :class="column.blocked ? 'text-warning' : ''"
              >
                {{ column.title }} <b>{{ column.open }}</b>
              </span>
            </div>

            <!-- Who carries the board: AI profiles and humans of a hybrid team -->
            <div
              v-if="board.people?.length"
              class="flex flex-wrap items-center gap-1 text-[9px] text-base-content/50"
            >
              <span
                v-for="person in board.people.slice(0, 4)"
                :key="`${board.id}-${person.kind}-${person.name}`"
                class="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-base-content/5 whitespace-nowrap"
                :class="person.kind === 'profile' ? 'text-primary' : ''"
                :title="`${person.open} open · ${person.overdue} overdue · ${person.load}% of the board`"
              >
                <i
                  class="text-[8px]"
                  :class="person.kind === 'profile' ? 'fa-solid fa-robot' : 'fa-solid fa-user'"
                ></i>
                {{ person.name }} <b v-if="person.load">{{ person.load }}%</b>
              </span>
              <span v-if="board.people.length > 4" class="px-1">
                +{{ board.people.length - 4 }}
              </span>
            </div>

            <div class="flex flex-wrap gap-x-2 text-[10px] text-base-content/40">
              <span>{{ board.in_flight }} in flight</span>
              <span v-if="board.blocked" class="text-warning">{{ board.blocked }} blocked</span>
              <span v-if="board.overdue" class="text-error">{{ board.overdue }} late</span>
              <span v-if="board.at_risk" class="text-warning">{{ board.at_risk }} at risk</span>
              <span>{{ board.done_in_window }} done</span>
              <span v-if="board.throughput_per_day">{{ board.throughput_per_day }}/day</span>
              <span v-if="board.oldest_open_days">{{ board.oldest_open_days }}d idle</span>
            </div>

            <div class="flex items-center gap-2">
              <div class="flex items-center gap-1 text-[10px]">
                <span v-if="board.ai_open" class="badge badge-xs badge-primary gap-1">
                  <i class="fa-solid fa-robot text-[8px]"></i>{{ board.ai_open }}
                </span>
                <span v-if="board.human_open" class="badge badge-xs badge-ghost gap-1">
                  <i class="fa-solid fa-user text-[8px]"></i>{{ board.human_open }}
                </span>
                <span v-if="board.unassigned" class="badge badge-xs badge-warning">
                  {{ board.unassigned }} unassigned
                </span>
              </div>
              <button
                class="btn btn-ghost btn-xs ml-auto"
                data-ui="planning-open-board"
                @click.stop="openBoard(board)"
              >
                {{ board.is_sprint ? 'Open sprint' : 'Open board' }}
                <i class="fa-solid fa-arrow-right text-[9px]"></i>
              </button>
            </div>
          </article>
        </div>
      </section>

      <div class="grid grid-cols-1 xl:grid-cols-2 gap-4">

        <!-- ── Early alarms ── -->
        <section class="rounded-xl border border-base-content/10 bg-base-200 overflow-hidden">
          <header class="flex items-center gap-2 px-3 py-2 border-b border-base-content/10">
            <i class="fa-solid fa-bell text-xs text-warning"></i>
            <span class="text-xs font-semibold">Early alarms</span>
            <span class="badge badge-xs badge-error">{{ alarmCounts.critical || 0 }}</span>
            <span class="badge badge-xs badge-warning">{{ alarmCounts.high || 0 }}</span>
            <span class="badge badge-xs badge-info">{{ alarmCounts.medium || 0 }}</span>
            <button class="btn btn-ghost btn-xs ml-auto" @click="refresh">
              <i class="fa-solid fa-rotate text-[10px]"></i>
            </button>
          </header>

          <div v-if="!visibleAlarms.length" class="p-6 text-center text-xs text-base-content/30">
            <i class="fa-solid fa-circle-check text-success mr-1"></i>
            Nothing is about to fail: no deadline is at risk in this window.
          </div>

          <ul v-else class="divide-y divide-base-content/5 max-h-80 overflow-y-auto">
            <li
              v-for="alarm in visibleAlarms"
              :key="alarm.id"
              class="flex items-start gap-2 px-3 py-2 cursor-pointer hover:bg-base-content/5"
              @click="openTask(alarm)"
            >
              <i class="fa-solid fa-flag mt-0.5 text-[10px]"
                 :class="severityMeta(alarm.severity).dot"></i>
              <div class="min-w-0 flex-1">
                <div class="flex items-center gap-1.5 min-w-0">
                  <span class="text-xs font-medium truncate" :title="alarm.task_name">
                    {{ alarm.task_name || alarm.task_id }}
                  </span>
                  <span class="badge badge-xs shrink-0" :class="severityMeta(alarm.severity).badge">
                    {{ alarm.kind }}
                  </span>
                </div>
                <div class="text-[11px] text-base-content/50 truncate">
                  {{ alarm.message }} · {{ alarm.board || 'no board' }}
                  <span v-if="alarm.responsible">· {{ alarm.responsible }}</span>
                </div>
              </div>
            </li>
          </ul>
        </section>

        <!-- ── Urgent work: the tasks behind the numbers ── -->
        <section class="rounded-xl border border-base-content/10 bg-base-200 overflow-hidden">
          <header class="flex items-center gap-2 px-3 py-2 border-b border-base-content/10">
            <i class="fa-solid fa-list-check text-xs text-primary"></i>
            <span class="text-xs font-semibold">Urgent work</span>
            <span class="text-[11px] text-base-content/30 ml-auto">nearest deadline first</span>
          </header>

          <div v-if="!urgent.length" class="p-6 text-center text-xs text-base-content/30">
            No open task in this project.
          </div>

          <div v-else class="max-h-80 overflow-y-auto p-2 flex flex-col gap-3">
            <div v-for="priority in PRIORITY_ORDER" :key="priority">
              <div v-if="priorityGroups[priority].length" class="mb-1 flex items-center gap-2 px-1">
                <span class="text-[10px] font-semibold uppercase tracking-widest text-base-content/30">
                  {{ priority }}
                </span>
                <span class="badge badge-xs badge-ghost">{{ priorityGroups[priority].length }}</span>
              </div>
              <div
                v-for="task in priorityGroups[priority]"
                :key="task.id"
                class="flex items-center gap-2 px-2 py-1.5 rounded-lg cursor-pointer hover:bg-base-content/5"
                @click="openTask(task)"
              >
                <span class="badge badge-xs shrink-0 badge-ghost">{{ statusLabel(task.status) }}</span>
                <span class="text-xs truncate flex-1" :title="task.name">{{ task.name }}</span>
                <span class="text-[11px] shrink-0" :class="dueLabel(task).class">
                  {{ dueLabel(task).label }}
                </span>
                <div v-if="task.assignees?.length" class="avatar-group -space-x-2 shrink-0">
                  <div v-for="user in task.assignees.slice(0, 2)" :key="user" class="avatar">
                    <div class="w-5 h-5 rounded-full bg-primary/20 text-primary text-[10px] font-semibold flex items-center justify-center">
                      {{ initials(user) }}
                    </div>
                  </div>
                </div>
                <span v-else class="badge badge-xs badge-ghost shrink-0">unassigned</span>
              </div>
            </div>
          </div>
        </section>
      </div>

      <p v-if="plan?.generated_at" class="text-[10px] text-base-content/30 text-right">
        Generated {{ plan.generated_at }} · refreshes every 60s and on every task event
      </p>
    </div>
  </div>
</template>
