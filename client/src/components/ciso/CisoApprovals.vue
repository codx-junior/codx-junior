<script setup>
/**
 * CISO approvals: the one door for a destructive operation.
 *
 * A low-level destructive primitive — a recursive delete written inline or
 * hidden inside a generated script — is refused by the command gate, and the
 * refusal names an approval request. This panel is where a human decides:
 *
 *   * **what** was attempted (the command, the scripts it executes),
 *   * **why** it was refused (the rule that fired, its severity),
 *   * **who** asked, and **who** decided with what justification.
 *
 * Approving lifts exactly ONE execution of that command, bound to the sha256 of
 * the scripts it runs, and expires. Denying keeps the door closed. Every
 * decision lands in the audit journal (`ciso_approval`), so it is part of the
 * security report: the ledger never forgets who allowed what.
 */
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { formatAge, formatDate } from './format'

const props = defineProps({
  api: { type: Object, default: null }
})

const emit = defineEmits(['changed'])

const pending = ref([])
const history = ref([])
const summary = ref({})
const loading = ref(false)
const busy = ref('')
const error = ref('')
const notice = ref('')
const notes = ref({})
const ttl = ref(900)
let timer = null

const counts = computed(() => summary.value?.counts || {})
const pendingCount = computed(() => pending.value.length)

const HISTORY_STATE = {
  approved: { label: 'approved', class: 'badge-warning' },
  used: { label: 'used', class: 'badge-error' },
  denied: { label: 'denied', class: 'badge-ghost' },
  expired: { label: 'expired', class: 'badge-ghost' }
}

function stateBadge(state) {
  return HISTORY_STATE[state] || { label: state || '—', class: 'badge-ghost' }
}

function errorMessage(ex) {
  return ex?.response?.data?.detail || ex?.message || String(ex)
}

async function load({ silent = false } = {}) {
  if (!props.api) return
  if (!silent) loading.value = true
  error.value = ''
  try {
    const payload = await props.api.ciso.approvals({ limit: 50 })
    pending.value = payload?.pending || []
    history.value = payload?.history || []
    summary.value = payload?.summary || {}
  } catch (ex) {
    error.value = errorMessage(ex)
  } finally {
    if (!silent) loading.value = false
  }
  schedule()
}

function schedule() {
  if (timer) clearTimeout(timer)
  timer = setTimeout(() => load({ silent: true }), 15000)
}

async function decide(request, approve) {
  if (!props.api) return
  busy.value = request.id
  error.value = ''
  notice.value = ''
  try {
    const decided = await props.api.ciso.decideApproval(request.id, {
      approve,
      ttl: ttl.value,
      note: notes.value[request.id] || ''
    })
    notice.value = approve
      ? `Approved for one use (${Math.round(ttl.value / 60)} min). The agent must retry the same command.`
      : `Denied. The operation stays blocked.`
    delete notes.value[request.id]
    await load({ silent: true })
    emit('changed', decided)
  } catch (ex) {
    error.value = errorMessage(ex)
  } finally {
    busy.value = ''
  }
}

onMounted(load)
onUnmounted(() => {
  if (timer) clearTimeout(timer)
})
</script>

