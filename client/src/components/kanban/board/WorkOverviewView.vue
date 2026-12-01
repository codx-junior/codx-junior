<script setup>
/**
 * Work overview — the entry point of the work area.
 *
 * It answers the question a manager asks first: **what did the hybrid team do
 * in the last X days?** (completed, created, still open, blocked, the status
 * distribution, the boards that moved and a recap of the period). From here the
 * manager opens **Planning**, which owns the forward-looking view (roadmap,
 * pace prediction, early alarms) and is in turn the door to the boards and the
 * sprints.
 *
 * The period is a FILTER of the view (default: the last 3 days) and the scope
 * defaults to the CURRENT project: the overview is a cockpit, never an
 * installation-wide scan — that is exactly what made the old Tasks screen fail
 * once there were many tasks.
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { API } from '@/api/api'
import { $storex } from '@/store'

const REFRESH_MS = 60000
const RECAP_LIMIT = 40

// The period filter. 3 days is the default: long enough to recap a working
// week-end, short enough to stay a "what happened lately" answer.
const PERIODS = [
  { days: 1, label: '1 day' },
  { days: 3, label: '3 days' },
  { days: 7, label: '7 days' },
  { days: 14, label: '14 days' },
  { days: 30, label: '30 days' }
]
const DEFAULT_DAYS = 3

const STATUS_META = {
  done: { label: 'Done', badge: 'badge-success' },
  closed: { label: 'Closed', badge: 'badge-success' },
  completed: { label: 'Completed', badge: 'badge-success' },
  released: { label: 'Released', badge: 'badge-success' },
  doing: { label: 'In progress', badge: 'badge-info' },
  in_progress: { label: 'In progress', badge: 'badge-info' },
  review: { label: 'In review', badge: 'badge-info' },
  todo: { label: 'To do', badge: 'badge-ghost' },
  backlog: { label: 'Backlog', badge: 'badge-ghost' },
  onhold: { label: 'On hold', badge: 'badge-warning' },
  blocked: { label: 'Blocked', badge: 'badge-error' },
  rejected: { label: 'Rejected', badge: 'badge-error' },
  cancelled: { label: 'Cancelled', badge: 'badge-error' }
}

const overview = ref(null)
const loading = ref(false)
const error = ref('')
// Scope: the current project by default, exactly like Planning.
const projectId = ref('')
const days = ref(DEFAULT_DAYS)

let refreshTimer = null
let subscribedEvents = []

const activeProject = computed(() => $storex.projects.activeProject || null)

const scopeProjectIds = computed(() => {
  const id = projectId.value || activeProject.value?.project_id || ''
  return id ? [String(id)] : []
})

const projectOptions = computed(() => overview.value?.projects || [])
const totals = computed(() => overview.value?.totals || {})
const series = computed(() => overview.value?.series || [])
const statuses = computed(() => overview.value?.statuses || [])
const boards = computed(() => overview.value?.boards || [])
const tasks = computed(() => overview.value?.tasks || [])
const recapTotal = computed(() => overview.value?.recap_total || 0)

const periodLabel = computed(() => {
  const found = PERIODS.find(period => period.days === days.value)
  return found ? found.label : `${days.value} days`
})

const scopeName = computed(
  () => activeProject.value?.project_name || activeProject.value?.name || 'current project'
)

// Delta against the previous period of the same length: the "are we speeding
// up or slowing down?" question, answered without a chart.
const completedDelta = computed(
  () => (totals.value.completed || 0) - (totals.value.completed_previous || 0)
)
const createdDelta = computed(
  () => (totals.value.created || 0) - (totals.value.created_previous || 0)
)

// Height of a day bar, relative to the busiest day of the period.
const seriesMax = computed(() => {
  const values = series.value.flatMap(point => [point.created || 0, point.completed || 0])
  return values.length ? Math.max(1, ...values) : 1
})

function barHeight(value) {
  if (!value) return 0
  return Math.max(6, Math.round((value / seriesMax.value) * 100))
}

function statusMeta(status) {
  const key = String(status || '').toLowerCase()
  return STATUS_META[key] || { label: status || '—', badge: 'badge-ghost' }
}

function deltaLabel(value) {
  if (!value) return 'same as the previous period'
  return value > 0 ? `+${value} vs previous period` : `${value} vs previous period`
}

function whenLabel(task) {
  const raw = task?.last_activity_at || task?.updated_at || task?.created_at
  if (!raw) return '—'
  const when = new Date(raw)
  if (Number.isNaN(when.getTime())) return String(raw).slice(0, 10)
  return when.toLocaleDateString(undefined, { day: '2-digit', month: 'short' })
}

async function loadOverview({ silent = false } = {}) {
  if (!scopeProjectIds.value.length) {
    overview.value = null
    return
  }
  if (!silent) loading.value = true
  error.value = ''
  try {
    overview.value = await API.tasks.overview({
      project_ids: scopeProjectIds.value.join(','),
      days: days.value,
      limit: RECAP_LIMIT
    })
  } catch (ex) {
    error.value = ex?.response?.data?.detail || ex?.message || String(ex)
  } finally {
    loading.value = false
  }
}

function setPeriod(value) {
  days.value = Number(value) || DEFAULT_DAYS
  loadOverview({ silent: true })
}

function setProject(value) {
  projectId.value = value
  loadOverview({ silent: true })
}

function refresh() {
  loadOverview({ silent: true })
}

// The overview is a projection of the chat / board state: any task event means
// the recap may be stale, so it follows the same socket contract as Planning.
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

// ── Navigation: overview → Planning → boards ───────────────────────────────
// The single forward link of the view. `openApp` receives ONE payload object:
// a second argument is dropped by the Vuex action, so every call site must use
// the `{ appKey, payload }` form when it carries data.
function openPlanning() {
  $storex.ui.openApp('planning')
}

// The scope is a manager FILTER: a board of the recap may belong to a project
// that is not the active one, and the canvas always renders the ACTIVE
// project's boards. Activating it first is what makes the click land.
async function activateProjectOf(projectId) {
  const id = String(projectId || '')
  if (!id) return
  if (id === String(activeProject.value?.project_id || '')) return
  const target = $storex.projects.allProjectsById?.[id] ||
    ($storex.projects.allProjects || []).find(project => project.project_id === id)
  if (!target) return
  await $storex.projects.activeProjectChanged(target)
}

// Sprints open on their TIMELINE, plain boards on the canvas.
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

async function openTaskBoard(task) {
  const title = task?.board || ''
  if (!title) return
  await activateProjectOf(task?.project_id)
  const isSprint = boards.value.some(
    item => item.id === task?.board_id && item.is_sprint
  )
  $storex.ui.openApp({
    appKey: 'tasks',
    payload: {
      board: title,
      boardName: title,
      ...(isSprint ? { view: 'gantt' } : {})
    }
  })
}

onMounted(() => {
  projectId.value = activeProject.value?.project_id || ''
  loadOverview()
  subscribeEvents()
  refreshTimer = setInterval(refresh, REFRESH_MS)
})

onBeforeUnmount(() => {
  clearInterval(refreshTimer)
  refreshTimer = null
  unsubscribeEvents()
})
</script>

<template>
  <div class="work-overview-view flex flex-col h-full bg-base-100 overflow-hidden">

    <!-- ── Header: period filter, scope and the way to Planning ── -->
    <section class="shrink-0 px-4 py-3 border-b border-base-100 bg-base-200">
      <div class="flex flex-wrap items-center gap-2">
        <div class="flex flex-col mr-auto min-w-0">
          <div class="flex items-center gap-2">
            <h1 class="font-semibold text-sm">Work overview</h1>
            <span class="badge badge-sm badge-ghost">last {{ periodLabel }}</span>
            <span v-if="loading" class="loading loading-spinner loading-xs text-primary"></span>
          </div>
          <span class="text-xs text-base-content/40">
            What the team shipped in {{ scopeName }} · the recap of the period
          </span>
        </div>

        <!-- The period is the primary filter of the screen (default 3 days). -->
        <div class="join" data-ui="overview-period">
          <button
            v-for="period in PERIODS"
            :key="period.days"
            class="btn btn-xs join-item"
            :class="days === period.days ? 'btn-primary' : 'btn-ghost'"
            @click="setPeriod(period.days)"
          >
            {{ period.label }}
          </button>
        </div>

        <select
          class="select select-sm select-bordered text-xs max-w-[15rem]"
          :value="projectId"
          @change="setProject($event.target.value)"
        >
          <option value="">Current project</option>
          <option v-for="project in projectOptions" :key="project.id" :value="String(project.id)">
            {{ project.name }}
          </option>
        </select>

        <button class="btn btn-ghost btn-sm btn-circle" title="Refresh" @click="refresh">
          <i class="fa-solid fa-rotate text-xs"></i>
        </button>

        <!-- The forward-looking screen owns the roadmap: this is the hand-over. -->
        <button
          class="btn btn-sm btn-primary gap-2"
          data-ui="overview-open-planning"
          @click="openPlanning"
        >
          <i class="fa-solid fa-diagram-project text-xs"></i>
          Planning
          <i class="fa-solid fa-arrow-right text-[10px]"></i>
        </button>
      </div>

      <p v-if="error" class="mt-2 text-xs text-error">
        <i class="fa-solid fa-circle-exclamation mr-1"></i>{{ error }}
      </p>
    </section>

    <div class="flex-1 overflow-y-auto p-4 flex flex-col gap-4">

      <!-- ── The period in numbers ── -->
      <section class="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-2">
        <div class="rounded-xl border border-base-content/10 bg-base-200 p-3">
          <div class="text-[10px] uppercase tracking-widest text-base-content/40">Completed</div>
          <div class="text-2xl font-semibold text-success">{{ totals.completed || 0 }}</div>
          <div class="text-[10px] text-base-content/40">{{ deltaLabel(completedDelta) }}</div>
        </div>
        <div class="rounded-xl border border-base-content/10 bg-base-200 p-3">
          <div class="text-[10px] uppercase tracking-widest text-base-content/40">Created</div>
          <div class="text-2xl font-semibold">{{ totals.created || 0 }}</div>
          <div class="text-[10px] text-base-content/40">{{ deltaLabel(createdDelta) }}</div>
        </div>
        <div class="rounded-xl border border-base-content/10 bg-base-200 p-3">
          <div class="text-[10px] uppercase tracking-widest text-base-content/40">Open now</div>
          <div class="text-2xl font-semibold">{{ totals.open || 0 }}</div>
          <div class="text-[10px] text-base-content/40">backlog of the scope</div>
        </div>
        <div class="rounded-xl border border-error/30 bg-error/5 p-3">
          <div class="text-[10px] uppercase tracking-widest text-base-content/40">Overdue</div>
          <div class="text-2xl font-semibold text-error">{{ totals.overdue || 0 }}</div>
          <div class="text-[10px] text-base-content/40">
            {{ totals.due_soon || 0 }} due soon
          </div>
        </div>
        <div class="rounded-xl border border-base-content/10 bg-base-200 p-3">
          <div class="text-[10px] uppercase tracking-widest text-base-content/40">Blocked</div>
          <div class="text-2xl font-semibold text-warning">{{ totals.blocked || 0 }}</div>
          <div class="text-[10px] text-base-content/40">{{ totals.unassigned || 0 }} unassigned</div>
        </div>
        <div class="rounded-xl border border-base-content/10 bg-base-200 p-3">
          <div class="text-[10px] uppercase tracking-widest text-base-content/40">Tasks/day</div>
          <div class="text-2xl font-semibold">{{ totals.throughput_per_day || 0 }}</div>
          <div class="text-[10px] text-base-content/40">
            {{ totals.human_completed || 0 }} human ·
            {{ totals.ai_completed || 0 }} AI completed
          </div>
        </div>
      </section>

      <!-- ── The last X days, day by day ── -->
      <section class="rounded-xl border border-base-content/10 bg-base-200 p-4" data-ui="overview-series">
        <div class="flex items-center gap-2 mb-3">
          <span class="text-[10px] font-semibold uppercase tracking-widest text-base-content/30">
            Last {{ periodLabel }}
          </span>
          <span class="text-[11px] text-base-content/30">
            {{ totals.updated || 0 }} task(s) moved · {{ totals.completed_late || 0 }} delivered late
          </span>
          <span class="ml-auto flex items-center gap-3 text-[10px] text-base-content/40">
            <span class="flex items-center gap-1">
              <span class="w-2 h-2 rounded-sm bg-success inline-block"></span> completed
            </span>
            <span class="flex items-center gap-1">
              <span class="w-2 h-2 rounded-sm bg-info inline-block"></span> created
            </span>
          </span>
        </div>

        <div class="flex items-end gap-2 h-28">
          <div
            v-for="point in series"
            :key="point.day"
            class="flex-1 flex flex-col items-center justify-end gap-1 min-w-0"
            :title="`${point.day}: ${point.completed} completed, ${point.created} created`"
          >
            <div class="flex items-end gap-0.5 h-full w-full justify-center">
              <div
                class="w-2 rounded-t bg-success/80"
                :style="{ height: barHeight(point.completed) + '%' }"
              ></div>
              <div
                class="w-2 rounded-t bg-info/60"
                :style="{ height: barHeight(point.created) + '%' }"
              ></div>
            </div>
            <span class="text-[9px] text-base-content/40 truncate">{{ point.label }}</span>
          </div>
        </div>
      </section>

      <div class="grid grid-cols-1 xl:grid-cols-3 gap-4">

        <!-- ── Status distribution of the period ── -->
        <section class="rounded-xl border border-base-content/10 bg-base-200 p-4 xl:col-span-1">
          <div class="text-[10px] font-semibold uppercase tracking-widest text-base-content/30 mb-2">
            Status of the period
          </div>
          <p v-if="!statuses.length" class="text-xs text-base-content/40">
            Nothing moved in the last {{ periodLabel }}.
          </p>
          <div v-for="status in statuses" :key="status.status" class="mb-2 last:mb-0">
            <div class="flex items-center gap-2 text-[11px]">
              <span class="badge badge-xs" :class="statusMeta(status.status).badge">
                {{ status.label }}
              </span>
              <span class="ml-auto font-semibold">{{ status.total }}</span>
              <span class="text-base-content/40 w-8 text-right">{{ status.share }}%</span>
            </div>
            <div class="h-1.5 rounded bg-base-content/10 mt-1 overflow-hidden">
              <div
                class="h-full rounded"
                :class="status.closed ? 'bg-success' : 'bg-info'"
                :style="{ width: status.share + '%' }"
              ></div>
            </div>
          </div>
        </section>

        <!-- ── Boards that moved work: the way into the boards ── -->
        <section class="rounded-xl border border-base-content/10 bg-base-200 p-4 xl:col-span-2">
          <div class="flex items-center gap-2 mb-2">
            <span class="text-[10px] font-semibold uppercase tracking-widest text-base-content/30">
              Boards that moved
            </span>
            <span class="text-[11px] text-base-content/30">{{ boards.length }} board(s)</span>
          </div>
          <p v-if="!boards.length" class="text-xs text-base-content/40">
            No board activity in the last {{ periodLabel }}.
          </p>
          <div class="grid grid-cols-1 md:grid-cols-2 gap-2">
            <div
              v-for="board in boards"
              :key="board.id"
              class="rounded-lg border border-base-content/10 bg-base-100 p-2.5 flex flex-col gap-1"
            >
              <div class="flex items-center gap-1 min-w-0">
                <i
                  class="text-[10px]"
                  :class="board.is_sprint
                    ? 'fa-solid fa-timeline text-info'
                    : 'fa-brands fa-trello text-base-content/40'"
                ></i>
                <span class="text-xs font-semibold truncate">{{ board.title }}</span>
                <span v-if="board.is_sprint" class="badge badge-xs badge-info">sprint</span>
                <span v-if="board.overdue" class="badge badge-xs badge-error ml-auto">
                  {{ board.overdue }} overdue
                </span>
              </div>
              <div class="text-[10px] text-base-content/40 truncate">{{ board.project_name }}</div>
              <div class="flex items-center gap-3 text-[11px]">
                <span class="text-success">
                  <i class="fa-solid fa-check text-[9px] mr-1"></i>{{ board.completed }} done
                </span>
                <span><i class="fa-solid fa-plus text-[9px] mr-1"></i>{{ board.created }} new</span>
                <span class="text-base-content/50">{{ board.open }} open</span>
                <button
                  class="btn btn-ghost btn-xs ml-auto gap-1"
                  data-ui="overview-open-board"
                  @click="openBoard(board)"
                >
                  {{ board.is_sprint ? 'Timeline' : 'Board' }}
                  <i class="fa-solid fa-arrow-right text-[9px]"></i>
                </button>
              </div>
            </div>
          </div>
        </section>
      </div>

      <!-- ── Recap: the tasks of the period, newest first ── -->
      <section class="rounded-xl border border-base-content/10 bg-base-200 p-4" data-ui="overview-recap">
        <div class="flex items-center gap-2 mb-2">
          <span class="text-[10px] font-semibold uppercase tracking-widest text-base-content/30">
            Recap · last {{ periodLabel }}
          </span>
          <span class="text-[11px] text-base-content/30">
            {{ recapTotal }} task(s) touched
          </span>
        </div>

        <p v-if="!tasks.length" class="text-xs text-base-content/40">
          No task moved in the last {{ periodLabel }}. Widen the period or open
          <button class="link link-primary" @click="openPlanning">Planning</button>
          for the roadmap.
        </p>

        <div v-else class="flex flex-col divide-y divide-base-content/5">
          <button
            v-for="task in tasks"
            :key="task.id"
            class="flex items-center gap-2 py-1.5 text-left hover:bg-base-content/5 rounded px-1"
            :title="`Open ${task.board || 'board'} in ${task.project_name}`"
            @click="openTaskBoard(task)"
          >
            <span class="badge badge-xs shrink-0" :class="statusMeta(task.status).badge">
              {{ statusMeta(task.status).label }}
            </span>
            <span class="text-xs truncate">{{ task.name }}</span>
            <span class="text-[10px] text-base-content/40 truncate hidden sm:inline">
              {{ task.board }}
            </span>
            <span
              v-if="task.project_name"
              class="text-[10px] text-base-content/30 truncate hidden md:inline"
            >
              {{ task.project_name }}
            </span>
            <span class="ml-auto text-[10px] text-base-content/40 shrink-0">
              {{ whenLabel(task) }}
            </span>
          </button>
        </div>

        <div v-if="tasks.length" class="mt-3 flex items-center gap-2 text-[11px] text-base-content/40">
          <i class="fa-solid fa-circle-info text-[10px]"></i>
          Click a task to open its board · the roadmap, prediction and alarms live in
          <button class="link link-primary" @click="openPlanning">Planning</button>
        </div>
      </section>
    </div>
  </div>
</template>
