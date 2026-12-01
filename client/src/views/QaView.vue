<script setup>
/**
 * QA view — the quality control room of a project.
 *
 * One screen, four questions:
 *   Status   is QA on, how green is it, which suites exist, how does QA decide?
 *   Tests    every test of the project; run one file, a group, a suite or all.
 *   Runs     what happened, with the counters, the failures and the report.
 *   Rules    the policy and the profiles that carry the QA behaviour.
 *
 * The data comes from `/api/qa/*` (see `api/modules/qa.js`), which is the same
 * deterministic engine the agent tools use (`qa_plan`, `qa_run_tests`,
 * `qa_review_changes`): this screen explains and triggers the gate, it never
 * decides on its own. A conversation with the `qa` profile runs next to the
 * screen, so the policy, the rules and the proposal can be read together.
 */
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { $storex } from '@/store'
import { qaModule } from '@/api/modules/qa'
import QaTests from '@/components/qa/QaTests.vue'
import ProfileKnowledgeEditor from '@/components/profiles/ProfileKnowledgeEditor.vue'
import ChatView from '@/views/ChatView.vue'

const route = useRoute()
const router = useRouter()

const api = computed(() => $storex.projects.activeProject?.$api || $storex.api)
const qa = computed(() => (api.value ? qaModule(api.value) : null))

const TABS = [
  { id: 'status', label: 'Status', icon: 'fa-solid fa-gauge-high' },
  { id: 'tests', label: 'Tests', icon: 'fa-solid fa-vial' },
  { id: 'runs', label: 'Runs', icon: 'fa-solid fa-clock-rotate-left' },
  { id: 'rules', label: 'Policy & rules', icon: 'fa-solid fa-scale-balanced' }
]

const activeTab = ref('status')
const status = ref(null)
const inventory = ref(null)
const loading = ref(false)
const busy = ref(false)
const testsBusy = ref(false)
const error = ref('')
const notice = ref('')
const lastRun = ref(null)
const selectedRun = ref(null)
const policyDraft = ref(null)
const policySaving = ref(false)
const ruleProfile = ref('')
const chatBusy = ref(false)
const openedChatId = ref('')
const question = ref('')

const isMobile = computed(() => $storex.ui?.isMobile)
const policy = computed(() => status.value?.policy?.policy || null)
const kpis = computed(() => status.value?.kpis || {})
const coverage = computed(() => status.value?.coverage || null)
const suites = computed(() => status.value?.suites || [])
const profiles = computed(() => status.value?.profiles || [])
const runs = computed(() => status.value?.runs || [])
const latest = computed(() => lastRun.value || status.value?.latest || null)
const qaChat = computed(() =>
  openedChatId.value ? $storex.chats.chats?.[openedChatId.value] || null : null
)
const openedProfile = computed(() => {
  const name = ruleProfile.value
  if (!name) return null
  return profiles.value.find(item => item.name === name) || { name }
})
const chatOpen = computed(() => !!openedChatId.value)
const showContent = computed(() => !isMobile.value || !chatOpen.value)

function errorMessage(ex) {
  return ex?.response?.data?.detail || ex?.message || String(ex)
}

function validTab(tab) {
  return TABS.some(item => item.id === tab) ? tab : 'status'
}

function pct(value) {
  return value === null || value === undefined ? '—' : `${value}%`
}

function seconds(value) {
  if (value === null || value === undefined) return '—'
  return value >= 60 ? `${Math.round(value / 60)}m ${Math.round(value % 60)}s` : `${value}s`
}

function actionClass(action) {
  return {
    allow: 'badge-success',
    warn: 'badge-warning',
    require_approval: 'badge-info',
    block: 'badge-error'
  }[action] || 'badge-ghost'
}

