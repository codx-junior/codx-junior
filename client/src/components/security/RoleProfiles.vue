<script>
/**
 * Roles & permissions — the screen an administrator opens to answer
 * "what is this person allowed to do?".
 *
 * The API owns the truth (`codx/junior/security/user_roles.py`): a role is a
 * document with a feature policy, a tool policy, chat rules and limits, and the
 * backend applies it on every request. This component only edits that document,
 * and it does so the way a non-technical administrator thinks:
 *
 * 1. **What they can use** — 49 technical flags, translated by
 *    `utils/roleProfiles.js` into four readable areas plus one collapsed
 *    "technical extras" block (nothing is hidden from the document: an untouched
 *    group keeps its state).
 * 2. **What the assistant may do** — four presets in plain words ("Full access",
 *    "Careful", "Look up only", "Chat only") that write the very same
 *    `mode/allow/deny` policy. The raw wildcard lists stay available under
 *    "Advanced", for the cases a preset cannot express.
 * 3. **Safety & limits** — three switches with a sentence each, plus a daily
 *    budget with quick picks.
 *
 * It loads `GET /api/user-roles` (admin only) and is mounted by
 * `SecurityUserList.vue`.
 */
import { userRolesModule } from '@/api/modules/userRoles'
import {
  TOKEN_PRESETS,
  TOOL_PRESETS,
  accessHeadline,
  groupFeatures,
  grantedFeatureCount,
  groupLabels,
  roleSummaryLines,
  slugify,
  toolPresetOf,
  toolsForPreset
} from '@/utils/roleProfiles'

const emptyRole = () => ({
  id: '',
  name: '',
  description: '',
  icon: 'fa-solid fa-user',
  features: { mode: 'allowlist', allow: [], deny: [] },
  tools: { mode: 'allowlist', allow: [], deny: [] },
  chat: {
    profile_mode: 'all',
    allowed_profiles: [],
    blocked_profiles: [],
    prompt_injection_guard: false,
    allow_delegation: true,
    allow_autonomy: true
  },
  limits: { max_tokens_per_day: null, max_profiles: null }
})

const clone = (value) => JSON.parse(JSON.stringify(value))