<template>
  <div class="flex flex-col gap-3">
    <div v-if="error" class="alert alert-error text-sm py-2">
      <i class="fa-solid fa-triangle-exclamation"></i>
      <span class="flex-1">{{ error }}</span>
      <button class="btn btn-xs btn-ghost" @click="error = ''"><i class="fa-solid fa-xmark"></i></button>
    </div>
    <div v-if="notice" class="alert alert-success text-sm py-2">
      <i class="fa-solid fa-circle-check"></i>
      <span class="flex-1">{{ notice }}</span>
      <button class="btn btn-xs btn-ghost" @click="notice = ''"><i class="fa-solid fa-xmark"></i></button>
    </div>

    <div class="text-xs text-base-content/60">
      Destructive low-level operations are <strong>banned</strong>: the command gate refuses them, including a
      delete moved into a script. Only a destructive finding can be approved here — a malicious, exfiltration,
      supply-chain or secret finding never can — and an approval covers <strong>one</strong> execution of
      exactly that command and script content.
    </div>

    <div class="grid grid-cols-2 sm:grid-cols-5 gap-2 text-center">
      <div class="rounded bg-base-200/60 border border-base-300 p-2">
        <div class="text-lg font-semibold tabular-nums" :class="pendingCount ? 'text-warning' : ''">{{ pendingCount }}</div>
        <div class="text-[10px] uppercase text-base-content/50">pending</div>
      </div>
      <div class="rounded bg-base-200/60 border border-base-300 p-2">
        <div class="text-lg font-semibold tabular-nums">{{ counts.approved || 0 }}</div>
        <div class="text-[10px] uppercase text-base-content/50">approved</div>
      </div>
      <div class="rounded bg-base-200/60 border border-base-300 p-2">
        <div class="text-lg font-semibold tabular-nums">{{ counts.used || 0 }}</div>
        <div class="text-[10px] uppercase text-base-content/50">used</div>
      </div>
      <div class="rounded bg-base-200/60 border border-base-300 p-2">
        <div class="text-lg font-semibold tabular-nums">{{ counts.denied || 0 }}</div>
        <div class="text-[10px] uppercase text-base-content/50">denied</div>
      </div>
      <div class="rounded bg-base-200/60 border border-base-300 p-2">
        <div class="text-lg font-semibold tabular-nums">{{ counts.expired || 0 }}</div>
        <div class="text-[10px] uppercase text-base-content/50">expired</div>
      </div>
    </div>

    <div class="flex items-center justify-between gap-2">
      <div class="text-xs font-semibold">Waiting for a human</div>
      <div class="flex items-center gap-2">
        <label class="text-[11px] text-base-content/60">approval lifetime</label>
        <select v-model.number="ttl" class="select select-xs select-bordered">
          <option :value="300">5 min</option>
          <option :value="900">15 min</option>
          <option :value="1800">30 min</option>
          <option :value="3600">1 h</option>
        </select>
        <button class="btn btn-xs btn-ghost" :disabled="loading" @click="load()">
          <i class="fa-solid fa-rotate" :class="{ 'animate-spin': loading }"></i>
        </button>
      </div>
    </div>

    <div v-if="!pendingCount" class="text-xs text-base-content/50">
      Nothing is waiting: no destructive operation was requested.
    </div>

    <div v-for="request in pending" :key="request.id" class="rounded border border-warning/40 bg-base-200/40 p-2 flex flex-col gap-2">
      <div class="flex flex-wrap items-center gap-1.5 text-xs">
        <span class="badge badge-xs badge-warning">pending</span>
        <span class="font-mono text-[11px]">{{ request.id }}</span>
        <span v-if="request.created_at_iso" class="text-base-content/50">· {{ formatAge(request.created_at_iso) }}</span>
        <span v-if="request.requested_by" class="text-base-content/50">· asked by {{ request.requested_by }}</span>
      </div>

      <div class="font-mono text-[11px] break-all bg-base-300/40 rounded px-1.5 py-1">{{ request.command }}</div>

      <div class="flex flex-wrap gap-1 text-[10px]">
        <span v-for="rule in request.rules" :key="rule" class="badge badge-xs badge-error">{{ rule }}</span>
        <span v-for="script in request.scripts" :key="script.path" class="badge badge-xs badge-ghost" :title="script.sha256">
          <i class="fa-solid fa-file-code mr-1"></i>{{ script.path }}
        </span>
      </div>

      <div class="flex flex-col sm:flex-row gap-1.5 sm:items-center">
        <input
          v-model="notes[request.id]"
          class="input input-xs input-bordered flex-1"
          placeholder="Why (recorded with the decision)"
        />
        <div class="flex gap-1">
          <button class="btn btn-xs btn-warning" :disabled="busy === request.id" @click="decide(request, true)">
            <span v-if="busy === request.id" class="loading loading-spinner loading-xs"></span>
            <i v-else class="fa-solid fa-check"></i>
            Approve once
          </button>
          <button class="btn btn-xs btn-ghost" :disabled="busy === request.id" @click="decide(request, false)">
            <i class="fa-solid fa-ban"></i>
            Deny
          </button>
        </div>
      </div>
    </div>

    <div class="text-xs font-semibold mt-1">Decisions (audit trail)</div>
    <div v-if="!history.length" class="text-xs text-base-content/50">No decision recorded yet.</div>
    <div v-else class="overflow-x-auto">
      <table class="table table-xs">
        <thead>
          <tr>
            <th>State</th>
            <th>Command</th>
            <th class="hidden md:table-cell">Rules</th>
            <th>Approver</th>
            <th class="hidden sm:table-cell">When</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="entry in history" :key="entry.id">
            <td>
              <span class="badge badge-xs" :class="stateBadge(entry.state).class">{{ stateBadge(entry.state).label }}</span>
            </td>
            <td class="font-mono text-[11px] max-w-72 truncate" :title="entry.command">{{ entry.command || '—' }}</td>
            <td class="hidden md:table-cell">
              <span v-for="rule in entry.rules" :key="rule" class="badge badge-xs badge-ghost mr-1">{{ rule }}</span>
            </td>
            <td class="text-[11px]">{{ entry.approver || '—' }}</td>
            <td class="hidden sm:table-cell text-[11px] text-base-content/60">
              {{ entry.decided_at ? formatDate(new Date(entry.decided_at * 1000).toISOString()) : (entry.created_at_iso ? formatDate(entry.created_at_iso) : '—') }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