async function loadStatus({ silent = false } = {}) {
  if (!qa.value) return
  if (!silent) loading.value = true
  error.value = ''
  try {
    status.value = await qa.value.status({ runs: 20 })
    policyDraft.value = { ...(status.value.policy?.policy || {}) }
    if (activeTab.value === 'tests' && !inventory.value) await loadTests()
  } catch (ex) {
    error.value = `QA status: ${errorMessage(ex)}`
  } finally {
    loading.value = false
  }
}

async function loadTests() {
  if (!qa.value) return
  testsBusy.value = true
  try {
    inventory.value = await qa.value.tests()
  } catch (ex) {
    error.value = `QA tests: ${errorMessage(ex)}`
  } finally {
    testsBusy.value = false
  }
}

async function run(payload = {}) {
  if (!qa.value || busy.value) return
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    lastRun.value = await qa.value.execute(payload)
    notice.value = lastRun.value.ok
      ? `Green: ${lastRun.value.label || lastRun.value.scope}`
      : `Red: ${lastRun.value.label || lastRun.value.scope} — ${lastRun.value.summary}`
    await loadStatus({ silent: true })
  } catch (ex) {
    error.value = `QA run: ${errorMessage(ex)}`
  } finally {
    busy.value = false
  }
}

async function openRun(run) {
  if (!qa.value || !run?.id) return
  selectedRun.value = selectedRun.value?.id === run.id ? null : await qa.value.run(run.id)
}

async function savePolicy() {
  if (!qa.value || !policyDraft.value) return
  policySaving.value = true
  error.value = ''
  try {
    const updates = {}
    const draft = policyDraft.value
    Object.keys(draft).forEach(key => {
      const current = policy.value?.[key]
      if (JSON.stringify(draft[key]) !== JSON.stringify(current)) updates[key] = draft[key]
    })
    if (!Object.keys(updates).length) {
      notice.value = 'No change to save.'
      return
    }
    status.value.policy = await qa.value.updatePolicy(updates)
    policyDraft.value = { ...(status.value.policy.policy || {}) }
    notice.value = `Policy saved (${Object.keys(updates).join(', ')}). The next gate uses it.`
    await loadStatus({ silent: true })
  } catch (ex) {
    error.value = `QA policy: ${errorMessage(ex)}`
  } finally {
    policySaving.value = false
  }
}

async function resetPolicy() {
  if (!qa.value) return
  policySaving.value = true
  error.value = ''
  try {
    status.value.policy = await qa.value.resetPolicy()
    policyDraft.value = { ...(status.value.policy.policy || {}) }
    notice.value = 'Policy reset to the defaults.'
    await loadStatus({ silent: true })
  } catch (ex) {
    error.value = `QA policy: ${errorMessage(ex)}`
  } finally {
    policySaving.value = false
  }
}

function selectTab(tab) {
  activeTab.value = validTab(tab)
  const query = { ...route.query, tab: activeTab.value }
  router.replace({ query }).catch(() => {})
  if (activeTab.value === 'tests' && !inventory.value) loadTests()
  if (activeTab.value === 'status') loadStatus({ silent: true })
}

/**
 * Open the QA conversation and start it from the current evidence.
 *
 * @param {{profile?: string, rules?: string[]}} options
 *   `profile` polishes the rules of a file profile instead of the qa profile.
 */
async function askQa({ profile = '', rules = null } = {}) {
  if (!qa.value || chatBusy.value) return
  chatBusy.value = true
  error.value = ''
  try {
    const result = await qa.value.chat({
      question: question.value,
      profile,
      rules,
      auto_analyze: true
    })
    if (result?.chat) {
      notice.value = profile
        ? `QA conversation opened to polish ${profile}.`
        : 'QA conversation opened — the review is starting.'
      await openChat(result.chat)
      question.value = ''
    }
  } catch (ex) {
    error.value = `QA chat: ${errorMessage(ex)}`
  } finally {
    chatBusy.value = false
  }
}