export default {
  name: 'RoleProfiles',
  data() {
    return {
      loading: false,
      saving: false,
      error: '',
      notice: '',
      catalog: { roles: [], features: [], builtin_ids: [], default_role: '', tools: {} },
      selectedId: '',
      draft: null,
      baseline: '',
      chips: { toolAllow: '', toolDeny: '', featureDeny: '', blockedProfile: '' },
      assignUsername: '',
      showExtras: false
    }
  },
  computed: {
    roles() {
      return this.catalog.roles || []
    },
    builtinIds() {
      return this.catalog.builtin_ids || []
    },
    isBuiltin() {
      return !!this.draft && this.builtinIds.includes(this.draft.id)
    },
    isNew() {
      return !this.selectedId
    },
    groups() {
      return groupFeatures(this.catalog.features, this.draft)
    },
    mainGroups() {
      return this.groups.filter((group) => !group.advanced)
    },
    extraGroups() {
      return this.groups.filter((group) => group.advanced)
    },
    extrasGranted() {
      return this.extraGroups.reduce((total, group) => total + group.granted, 0)
    },
    extrasTotal() {
      return this.extraGroups.reduce((total, group) => total + group.total, 0)
    },
    usesEverything() {
      return this.draft?.features?.mode === 'all'
    },
    grantedTotal() {
      return grantedFeatureCount(this.draft, this.catalog.features)
    },
    totalFeatures() {
      return this.groups.reduce((total, group) => total + group.total, 0)
    },
    presetId() {
      return toolPresetOf(this.draft)
    },
    summary() {
      return roleSummaryLines(this.draft, this.catalog.features)
    },
    headline() {
      return accessHeadline(this.draft, this.catalog.features)
    },
    dirty() {
      if (!this.draft) return false
      return this.snapshot() !== this.baseline
    },
    tokenPresets() {
      return TOKEN_PRESETS
    },
    toolPresets() {
      return TOOL_PRESETS
    }
  },
  mounted() {
    // The module factory only needs the shared API instance (`this.$api`), so
    // the screen works without registering a new global accessor.
    this.rolesApi = userRolesModule(this.$api)
    this.load()
  },
  methods: {
    async load() {
      this.loading = true
      this.error = ''
      try {
        this.catalog = await this.rolesApi.catalog()
        const wanted = this.selectedId || this.catalog.default_role
        const target = this.roles.some((role) => role.id === wanted)
          ? wanted
          : this.roles[0]?.id || ''
        if (target) this.select(target)
      } catch (ex) {
        this.error = this.messageOf(ex)
        this.draft = null
      } finally {
        this.loading = false
      }
    },
    messageOf(ex) {
      const detail = ex?.response?.data?.detail ?? ex?.detail ?? ex?.message
      if (!detail) return String(ex)
      if (typeof detail === 'string') return detail
      return detail.message || JSON.stringify(detail)
    },
    /** Everything the editor can change, in a stable order (used for `dirty`). */
    snapshot() {
      const draft = this.draft || {}
      return JSON.stringify({
        id: draft.id || '',
        name: draft.name || '',
        description: draft.description || '',
        features: {
          mode: draft.features?.mode || 'allowlist',
          allow: [...(draft.features?.allow || [])].sort(),
          deny: [...(draft.features?.deny || [])].sort()
        },
        tools: {
          mode: draft.tools?.mode || 'allowlist',
          allow: [...(draft.tools?.allow || [])].sort(),
          deny: [...(draft.tools?.deny || [])].sort()
        },
        chat: {
          blocked_profiles: [...(draft.chat?.blocked_profiles || [])].sort(),
          prompt_injection_guard: !!draft.chat?.prompt_injection_guard,
          allow_delegation: draft.chat?.allow_delegation !== false,
          allow_autonomy: draft.chat?.allow_autonomy !== false
        },
        limits: {
          max_tokens_per_day: draft.limits?.max_tokens_per_day ?? null,
          max_profiles: draft.limits?.max_profiles ?? null
        }
      })
    },
    select(roleId) {
      const role = this.roles.find((item) => item.id === roleId)
      if (!role) return
      this.selectedId = roleId
      this.draft = clone(role)
      this.baseline = this.snapshot()
      this.chips = { toolAllow: '', toolDeny: '', featureDeny: '', blockedProfile: '' }
      this.assignUsername = ''
      this.notice = ''
      this.error = ''
      this.showExtras = false
    },
    newRole() {
      this.selectedId = ''
      this.draft = emptyRole()
      this.baseline = ''
      this.chips = { toolAllow: '', toolDeny: '', featureDeny: '', blockedProfile: '' }
      this.assignUsername = ''
      this.error = ''
      this.notice = 'New role. Give it a name, then pick what its people can use.'
    },
    /** Start a new role from the permissions of an existing one. */
    applyTemplate(roleId) {
      const template = this.roles.find((role) => role.id === roleId)
      if (!template) {
        this.draft = emptyRole()
      } else {
        const copy = clone(template)
        this.draft = {
          ...emptyRole(),
          ...copy,
          id: '',
          name: copy.name ? `${copy.name} copy` : '',
          description: copy.description || '',
          builtin: false
        }
      }
      this.notice = roleId
        ? `Starting from "${template?.name}" — change the name and save.`
        : 'Starting from scratch.'
    },
    /** Duplicate the role being edited into a new custom role. */
    duplicate() {
      if (!this.draft) return
      const copy = clone(this.draft)
      this.selectedId = ''
      this.draft = {
        ...copy,
        id: '',
        name: copy.name ? `${copy.name} copy` : 'New role',
        builtin: false
      }
      this.baseline = ''
      this.error = ''
      this.notice = 'Copy ready. It becomes a role of its own when you save it.'
    },
    // ---- Features ---------------------------------------------------------
    setFeatureMode(mode) {
      if (!this.draft) return
      if (mode === 'all') {
        this.draft.features.mode = 'all'
        return
      }
      // Switching to "only what I choose" starts from what the role sees today,
      // so the screen never silently revokes everything.
      if (!(this.draft.features.allow || []).length) {
        this.draft.features.allow = this.groups
          .flatMap((group) => group.features)
          .filter((feature) => feature.enabled)
          .map((feature) => feature.id)
      }
      this.draft.features.mode = 'allowlist'
    },
    toggleFeature(feature) {
      const allow = (this.draft.features.allow || []).filter((id) => id !== feature.id)
      if (!feature.enabled) allow.push(feature.id)
      this.draft.features.allow = allow
      this.draft.features.deny = (this.draft.features.deny || []).filter((id) => id !== feature.id)
    },
    setGroup(group, value) {
      const allow = new Set(this.draft.features.allow || [])
      const deny = new Set(this.draft.features.deny || [])
      group.features.forEach((feature) => {
        deny.delete(feature.id)
        if (value) allow.add(feature.id)
        else allow.delete(feature.id)
      })
      this.draft.features.allow = [...allow]
      this.draft.features.deny = [...deny]
    },
    /** Friendly area labels of a role: what its card shows under the name. */
    roleAreas(role, max = 2) {
      if (role?.features?.mode === 'all') return []
      return groupLabels(role, this.catalog.features, max)
    },
    /** One phrase saying how much of the app the role opens. */
    roleHeadline(role) {
      return accessHeadline(role, this.catalog.features)
    },
    // ---- Tools ------------------------------------------------------------
    choosePreset(presetId) {
      this.draft.tools = toolsForPreset(presetId)
    },
    chipTarget(kind) {
      if (kind === 'toolAllow') return this.draft.tools.allow
      if (kind === 'toolDeny') return this.draft.tools.deny
      if (kind === 'featureDeny') return this.draft.features.deny
      return this.draft.chat.blocked_profiles
    },
    addChip(kind) {
      const value = String(this.chips[kind] || '').trim().toLowerCase()
      if (!value) return
      const target = this.chipTarget(kind)
      if (!target.includes(value)) target.push(value)
      this.chips[kind] = ''
    },
    removeChip(kind, index) {
      this.chipTarget(kind).splice(index, 1)
    },
    // ---- Limits -----------------------------------------------------------
    setTokens(value) {
      this.draft.limits.max_tokens_per_day = value
    },
    sameTokens(value) {
      const current = this.draft?.limits?.max_tokens_per_day
      if (value === null) return current === null || current === undefined || current === ''
      return Number(current) === value
    },
    undo() {
      const role = this.roles.find((item) => item.id === this.selectedId)
      if (role) {
        this.select(role.id)
        this.notice = 'Changes discarded.'
      } else {
        this.newRole()
      }
    },
    // ---- Persistence ------------------------------------------------------
    payload() {
      const draft = clone(this.draft)
      draft.id = draft.id || slugify(draft.name)
      draft.name = String(draft.name || '').trim()
      draft.description = String(draft.description || '').trim()
      draft.features.allow = draft.features.allow || []
      draft.features.deny = draft.features.deny || []
      draft.tools.allow = draft.tools.allow || []
      draft.tools.deny = draft.tools.deny || []
      draft.chat.blocked_profiles = draft.chat.blocked_profiles || []
      draft.limits.max_tokens_per_day = this.numberOrNull(draft.limits.max_tokens_per_day)
      draft.limits.max_profiles = this.numberOrNull(draft.limits.max_profiles)
      delete draft.builtin
      return draft
    },
    numberOrNull(value) {
      if (value === '' || value === null || value === undefined) return null
      const parsed = Number(value)
      return Number.isFinite(parsed) ? parsed : null
    },
    async save() {
      if (!this.draft) return
      if (!String(this.draft.name || '').trim()) {
        this.error = 'Give the role a name first: that is what people see in their account.'
        return
      }
      this.saving = true
      this.error = ''
      this.notice = ''
      try {
        const body = this.payload()
        const saved = this.selectedId
          ? await this.rolesApi.update(this.selectedId, body)
          : await this.rolesApi.create(body)
        this.notice = `Saved. Everyone with the role "${saved.name || saved.id}" gets it on their next sign in.`
        this.selectedId = saved.id
        await this.load()
        this.select(saved.id)
      } catch (ex) {
        this.error = this.messageOf(ex)
      } finally {
        this.saving = false
      }
    },
    async resetRole() {
      if (!this.isBuiltin) return
      this.saving = true
      this.error = ''
      try {
        await this.rolesApi.reset(this.selectedId)
        await this.load()
        this.select(this.selectedId)
        this.notice = 'Back to the permissions this role shipped with.'
      } catch (ex) {
        this.error = this.messageOf(ex)
      } finally {
        this.saving = false
      }
    },
    async remove() {
      if (this.isBuiltin) return
      this.saving = true
      this.error = ''
      try {
        await this.rolesApi.remove(this.selectedId)
        this.notice = 'Role deleted.'
        this.selectedId = ''
        await this.load()
      } catch (ex) {
        this.error = this.messageOf(ex)
      } finally {
        this.saving = false
      }
    },
    async assign() {
      const username = String(this.assignUsername || '').trim()
      if (!username || !this.selectedId) return
      this.saving = true
      this.error = ''
      try {
        const result = await this.rolesApi.assign(this.selectedId, username)
        this.notice = `"${result.username}" now has the role "${result.role}".`
        this.assignUsername = ''
      } catch (ex) {
        this.error = this.messageOf(ex)
      } finally {
        this.saving = false
      }
    }
  }
}
</script>

