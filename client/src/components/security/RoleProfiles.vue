<script>
/**
 * Advanced user role management.
 *
 * A role is the *profile* of an account: the product surfaces it may use, the
 * agent tools the assistant may call for it, the profiles it may talk to and
 * its limits. The catalogue and the enforcement live in the API
 * (`codx/junior/security/user_roles.py`), so this screen only edits the
 * document the backend already applies — it never re-implements a rule.
 *
 * The component is self-contained: it loads `GET /api/user-roles` (admin only)
 * and is mounted from the security section without requiring a prop.
 */
import { userRolesModule } from '@/api/modules/userRoles'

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
    allow_autonomy: true,
  },
  limits: { max_tokens_per_day: null, max_profiles: null },
})

export default {
  name: 'RoleProfiles',
  data() {
    return {
      loading: false,
      saving: false,
      error: '',
      notice: '',
      catalog: { roles: [], features: [], builtin_ids: [], active_features: [] },
      selectedId: '',
      draft: emptyRole(),
      allowTools: '',
      denyTools: '',
      blockedProfiles: '',
      assignUsername: '',
    }
  },
  computed: {
    roles() {
      return this.catalog.roles || []
    },
    selected() {
      return this.roles.find((role) => role.id === this.selectedId) || null
    },
    isBuiltin() {
      return (this.catalog.builtin_ids || []).includes(this.draft.id)
    },
    featureAreas() {
      return this.catalog.features || []
    },
    grantedFeatures() {
      return this.draft.features?.allow || []
    },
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
        if (!this.selectedId || !this.roles.some((role) => role.id === wanted)) {
          this.select(this.roles[0]?.id || '')
        } else {
          this.select(wanted)
        }
      } catch (ex) {
        this.error = this.messageOf(ex)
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
    select(roleId) {
      const role = this.roles.find((item) => item.id === roleId)
      if (!role) return
      this.selectedId = roleId
      this.draft = JSON.parse(JSON.stringify(role))
      this.allowTools = (this.draft.tools?.allow || []).join(', ')
      this.denyTools = (this.draft.tools?.deny || []).join(', ')
      this.blockedProfiles = (this.draft.chat?.blocked_profiles || []).join(', ')
      this.notice = ''
      this.error = ''
    },
    newRole() {
      this.selectedId = ''
      this.draft = emptyRole()
      this.allowTools = ''
      this.denyTools = ''
      this.blockedProfiles = ''
      this.notice = 'New role: give it an id and what it may use.'
      this.error = ''
    },
    toggleFeature(featureId) {
      const allow = this.draft.features.allow || []
      const index = allow.indexOf(featureId)
      if (index >= 0) allow.splice(index, 1)
      else allow.push(featureId)
      this.draft.features.allow = allow
    },
    hasFeature(featureId) {
      return this.grantedFeatures.includes(featureId)
    },
    parseList(value) {
      return String(value || '')
        .split(',')
        .map((item) => item.trim().toLowerCase())
        .filter((item) => item.length > 0)
    },
    numberOrNull(value) {
      if (value === '' || value === null || value === undefined) return null
      const parsed = Number(value)
      return Number.isFinite(parsed) ? parsed : null
    },
    payload() {
      const draft = JSON.parse(JSON.stringify(this.draft))
      draft.tools.allow = this.parseList(this.allowTools)
      draft.tools.deny = this.parseList(this.denyTools)
      draft.chat.blocked_profiles = this.parseList(this.blockedProfiles)
      draft.limits.max_tokens_per_day = this.numberOrNull(draft.limits.max_tokens_per_day)
      draft.limits.max_profiles = this.numberOrNull(draft.limits.max_profiles)
      delete draft.builtin
      return draft
    },
    async save() {
      this.saving = true
      this.error = ''
      this.notice = ''
      try {
        const body = this.payload()
        const saved = this.selectedId
          ? await this.rolesApi.update(this.selectedId, body)
          : await this.rolesApi.create(body)
        this.notice = `Role '${saved.name || saved.id}' saved. The API applies it on the next request.`
        this.selectedId = saved.id
        await this.load()
        this.select(saved.id)
      } catch (ex) {
        this.error = this.messageOf(ex)
      } finally {
        this.saving = false
      }
    },
    async reset() {
      if (!this.isBuiltin) return
      this.saving = true
      this.error = ''
      try {
        await this.rolesApi.reset(this.selectedId)
        await this.load()
        this.select(this.selectedId)
        this.notice = 'Built-in role restored to its shipped definition.'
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
        this.notice = `'${result.username}' now carries the role '${result.role}'.`
        this.assignUsername = ''
      } catch (ex) {
        this.error = this.messageOf(ex)
      } finally {
        this.saving = false
      }
    },
  },
}
</script>