async function openChat(chat) {
  if (!chat?.id) return
  const project = $storex.projects.activeProject
  openedChatId.value = chat.id
  if ($storex.chats.chats?.[chat.id]) return
  try {
    await $storex.chats.loadChat({
      id: chat.id,
      owner_project_id: chat.owner_project_id || project?.project_id
    })
  } catch (ex) {
    error.value = `Could not open the QA chat: ${errorMessage(ex)}`
  }
}

function closeChat() {
  openedChatId.value = ''
}

function openFullChat() {
  if (openedChatId.value) $storex.ui.openChat({ id: openedChatId.value })
}

function polishProfile(profile) {
  ruleProfile.value = profile.name
  askQa({
    profile: profile.name,
    rules: (profile.rules || []).map(rule => rule.title)
  })
}

onMounted(async () => {
  activeTab.value = validTab(String(route.query.tab || 'status'))
  await loadStatus()
  if (activeTab.value === 'tests') await loadTests()
})
</script>

<template>
  <div class="h-full w-full flex min-h-0 bg-base-100">
    <div v-show="showContent" class="flex-1 min-w-0 flex flex-col">
      <!-- Header ----------------------------------------------------------->
      <div class="flex flex-wrap items-center gap-2 px-3 py-2 border-b border-base-300 shrink-0">
        <i class="fa-solid fa-vial-circle-check text-primary"></i>
        <span class="font-semibold text-sm">QA</span>
        <span class="badge badge-sm" :class="status?.enabled ? 'badge-success' : 'badge-ghost'">
          {{ status?.enabled ? 'enabled' : 'disabled' }}
        </span>
        <span v-if="kpis.runs" class="text-xs text-base-content/60">
          {{ kpis.green }}/{{ kpis.runs }} green · {{ pct(kpis.pass_rate) }} pass rate
        </span>
        <div class="ml-auto flex items-center gap-1">
          <input
            v-model="question"
            class="input input-xs input-bordered w-48 md:w-72"
            placeholder="Ask the qa profile to change the rules…"
            @keyup.enter="askQa({})"
          />
          <button class="btn btn-xs btn-secondary" :disabled="chatBusy" title="Open a chat with the qa profile about the current QA state" @click="askQa({})">
            <span v-if="chatBusy" class="loading loading-spinner loading-xs"></span>
            <i v-else class="fa-solid fa-comments"></i>
            Ask QA
          </button>
          <button class="btn btn-xs btn-ghost" title="Reload the QA state" @click="loadStatus()">
            <i class="fa-solid fa-rotate"></i>
          </button>
        </div>
      </div>

      <!-- Tabs ------------------------------------------------------------->
      <div class="tabs tabs-boxed tabs-xs px-3 py-1 border-b border-base-300 shrink-0 bg-base-100">
        <a
          v-for="tab in TABS"
          :key="tab.id"
          class="tab gap-1"
          :class="{ 'tab-active': activeTab === tab.id }"
          @click="selectTab(tab.id)"
        >
          <i :class="tab.icon" class="text-xs"></i>
          {{ tab.label }}
        </a>
      </div>

      <!-- Messages --------------------------------------------------------->
      <div v-if="error" class="alert alert-error alert-sm m-2">
        <i class="fa-solid fa-triangle-exclamation"></i>
        <span class="text-xs">{{ error }}</span>
        <button class="btn btn-ghost btn-xs" @click="error = ''"><i class="fa-solid fa-xmark"></i></button>
      </div>
      <div v-if="notice" class="alert alert-info alert-sm m-2">
        <i class="fa-solid fa-circle-info"></i>
        <span class="text-xs">{{ notice }}</span>
        <button class="btn btn-ghost btn-xs" @click="notice = ''"><i class="fa-solid fa-xmark"></i></button>
      </div>

      <!-- Content ---------------------------------------------------------->
      <div class="flex-1 min-h-0 overflow-auto">
        <div v-if="loading && !status" class="p-6 flex items-center gap-2 text-sm text-base-content/60">
          <span class="loading loading-spinner loading-sm"></span> Loading QA…
        </div>

        <!-- STATUS ------------------------------------------------------->
        <div v-else-if="activeTab === 'status'" class="p-3 space-y-3">
          <div class="grid grid-cols-2 lg:grid-cols-4 gap-2">
            <div class="card card-compact bg-base-200/60">
              <div class="card-body p-3">
                <div class="text-xs text-base-content/60">Pass rate</div>
                <div class="text-2xl font-semibold" :class="(kpis.pass_rate || 0) >= 80 ? 'text-success' : 'text-warning'">
                  {{ pct(kpis.pass_rate) }}
                </div>
                <div class="text-xs text-base-content/50">{{ kpis.green || 0 }} green · {{ kpis.red || 0 }} red</div>
              </div>
            </div>
            <div class="card card-compact bg-base-200/60">
              <div class="card-body p-3">
                <div class="text-xs text-base-content/60">Last run</div>
                <div class="text-sm font-semibold truncate" :title="kpis.latest_at">
                  {{ kpis.latest_at || 'never' }}
                </div>
                <div class="text-xs">
                  <span class="badge badge-xs" :class="actionClass(kpis.latest_action)">
                    {{ kpis.latest_action || 'n/a' }}
                  </span>
                  <span class="text-base-content/50 ml-1">{{ seconds(kpis.latest?.duration_seconds) }}</span>
                </div>
              </div>
            </div>
            <div class="card card-compact bg-base-200/60">
              <div class="card-body p-3">
                <div class="text-xs text-base-content/60">Tests</div>
                <div class="text-2xl font-semibold">{{ status?.tests?.totals?.tests || 0 }}</div>
                <div class="text-xs text-base-content/50">
                  {{ status?.tests?.totals?.files || 0 }} file(s) · {{ status?.tests?.totals?.suites || 0 }} suite(s)
                </div>
              </div>
            </div>
            <div class="card card-compact bg-base-200/60">
              <div class="card-body p-3">
                <div class="text-xs text-base-content/60">Coverage</div>
                <div class="text-2xl font-semibold" :class="coverage?.status === 'ok' ? 'text-success' : 'text-base-content/70'">
                  {{ coverage?.available ? pct(coverage.percent) : '—' }}
                </div>
                <div class="text-xs text-base-content/50">threshold {{ coverage?.threshold }}% · {{ coverage?.status }}</div>
              </div>
            </div>
          </div>

          <!-- Suites -->
          <div class="card card-compact bg-base-200/40">
            <div class="card-body p-3 gap-2">
              <div class="flex items-center gap-2">
                <i class="fa-solid fa-layer-group text-primary text-xs"></i>
                <span class="text-xs font-semibold">Suites</span>
                <button class="btn btn-xs btn-primary ml-auto" :disabled="busy" @click="run({ scope: 'all', label: 'All tests' })">
                  <span v-if="busy" class="loading loading-spinner loading-xs"></span>
                  <i v-else class="fa-solid fa-play"></i>
                  Run all
                </button>
              </div>
              <div v-if="!suites.length" class="text-xs text-base-content/50">
                No suite detected. Declare one in the policy (`suites`) or add a pytest/npm test setup.
              </div>
              <div v-for="suite in suites" :key="suite.name" class="flex flex-wrap items-center gap-2 text-xs">
                <span class="badge badge-sm" :class="suite.available ? 'badge-success' : 'badge-warning'">{{ suite.name }}</span>
                <span class="text-base-content/50">{{ suite.kind }}</span>
                <code class="text-[0.7rem] text-base-content/70 truncate max-w-[24rem]">{{ (suite.command || []).join(' ') }}</code>
                <span v-if="!suite.available" class="text-warning">{{ suite.reason }}</span>
                <button class="btn btn-ghost btn-xs ml-auto" :disabled="busy || !suite.available" @click="run({ scope: 'suite', suite: suite.name, label: `Suite ${suite.name}` })">
                  <i class="fa-solid fa-play"></i>
                </button>
              </div>
            </div>
          </div>

          <!-- Ladder -->
          <div class="card card-compact bg-base-200/40">
            <div class="card-body p-3 gap-2">
              <div class="flex items-center gap-2">
                <i class="fa-solid fa-stairs text-primary text-xs"></i>
                <span class="text-xs font-semibold">How QA decides</span>
                <span class="text-xs text-base-content/50">deterministic ladder — the agent and this screen read the same verdict</span>
              </div>
              <div class="overflow-x-auto">
                <table class="table table-xs">
                  <thead>
                    <tr><th>Decision</th><th>Severity</th><th>Meaning</th></tr>
                  </thead>
                  <tbody>
                    <tr v-for="step in (status?.policy?.ladder || [])" :key="step.action">
                      <td><span class="badge badge-xs" :class="actionClass(step.action)">{{ step.action }}</span></td>
                      <td class="font-mono text-xs">{{ step.severity }}</td>
                      <td class="text-xs">{{ step.meaning }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <div class="flex flex-wrap items-center gap-2 text-xs text-base-content/60">
                <span>block&nbsp;≥&nbsp;<code>{{ policy?.block_above }}</code></span>
                <span>approval&nbsp;≥&nbsp;<code>{{ policy?.approval_above }}</code></span>
                <span>warn&nbsp;≥&nbsp;<code>{{ policy?.warn_above }}</code></span>
                <span>failures block: <code>{{ policy?.block_on_failures }}</code></span>
                <span>fail closed: <code>{{ policy?.fail_closed }}</code></span>
                <span>timeout: <code>{{ policy?.max_test_seconds }}s</code></span>
              </div>
            </div>
          </div>

          <!-- Profiles -->
          <div class="card card-compact bg-base-200/40">
            <div class="card-body p-3 gap-2">
              <div class="flex items-center gap-2">
                <i class="fa-solid fa-user-shield text-primary text-xs"></i>
                <span class="text-xs font-semibold">Profiles that define the QA behaviour</span>
                <span class="text-xs text-base-content/50">{{ profiles.length }} profile(s) with a file match</span>
              </div>
              <div v-if="!profiles.length" class="text-xs text-base-content/50">
                No file profile yet. The `qa` profile owns the gate; a profile with a `file_match` owns the rules of the files it is attached to.
              </div>
              <div v-for="item in profiles" :key="item.name" class="flex flex-wrap items-center gap-2 text-xs border-t border-base-300/50 pt-1">
                <span class="badge badge-xs" :class="item.primary ? 'badge-primary' : 'badge-ghost'">{{ item.name }}</span>
                <span class="text-base-content/50">{{ item.rules_count }} rule(s)</span>
                <code class="text-[0.7rem] text-base-content/60 truncate max-w-[22rem]" :title="item.file_match">{{ item.file_match }}</code>
                <div class="ml-auto flex items-center gap-1">
                  <button class="btn btn-ghost btn-xs" title="Polish these rules in a conversation" @click="polishProfile(item)">
                    <i class="fa-solid fa-wand-magic-sparkles"></i>
                    Polish
                  </button>
                  <button class="btn btn-ghost btn-xs" title="Edit the rules of this profile" @click="ruleProfile = item.name; selectTab('rules')">
                    <i class="fa-solid fa-pen"></i>
                  </button>
                </div>
              </div>
            </div>
          </div>

          <!-- Explanation -->
          <details class="card card-compact bg-base-200/40" open>
            <summary class="card-body p-3 cursor-pointer text-xs font-semibold flex flex-row items-center gap-2">
              <i class="fa-solid fa-circle-info text-primary text-xs"></i>
              How QA works in this project
            </summary>
            <div class="px-3 pb-3">
              <pre class="text-xs whitespace-pre-wrap font-sans text-base-content/80">{{ status?.how_it_works }}</pre>
            </div>
          </details>
        </div>

        <!-- TESTS -------------------------------------------------------->
        <QaTests
          v-else-if="activeTab === 'tests'"
          :inventory="inventory"
          :suites="suites"
          :busy="busy || testsBusy"
          :running="latest"
          @run="run"
        />

        <!-- RUNS --------------------------------------------------------->
        <div v-else-if="activeTab === 'runs'" class="p-3 space-y-3">
          <div class="flex items-center gap-2">
            <i class="fa-solid fa-clock-rotate-left text-primary text-xs"></i>
            <span class="text-xs font-semibold">History</span>
            <span class="text-xs text-base-content/50">{{ runs.length }} run(s) · avg {{ seconds(kpis.avg_duration_seconds) }}</span>
            <div class="ml-auto flex items-center gap-1">
              <button class="btn btn-xs btn-ghost" title="Reload" @click="loadStatus({ silent: true })">
                <i class="fa-solid fa-rotate"></i>
              </button>
            </div>
          </div>

          <div v-if="kpis.trend?.length" class="flex items-end gap-1 h-12 px-1 py-1 bg-base-200/50 rounded">
            <div
              v-for="point in [...kpis.trend].reverse()"
              :key="point.id"
              class="flex-1 rounded-sm"
              :class="point.ok ? 'bg-success' : 'bg-error'"
              :style="{ height: `${Math.max(12, Math.min(100, point.seconds ? 20 + point.seconds : 25))}%` }"
              :title="`${point.at} · ${point.ok ? 'green' : 'red'} · ${point.passed} passed / ${point.failed} failed · ${point.seconds}s`"
            ></div>
          </div>

          <div v-if="!runs.length" class="text-sm text-base-content/50">
            No run recorded yet. Open <b>Tests</b> and run one.
          </div>
          <div v-else class="overflow-x-auto">
            <table class="table table-xs">
              <thead>
                <tr><th></th><th>When</th><th>What</th><th>Decision</th><th>Counters</th><th>Duration</th><th></th></tr>
              </thead>
              <tbody>
                <template v-for="run in runs" :key="run.id">
                  <tr class="hover cursor-pointer" @click="openRun(run)">
                    <td><span class="badge badge-xs" :class="run.ok ? 'badge-success' : 'badge-error'">{{ run.ok ? 'green' : 'red' }}</span></td>
                    <td class="text-xs whitespace-nowrap">{{ run.created_at }}</td>
                    <td class="text-xs">{{ run.label || run.scope }}</td>
                    <td><span class="badge badge-xs" :class="actionClass(run.action)">{{ run.action }}</span></td>
                    <td class="text-xs font-mono">
                      {{ run.totals?.passed || 0 }}p / {{ run.totals?.failed || 0 }}f / {{ run.totals?.errors || 0 }}e
                    </td>
                    <td class="text-xs">{{ seconds(run.duration_seconds) }}</td>
                    <td><i :class="selectedRun?.id === run.id ? 'fa-solid fa-chevron-up' : 'fa-solid fa-chevron-down'" class="text-xs text-base-content/40"></i></td>
                  </tr>
                  <tr v-if="selectedRun?.id === run.id">
                    <td colspan="7" class="bg-base-200/40">
                      <div class="space-y-1">
                        <div v-for="item in selectedRun.runs || []" :key="item.suite" class="text-xs">
                          <span class="font-mono">{{ item.suite }}</span>
                          <span class="text-base-content/60"> — {{ item.passed }} passed, {{ item.failed }} failed, {{ item.errors }} errors, {{ item.skipped }} skipped</span>
                          <div v-if="item.error" class="text-error">{{ item.error }}</div>
                          <ul v-if="(item.failures || []).length" class="pl-4 text-error font-mono">
                            <li v-for="failure in item.failures" :key="failure.id">{{ failure.id }} — {{ failure.status }}</li>
                          </ul>
                        </div>
                        <details>
                          <summary class="text-xs cursor-pointer text-base-content/60">Report</summary>
                          <pre class="text-xs whitespace-pre-wrap font-sans">{{ selectedRun.report }}</pre>
                        </details>
                        <details v-if="(selectedRun.runs || []).some(item => item.output_tail)">
                          <summary class="text-xs cursor-pointer text-base-content/60">Output</summary>
                          <pre class="text-[0.7rem] whitespace-pre-wrap max-h-64 overflow-auto">{{ (selectedRun.runs || []).map(item => item.output_tail).join('\n') }}</pre>
                        </details>
                      </div>
                    </td>
                  </tr>
                </template>
              </tbody>
            </table>
          </div>
        </div>

        <!-- RULES -------------------------------------------------------->
        <div v-else-if="activeTab === 'rules'" class="p-3 space-y-3">
          <div class="card card-compact bg-base-200/40">
            <div class="card-body p-3 gap-3">
              <div class="flex items-center gap-2">
                <i class="fa-solid fa-scale-balanced text-primary text-xs"></i>
                <span class="text-xs font-semibold">QA policy</span>
                <span class="text-xs text-base-content/50">stored in the project settings under <code>qa_policy</code></span>
                <div class="ml-auto flex items-center gap-1">
                  <button class="btn btn-xs btn-ghost" :disabled="policySaving" title="Back to the defaults" @click="resetPolicy">
                    <i class="fa-solid fa-rotate-left"></i>
                    Reset
                  </button>
                  <button class="btn btn-xs btn-primary" :disabled="policySaving || !policyDraft" @click="savePolicy">
                    <span v-if="policySaving" class="loading loading-spinner loading-xs"></span>
                    <i v-else class="fa-solid fa-floppy-disk"></i>
                    Save
                  </button>
                </div>
              </div>

              <div v-if="policyDraft" class="grid grid-cols-2 lg:grid-cols-4 gap-2 text-xs">
                <label class="flex items-center gap-2">
                  <input v-model="policyDraft.enabled" type="checkbox" class="toggle toggle-xs toggle-primary" />
                  QA enabled
                </label>
                <label class="flex items-center gap-2">
                  <input v-model="policyDraft.block_on_failures" type="checkbox" class="toggle toggle-xs" />
                  failures block
                </label>
                <label class="flex items-center gap-2">
                  <input v-model="policyDraft.block_missing_tests" type="checkbox" class="toggle toggle-xs" />
                  missing tests block
                </label>
                <label class="flex items-center gap-2">
                  <input v-model="policyDraft.fail_closed" type="checkbox" class="toggle toggle-xs" />
                  fail closed
                </label>
                <label class="flex items-center gap-2">
                  <input v-model="policyDraft.require_tests_for_changes" type="checkbox" class="toggle toggle-xs" />
                  require tests for changes
                </label>
                <label class="flex flex-col gap-1">
                  <span class="text-base-content/60">Min coverage %</span>
                  <input v-model.number="policyDraft.min_coverage" type="number" min="0" max="100" class="input input-xs input-bordered" />
                </label>
                <label class="flex flex-col gap-1">
                  <span class="text-base-content/60">Max test seconds</span>
                  <input v-model.number="policyDraft.max_test_seconds" type="number" min="10" max="3600" class="input input-xs input-bordered" />
                </label>
                <label class="flex flex-col gap-1">
                  <span class="text-base-content/60">Flaky repeats</span>
                  <input v-model.number="policyDraft.flaky_repeats" type="number" min="2" max="10" class="input input-xs input-bordered" />
                </label>
                <label class="flex flex-col gap-1">
                  <span class="text-base-content/60">Block above</span>
                  <select v-model="policyDraft.block_above" class="select select-xs select-bordered">
                    <option v-for="severity in (status?.policy?.severities || [])" :key="severity" :value="severity">{{ severity }}</option>
                  </select>
                </label>
                <label class="flex flex-col gap-1">
                  <span class="text-base-content/60">Approval above</span>
                  <select v-model="policyDraft.approval_above" class="select select-xs select-bordered">
                    <option v-for="severity in (status?.policy?.severities || [])" :key="severity" :value="severity">{{ severity }}</option>
                  </select>
                </label>
                <label class="flex flex-col gap-1">
                  <span class="text-base-content/60">Warn above</span>
                  <select v-model="policyDraft.warn_above" class="select select-xs select-bordered">
                    <option v-for="severity in (status?.policy?.severities || [])" :key="severity" :value="severity">{{ severity }}</option>
                  </select>
                </label>
                <label class="flex flex-col gap-1 col-span-2 lg:col-span-1">
                  <span class="text-base-content/60">Ignore paths (one per line)</span>
                  <textarea
                    :value="(policyDraft.ignore_paths || []).join('\n')"
                    class="textarea textarea-xs textarea-bordered h-16 font-mono"
                    placeholder="vendor/**"
                    @change="policyDraft.ignore_paths = $event.target.value.split('\n').map(item => item.trim()).filter(Boolean)"
                  ></textarea>
                </label>
              </div>
              <div class="text-xs text-base-content/50">
                {{ status?.policy?.is_default ? 'Using the defaults.' : `Overrides stored: ${Object.keys(status?.policy?.stored || {}).join(', ')}` }}
              </div>
            </div>
          </div>

          <div class="card card-compact bg-base-200/40">
            <div class="card-body p-3 gap-2">
              <div class="flex items-center gap-2">
                <i class="fa-solid fa-user-shield text-primary text-xs"></i>
                <span class="text-xs font-semibold">Rules of the QA profiles</span>
                <span class="text-xs text-base-content/50">
                  the qa profile decides the gate; a file profile decides what QA asks for its files
                </span>
              </div>
              <div class="flex flex-wrap gap-1">
                <button
                  v-for="item in profiles"
                  :key="item.name"
                  class="btn btn-xs"
                  :class="ruleProfile === item.name ? 'btn-primary' : 'btn-ghost'"
                  @click="ruleProfile = item.name"
                >
                  {{ item.name }}
                  <span class="badge badge-xs">{{ item.rules_count }}</span>
                </button>
              </div>
              <div v-if="ruleProfile" class="border-t border-base-300/60 pt-2">
                <ProfileKnowledgeEditor :profile="openedProfile" :api="api" @changed="loadStatus({ silent: true })" />
              </div>
              <div v-else class="text-xs text-base-content/50">
                Select a profile to read and polish its rules — or use <b>Polish</b> in the Status tab to
                have the qa profile propose the exact text.
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- QA conversation ---------------------------------------------------->
    <div v-if="chatOpen" class="w-full md:w-[430px] shrink-0 h-full flex flex-col border-l border-base-300">
      <div class="flex items-center gap-1 px-2 py-1 border-b border-base-300 shrink-0">
        <button class="btn btn-ghost btn-xs" :title="isMobile ? 'Back to QA' : 'Close the QA chat'" @click="closeChat">
          <i :class="isMobile ? 'fa-solid fa-arrow-left' : 'fa-solid fa-xmark'"></i>
        </button>
        <i class="fa-solid fa-comments text-primary text-xs"></i>
        <span class="text-xs font-semibold truncate">{{ qaChat?.name || 'QA' }}</span>
        <button class="btn btn-ghost btn-xs ml-auto" title="Open in the full chat screen" @click="openFullChat">
          <i class="fa-solid fa-up-right-from-square"></i>
        </button>
      </div>
      <ChatView v-if="qaChat" :chat="qaChat" class="flex-1 min-h-0" />
      <div v-else class="flex-1 flex items-center justify-center gap-2 text-sm text-base-content/50">
        <span class="loading loading-spinner loading-sm"></span> Loading chat…
      </div>
    </div>
  </div>
</template>