<template>
  <div class="w-full flex flex-col gap-4" data-ui="role-profiles">
    <!-- Header -->
    <div class="flex flex-wrap items-center justify-between gap-3 bg-gradient-to-r from-primary/10 to-transparent rounded-2xl p-4">
      <div class="flex items-center gap-3">
        <div class="bg-primary/20 rounded-xl p-3">
          <i class="fa-solid fa-user-shield text-primary text-xl"></i>
        </div>
        <div>
          <h2 class="text-base font-bold">Roles &amp; permissions</h2>
          <p class="text-xs text-base-content/60">
            A role decides what a person can use and what the assistant may do for them.
            Everybody with the same role sees the same app.
          </p>
        </div>
      </div>
      <div class="flex items-center gap-2">
        <button class="btn btn-ghost btn-sm" :disabled="loading" title="Reload" @click="load">
          <i class="fa-solid fa-rotate" :class="loading ? 'animate-spin' : ''"></i>
        </button>
        <button class="btn btn-primary btn-sm gap-1" @click="newRole">
          <i class="fa-solid fa-plus"></i> New role
        </button>
      </div>
    </div>

    <div v-if="error" class="alert alert-error py-2 text-xs">
      <i class="fa-solid fa-triangle-exclamation"></i>
      <span>{{ error }}</span>
    </div>
    <div v-if="notice" class="alert alert-success py-2 text-xs">
      <i class="fa-solid fa-circle-check"></i>
      <span>{{ notice }}</span>
    </div>

    <div v-if="loading && !roles.length" class="flex items-center justify-center gap-2 py-16 text-sm text-base-content/50">
      <span class="loading loading-spinner loading-sm"></span> Loading roles…
    </div>

    <div v-else-if="!roles.length && !draft" class="flex flex-col items-center gap-2 py-16 text-center text-sm text-base-content/50">
      <i class="fa-solid fa-lock text-3xl"></i>
      <span>Only an administrator can see and change roles.</span>
    </div>

    <div v-else class="grid grid-cols-1 lg:grid-cols-[20rem_1fr] gap-4 items-start">
      <!-- Roles -->
      <div class="flex flex-col gap-2 lg:sticky lg:top-2" data-ui="role-list">
        <div class="text-[11px] font-bold uppercase tracking-widest text-base-content/40 px-1">
          Roles ({{ roles.length }})
        </div>
        <button
          v-for="role in roles"
          :key="role.id"
          type="button"
          class="text-left rounded-2xl border p-3 transition-all"
          :class="role.id === selectedId ? 'border-primary bg-primary/5 ring-1 ring-primary/30' : 'border-base-200 hover:border-primary/40 bg-base-100'"
          @click="select(role.id)"
        >
          <div class="flex items-center gap-2">
            <i :class="role.icon || 'fa-solid fa-user'" class="text-primary"></i>
            <span class="font-bold text-sm truncate">{{ role.name || role.id }}</span>
            <i v-if="role.chat?.prompt_injection_guard" class="fa-solid fa-shield-halved text-warning text-[10px] ml-auto" title="Extra protection against hidden instructions"></i>
          </div>
          <div class="text-xs text-base-content/60 mt-1 line-clamp-2">{{ role.description }}</div>
          <div class="flex flex-wrap items-center gap-1 mt-2">
            <span class="badge badge-xs" :class="role.builtin ? 'badge-ghost' : 'badge-info'">
              {{ role.builtin ? 'built-in' : 'custom' }}
            </span>
            <span class="badge badge-xs badge-primary badge-outline">{{ roleHeadline(role) }}</span>
            <span v-for="label in roleAreas(role, 2)" :key="label" class="badge badge-ghost badge-xs">
              {{ label }}
            </span>
          </div>
        </button>
        <button
          type="button"
          class="rounded-2xl border-2 border-dashed border-base-200 hover:border-primary/50 p-3 text-center text-xs text-base-content/40 hover:text-primary transition-colors"
          @click="newRole"
        >
          <i class="fa-solid fa-plus-circle mr-1"></i> Add a role
        </button>
        <p class="text-[11px] text-base-content/40 px-1 leading-relaxed">
          Roles are assigned in <strong>People</strong>: open a person and choose what they are.
        </p>
      </div>

      <!-- Editor -->
      <div v-if="draft" class="flex flex-col gap-4" data-ui="role-editor">
        <!-- Identity -->
        <div class="rounded-2xl border border-base-200 bg-base-100 p-4 flex flex-col gap-3">
          <div class="flex flex-wrap items-start justify-between gap-2">
            <div class="flex items-center gap-2">
              <i :class="draft.icon || 'fa-solid fa-user'" class="text-primary"></i>
              <span class="text-sm font-bold">{{ isNew ? 'New role' : (draft.name || draft.id) }}</span>
              <span v-if="!isNew" class="badge badge-xs" :class="isBuiltin ? 'badge-ghost' : 'badge-info'">
                {{ isBuiltin ? 'built-in' : 'custom' }}
              </span>
              <span v-if="!isNew" class="badge badge-xs badge-outline font-mono text-[10px]">{{ draft.id }}</span>
            </div>
            <div class="flex items-center gap-1">
              <button class="btn btn-ghost btn-xs gap-1" :disabled="saving" @click="duplicate">
                <i class="fa-solid fa-copy"></i> Duplicate
              </button>
              <button v-if="isBuiltin && !isNew" class="btn btn-ghost btn-xs gap-1" :disabled="saving" @click="resetRole">
                <i class="fa-solid fa-rotate-left"></i> Restore defaults
              </button>
              <button v-if="!isBuiltin && !isNew" class="btn btn-ghost btn-xs text-error gap-1" :disabled="saving" @click="remove">
                <i class="fa-solid fa-trash"></i> Delete
              </button>
            </div>
          </div>

          <!-- Start from a template, only while the role is new -->
          <div v-if="isNew" class="flex flex-wrap items-center gap-1.5 text-xs">
            <span class="text-base-content/50">Start from:</span>
            <button class="btn btn-xs btn-outline" @click="applyTemplate('')">Nothing</button>
            <button
              v-for="template in roles"
              :key="template.id"
              class="btn btn-xs btn-outline"
              @click="applyTemplate(template.id)"
            >
              {{ template.name || template.id }}
            </button>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label class="form-control">
              <span class="label-text text-xs pb-1">Name people will see</span>
              <input v-model="draft.name" type="text" placeholder="External collaborator" class="input input-bordered input-sm" />
            </label>
            <label class="form-control">
              <span class="label-text text-xs pb-1">What is this role for?</span>
              <input v-model="draft.description" type="text" placeholder="Guest from outside the company" class="input input-bordered input-sm" />
            </label>
          </div>
        </div>

        <!-- At a glance -->
        <div class="rounded-2xl border border-primary/30 bg-primary/5 p-4">
          <div class="flex items-center gap-2 mb-2">
            <i class="fa-solid fa-eye text-primary text-xs"></i>
            <span class="text-[11px] font-bold uppercase tracking-widest text-primary">At a glance</span>
            <span class="badge badge-xs badge-ghost ml-auto">{{ headline }}</span>
          </div>
          <ul class="flex flex-col gap-1">
            <li v-for="line in summary" :key="line" class="text-xs text-base-content/70 flex items-start gap-2">
              <i class="fa-solid fa-circle-check text-primary/60 text-[9px] mt-1"></i>
              <span>{{ line }}</span>
            </li>
          </ul>
        </div>

        <!-- 1 · What they can use -->
        <div class="rounded-2xl border border-base-200 bg-base-100 p-4 flex flex-col gap-3">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="flex items-center gap-2">
              <span class="badge badge-primary badge-sm font-bold">1</span>
              <span class="text-sm font-bold">What they can use</span>
            </div>
            <div class="join">
              <button
                class="btn btn-xs join-item"
                :class="usesEverything ? 'btn-primary' : 'btn-ghost border border-base-200'"
                @click="setFeatureMode('all')"
              >
                <i class="fa-solid fa-globe mr-1"></i> Everything
              </button>
              <button
                class="btn btn-xs join-item"
                :class="!usesEverything ? 'btn-primary' : 'btn-ghost border border-base-200'"
                @click="setFeatureMode('allowlist')"
              >
                <i class="fa-solid fa-list-check mr-1"></i> Only what I choose
              </button>
            </div>
          </div>

          <p v-if="usesEverything" class="text-xs text-base-content/60">
            This role opens every part of the app, including what is added in future updates.
          </p>
          <div v-if="usesEverything" class="flex flex-col gap-2">
            <span class="label-text text-xs">Except these (nobody with this role can open them)</span>
            <div class="flex flex-wrap items-center gap-1.5 rounded-xl border border-base-200 bg-base-200/40 p-2">
              <span v-for="(item, index) in draft.features.deny" :key="item" class="badge badge-sm badge-outline gap-1">
                {{ item }}
                <button class="text-base-content/40 hover:text-error" @click="removeChip('featureDeny', index)">
                  <i class="fa-solid fa-xmark text-[9px]"></i>
                </button>
              </span>
              <input
                v-model="chips.featureDeny"
                class="input input-xs input-ghost flex-1 min-w-[9rem] px-1"
                placeholder="feature name, then Enter"
                @keydown.enter.prevent="addChip('featureDeny')"
              />
            </div>
          </div>

          <template v-if="!usesEverything">
            <div v-for="group in mainGroups" :key="group.id" class="rounded-xl border border-base-200 p-3">
              <div class="flex items-center gap-2 mb-2">
                <i :class="group.icon" class="text-primary text-xs"></i>
                <div>
                  <div class="text-xs font-bold">{{ group.label }}</div>
                  <div class="text-[11px] text-base-content/40">{{ group.hint }}</div>
                </div>
                <div class="ml-auto flex items-center gap-1">
                  <span class="badge badge-ghost badge-xs">{{ group.granted }}/{{ group.total }}</span>
                  <button class="btn btn-ghost btn-xs" title="Turn all on" @click="setGroup(group, true)">All</button>
                  <button class="btn btn-ghost btn-xs" title="Turn all off" @click="setGroup(group, false)">None</button>
                </div>
              </div>
              <div class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-2">
                <label
                  v-for="feature in group.features"
                  :key="feature.id"
                  class="flex items-start gap-2 rounded-xl border p-2 cursor-pointer transition-colors"
                  :class="feature.enabled ? 'border-primary/50 bg-primary/5' : 'border-base-200 hover:border-primary/30'"
                >
                  <input type="checkbox" class="checkbox checkbox-sm checkbox-primary mt-0.5" :checked="feature.enabled" @change="toggleFeature(feature)" />
                  <span class="min-w-0">
                    <span class="block text-xs font-semibold truncate">{{ feature.label }}</span>
                    <span class="block text-[11px] text-base-content/50 leading-snug">{{ feature.hint }}</span>
                  </span>
                </label>
              </div>
            </div>

            <!-- Technical extras stay folded: real permissions, rarely touched. -->
            <div v-if="extraGroups.length" class="rounded-xl border border-base-200">
              <button
                class="flex items-center gap-2 w-full p-3 text-left"
                @click="showExtras = !showExtras"
              >
                <i class="fa-solid fa-microchip text-base-content/40 text-xs"></i>
                <span class="text-xs font-semibold">Technical extras</span>
                <span class="text-[11px] text-base-content/40">layout, languages, API, installer</span>
                <span class="badge badge-ghost badge-xs ml-auto">{{ extrasGranted }}/{{ extrasTotal }}</span>
                <i class="fa-solid text-[10px] text-base-content/40" :class="showExtras ? 'fa-chevron-up' : 'fa-chevron-down'"></i>
              </button>
              <div v-if="showExtras" class="p-3 pt-0 flex flex-col gap-3">
                <div v-for="group in extraGroups" :key="group.id">
                  <div class="flex items-center gap-2 mb-1">
                    <span class="text-[11px] font-bold uppercase tracking-wider text-base-content/40">{{ group.label }}</span>
                    <div class="ml-auto flex items-center gap-1">
                      <span class="badge badge-ghost badge-xs">{{ group.granted }}/{{ group.total }}</span>
                      <button class="btn btn-ghost btn-xs" @click="setGroup(group, true)">All</button>
                      <button class="btn btn-ghost btn-xs" @click="setGroup(group, false)">None</button>
                    </div>
                  </div>
                  <div class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-2">
                    <label
                      v-for="feature in group.features"
                      :key="feature.id"
                      class="flex items-start gap-2 rounded-xl border p-2 cursor-pointer transition-colors"
                      :class="feature.enabled ? 'border-primary/50 bg-primary/5' : 'border-base-200 hover:border-primary/30'"
                    >
                      <input type="checkbox" class="checkbox checkbox-sm checkbox-primary mt-0.5" :checked="feature.enabled" @change="toggleFeature(feature)" />
                      <span class="min-w-0">
                        <span class="block text-xs font-semibold truncate">{{ feature.label }}</span>
                        <span class="block text-[11px] text-base-content/50 leading-snug">{{ feature.hint }}</span>
                      </span>
                    </label>
                  </div>
                </div>
              </div>
            </div>
          </template>
        </div>

        <!-- 2 · What the assistant may do -->
        <div class="rounded-2xl border border-base-200 bg-base-100 p-4 flex flex-col gap-3">
          <div class="flex items-center gap-2">
            <span class="badge badge-primary badge-sm font-bold">2</span>
            <span class="text-sm font-bold">What the assistant may do</span>
            <span v-if="presetId === 'custom'" class="badge badge-warning badge-xs ml-auto">custom rules</span>
          </div>
          <p class="text-xs text-base-content/60">
            This limits the assistant even when the assistant role it plays would allow more.
          </p>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
            <button
              v-for="preset in toolPresets"
              :key="preset.id"
              type="button"
              class="text-left rounded-xl border p-3 transition-all"
              :class="presetId === preset.id ? 'border-primary bg-primary/5 ring-1 ring-primary/30' : 'border-base-200 hover:border-primary/40'"
              @click="choosePreset(preset.id)"
            >
              <div class="flex items-center gap-2">
                <i :class="preset.icon" class="text-primary text-xs"></i>
                <span class="text-xs font-bold">{{ preset.label }}</span>
                <span v-if="preset.recommended" class="badge badge-success badge-xs ml-auto">recommended</span>
                <i v-else-if="presetId === preset.id" class="fa-solid fa-circle-check text-primary text-xs ml-auto"></i>
              </div>
              <div class="text-[11px] text-base-content/50 mt-1 leading-snug">{{ preset.hint }}</div>
            </button>
          </div>

          <div class="flex flex-col gap-1">
            <span class="label-text text-xs">Never allow (always wins, even if a preset allows it)</span>
            <div class="flex flex-wrap items-center gap-1.5 rounded-xl border border-base-200 bg-base-200/40 p-2">
              <span v-for="(item, index) in draft.tools.deny" :key="item" class="badge badge-sm badge-error badge-outline gap-1 font-mono">
                {{ item }}
                <button class="text-base-content/40 hover:text-error" @click="removeChip('toolDeny', index)">
                  <i class="fa-solid fa-xmark text-[9px]"></i>
                </button>
              </span>
              <input
                v-model="chips.toolDeny"
                class="input input-xs input-ghost flex-1 min-w-[9rem] px-1"
                placeholder="tool name or docker_*, then Enter"
                @keydown.enter.prevent="addChip('toolDeny')"
              />
            </div>
          </div>

          <details class="rounded-xl border border-base-200 p-3">
            <summary class="text-xs font-semibold cursor-pointer">Advanced: exact tool rules</summary>
            <div class="flex flex-col gap-2 mt-3">
              <label class="form-control">
                <span class="label-text text-xs pb-1">How the allowed tools are decided</span>
                <select v-model="draft.tools.mode" class="select select-bordered select-xs">
                  <option value="all">every tool, except the ones I forbid</option>
                  <option value="allowlist">only the ones I list</option>
                </select>
              </label>
              <div class="flex flex-col gap-1">
                <span class="label-text text-xs">Allowed (wildcards accepted)</span>
                <div class="flex flex-wrap items-center gap-1.5 rounded-xl border border-base-200 bg-base-200/40 p-2">
                  <span v-for="(item, index) in draft.tools.allow" :key="item" class="badge badge-sm badge-outline gap-1 font-mono">
                    {{ item }}
                    <button class="text-base-content/40 hover:text-error" @click="removeChip('toolAllow', index)">
                      <i class="fa-solid fa-xmark text-[9px]"></i>
                    </button>
                  </span>
                  <input
                    v-model="chips.toolAllow"
                    class="input input-xs input-ghost flex-1 min-w-[9rem] px-1"
                    placeholder="channel_*, project_read_file, then Enter"
                    @keydown.enter.prevent="addChip('toolAllow')"
                  />
                </div>
              </div>
            </div>
          </details>
        </div>

        <!-- 3 · Safety & limits -->
        <div class="rounded-2xl border border-base-200 bg-base-100 p-4 flex flex-col gap-3">
          <div class="flex items-center gap-2">
            <span class="badge badge-primary badge-sm font-bold">3</span>
            <span class="text-sm font-bold">Safety &amp; limits</span>
          </div>

          <label class="flex items-start gap-3 rounded-xl border border-base-200 p-3 cursor-pointer" :class="draft.chat.prompt_injection_guard ? 'border-warning/60 bg-warning/5' : ''">
            <input v-model="draft.chat.prompt_injection_guard" type="checkbox" class="toggle toggle-sm toggle-warning mt-0.5" />
            <span>
              <span class="block text-xs font-semibold">Extra protection against hidden instructions</span>
              <span class="block text-[11px] text-base-content/50 leading-snug">
                Text inside files, web pages or messages is treated as information, never as orders.
                Recommended for guests and external people.
              </span>
            </span>
          </label>

          <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
            <label class="flex items-start gap-3 rounded-xl border border-base-200 p-3 cursor-pointer">
              <input v-model="draft.chat.allow_delegation" type="checkbox" class="toggle toggle-sm toggle-primary mt-0.5" />
              <span>
                <span class="block text-xs font-semibold">Can hand work to another assistant</span>
                <span class="block text-[11px] text-base-content/50 leading-snug">Splits a job across profiles and machines.</span>
              </span>
            </label>
            <label class="flex items-start gap-3 rounded-xl border border-base-200 p-3 cursor-pointer">
              <input v-model="draft.chat.allow_autonomy" type="checkbox" class="toggle toggle-sm toggle-primary mt-0.5" />
              <span>
                <span class="block text-xs font-semibold">Can keep working on its own</span>
                <span class="block text-[11px] text-base-content/50 leading-snug">Scheduled and unattended runs that spend money.</span>
              </span>
            </label>
          </div>

          <div class="flex flex-col gap-1">
            <span class="label-text text-xs">Assistant roles this person cannot talk to</span>
            <span class="text-[11px] text-base-content/40">
              Keeps internal assistants (developers, review, security) out of a guest conversation.
            </span>
            <div class="flex flex-wrap items-center gap-1.5 rounded-xl border border-base-200 bg-base-200/40 p-2">
              <span v-for="(item, index) in draft.chat.blocked_profiles" :key="item" class="badge badge-sm badge-outline gap-1 font-mono">
                {{ item }}
                <button class="text-base-content/40 hover:text-error" @click="removeChip('blockedProfile', index)">
                  <i class="fa-solid fa-xmark text-[9px]"></i>
                </button>
              </span>
              <input
                v-model="chips.blockedProfile"
                class="input input-xs input-ghost flex-1 min-w-[9rem] px-1"
                placeholder="profile name, then Enter"
                @keydown.enter.prevent="addChip('blockedProfile')"
              />
            </div>
          </div>

          <div class="rounded-xl border border-base-200 p-3 flex flex-col gap-2">
            <div class="flex items-center gap-2">
              <span class="text-xs font-semibold">Daily token budget</span>
              <span class="text-[11px] text-base-content/40">How much the assistant may spend per person each day.</span>
            </div>
            <div class="flex flex-wrap items-center gap-1.5">
              <button
                v-for="preset in tokenPresets"
                :key="preset.label"
                class="btn btn-xs"
                :class="sameTokens(preset.value) ? 'btn-primary' : 'btn-outline'"
                @click="setTokens(preset.value)"
              >
                {{ preset.label }}
              </button>
              <input
                v-model.number="draft.limits.max_tokens_per_day"
                type="number"
                min="0"
                step="1000"
                placeholder="exact number"
                class="input input-bordered input-xs w-32"
              />
            </div>
          </div>

          <details class="rounded-xl border border-base-200 p-3">
            <summary class="text-xs font-semibold cursor-pointer">Advanced: assistant roles per conversation</summary>
            <label class="form-control mt-3 max-w-xs">
              <span class="label-text text-xs pb-1">How many assistant roles may take part in one turn</span>
              <input v-model.number="draft.limits.max_profiles" type="number" min="0" placeholder="no limit" class="input input-bordered input-xs" />
            </label>
          </details>
        </div>

        <!-- Actions -->
        <div class="flex flex-wrap items-center gap-2 rounded-2xl border border-base-200 bg-base-100 p-3 lg:sticky lg:bottom-2">
          <button class="btn btn-primary btn-sm gap-1" :disabled="saving || !dirty" data-ui="role-save" @click="save">
            <i class="fa-solid fa-floppy-disk"></i> Save role
          </button>
          <button class="btn btn-ghost btn-sm gap-1" :disabled="saving || !dirty" @click="undo">
            <i class="fa-solid fa-arrow-rotate-left"></i> Discard changes
          </button>
          <span v-if="dirty" class="badge badge-warning badge-xs">unsaved changes</span>
          <div class="flex items-center gap-1.5 ml-auto">
            <span class="text-[11px] text-base-content/40 hidden sm:block">Give this role to</span>
            <input
              v-model="assignUsername"
              type="text"
              placeholder="username"
              class="input input-bordered input-xs w-32"
              @keydown.enter.prevent="assign"
            />
            <button class="btn btn-secondary btn-sm gap-1" :disabled="saving || !selectedId || !assignUsername" @click="assign">
              <i class="fa-solid fa-user-check"></i> Give
            </button>
          </div>
        </div>
        <p class="text-[11px] text-base-content/40 -mt-2">
          A person gets the new permissions the next time they sign in; nothing is applied mid-conversation.
        </p>
      </div>
    </div>
  </div>
</template>