<template>
  <div class="card bg-base-100 border border-base-100">
    <div class="card-body p-4 gap-3">
      <div class="flex items-center justify-between">
        <div class="flex items-center gap-3">
          <div class="bg-primary/20 rounded-xl p-2.5">
            <i class="fa-solid fa-user-shield text-primary"></i>
          </div>
          <div>
            <h2 class="text-base font-bold">Role profiles</h2>
            <p class="text-xs text-base-content/50">
              Feature access, tool restrictions, chat security and limits of every role
            </p>
          </div>
        </div>
        <div class="flex items-center gap-2">
          <button class="btn btn-ghost btn-sm gap-1" :disabled="loading" @click="load">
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

      <div class="grid grid-cols-1 lg:grid-cols-3 gap-3">
        <!-- Catalogue -->
        <div class="flex flex-col gap-2">
          <div
            v-for="role in roles"
            :key="role.id"
            class="rounded-xl border p-3 cursor-pointer transition-all"
            :class="role.id === selectedId ? 'border-primary bg-primary/5' : 'border-base-200 hover:border-primary/40'"
            @click="select(role.id)"
          >
            <div class="flex items-center gap-2">
              <i :class="role.icon || 'fa-solid fa-user'" class="text-primary"></i>
              <span class="font-bold text-sm">{{ role.name || role.id }}</span>
              <span v-if="role.builtin" class="badge badge-ghost badge-xs ml-auto">built-in</span>
              <span v-else class="badge badge-info badge-xs ml-auto">custom</span>
            </div>
            <div class="text-[11px] font-mono text-base-content/50 mt-0.5">{{ role.id }}</div>
            <div class="text-xs text-base-content/60 mt-1 line-clamp-2">{{ role.description }}</div>
            <div class="flex items-center gap-2 mt-2 text-[11px] text-base-content/50">
              <span class="flex items-center gap-1">
                <i class="fa-solid fa-layer-group"></i>
                {{ role.features.mode === 'all' ? 'all' : (role.features.allow || []).length }}
              </span>
              <span class="flex items-center gap-1">
                <i class="fa-solid fa-screwdriver-wrench"></i>
                {{ role.tools.mode === 'all' ? 'all' : (role.tools.allow || []).length }}
              </span>
              <span v-if="role.chat.prompt_injection_guard" class="badge badge-warning badge-xs">
                <i class="fa-solid fa-shield-halved mr-1"></i>guarded
              </span>
            </div>
          </div>
        </div>

        <!-- Editor -->
        <div class="lg:col-span-2 flex flex-col gap-3">
          <div class="grid grid-cols-2 gap-2">
            <div class="form-control">
              <label class="label py-1"><span class="label-text text-xs">Role id</span></label>
              <input
                v-model="draft.id"
                :disabled="!!selectedId"
                type="text"
                placeholder="external_collaborator"
                class="input input-bordered input-sm font-mono"
              />
            </div>
            <div class="form-control">
              <label class="label py-1"><span class="label-text text-xs">Name</span></label>
              <input v-model="draft.name" type="text" placeholder="External collaborator" class="input input-bordered input-sm" />
            </div>
          </div>

          <div class="form-control">
            <label class="label py-1"><span class="label-text text-xs">Description</span></label>
            <input v-model="draft.description" type="text" class="input input-bordered input-sm" />
          </div>

          <!-- Features -->
          <div class="rounded-xl border border-base-200 p-3">
            <div class="flex items-center justify-between mb-2">
              <span class="text-xs font-bold uppercase tracking-widest text-base-content/60">
                <i class="fa-solid fa-layer-group mr-1"></i> Feature access
              </span>
              <select v-model="draft.features.mode" class="select select-bordered select-xs">
                <option value="all">every feature</option>
                <option value="allowlist">only the selected ones</option>
              </select>
            </div>
            <div v-for="area in featureAreas" :key="area.area" class="mb-2">
              <div class="text-[11px] uppercase text-base-content/40 mb-1">{{ area.area }}</div>
              <div class="flex flex-wrap gap-1">
                <label
                  v-for="feature in area.features"
                  :key="feature.id"
                  class="badge badge-sm cursor-pointer gap-1"
                  :class="hasFeature(feature.id) ? 'badge-primary' : 'badge-ghost'"
                >
                  <input
                    type="checkbox"
                    class="hidden"
                    :checked="hasFeature(feature.id)"
                    @change="toggleFeature(feature.id)"
                  />
                  {{ feature.name }}
                </label>
              </div>
            </div>
          </div>

          <!-- Tools -->
          <div class="rounded-xl border border-base-200 p-3 flex flex-col gap-2">
            <div class="flex items-center justify-between">
              <span class="text-xs font-bold uppercase tracking-widest text-base-content/60">
                <i class="fa-solid fa-screwdriver-wrench mr-1"></i> Agent tools
              </span>
              <select v-model="draft.tools.mode" class="select select-bordered select-xs">
                <option value="all">every tool except the denied ones</option>
                <option value="allowlist">only the allowed ones</option>
              </select>
            </div>
            <div class="form-control">
              <label class="label py-1">
                <span class="label-text text-xs">Allowed (wildcards, comma separated)</span>
              </label>
              <textarea v-model="allowTools" rows="2" class="textarea textarea-bordered textarea-xs font-mono" placeholder="channel_*, project_read_file"></textarea>
            </div>
            <div class="form-control">
              <label class="label py-1">
                <span class="label-text text-xs">Denied (always wins)</span>
              </label>
              <textarea v-model="denyTools" rows="2" class="textarea textarea-bordered textarea-xs font-mono" placeholder="docker_*, run_command"></textarea>
            </div>
          </div>

          <!-- Chat security -->
          <div class="rounded-xl border border-base-200 p-3 flex flex-col gap-2">
            <span class="text-xs font-bold uppercase tracking-widest text-base-content/60">
              <i class="fa-solid fa-user-lock mr-1"></i> Chat security
            </span>
            <label class="label cursor-pointer justify-start gap-2 py-0">
              <input v-model="draft.chat.prompt_injection_guard" type="checkbox" class="checkbox checkbox-xs checkbox-warning" />
              <span class="label-text text-xs">Harden the prompt against prompt injection (untrusted content is data)</span>
            </label>
            <label class="label cursor-pointer justify-start gap-2 py-0">
              <input v-model="draft.chat.allow_delegation" type="checkbox" class="checkbox checkbox-xs" />
              <span class="label-text text-xs">May delegate work to another agent (delegate, orchestrator)</span>
            </label>
            <label class="label cursor-pointer justify-start gap-2 py-0">
              <input v-model="draft.chat.allow_autonomy" type="checkbox" class="checkbox checkbox-xs" />
              <span class="label-text text-xs">May start unattended work (autonomy, scheduling)</span>
            </label>
            <div class="form-control">
              <label class="label py-1">
                <span class="label-text text-xs">Blocked profiles (comma separated)</span>
              </label>
              <textarea v-model="blockedProfiles" rows="2" class="textarea textarea-bordered textarea-xs font-mono" placeholder="software_developer, ciso"></textarea>
            </div>
          </div>

          <!-- Limits -->
          <div class="rounded-xl border border-base-200 p-3 grid grid-cols-2 gap-2">
            <div class="form-control">
              <label class="label py-1">
                <span class="label-text text-xs">Max tokens per day (empty = unlimited)</span>
              </label>
              <input v-model="draft.limits.max_tokens_per_day" type="number" min="0" class="input input-bordered input-sm" />
            </div>
            <div class="form-control">
              <label class="label py-1">
                <span class="label-text text-xs">Max profiles per turn</span>
              </label>
              <input v-model="draft.limits.max_profiles" type="number" min="0" class="input input-bordered input-sm" />
            </div>
          </div>

          <!-- Actions -->
          <div class="flex items-center gap-2 flex-wrap">
            <button class="btn btn-primary btn-sm gap-1" :disabled="saving" @click="save">
              <i class="fa-solid fa-floppy-disk"></i> Save role
            </button>
            <button v-if="isBuiltin && selectedId" class="btn btn-ghost btn-sm gap-1" :disabled="saving" @click="reset">
              <i class="fa-solid fa-rotate-left"></i> Reset to shipped
            </button>
            <button v-if="selectedId && !isBuiltin" class="btn btn-error btn-sm btn-outline gap-1" :disabled="saving" @click="remove">
              <i class="fa-solid fa-trash"></i> Delete
            </button>
            <div class="flex items-center gap-1 ml-auto">
              <input v-model="assignUsername" type="text" placeholder="username" class="input input-bordered input-xs w-32" />
              <button class="btn btn-secondary btn-sm gap-1" :disabled="saving || !selectedId || !assignUsername" @click="assign">
                <i class="fa-solid fa-user-check"></i> Assign
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
