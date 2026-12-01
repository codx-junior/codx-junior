<template>
  <div class="w-full flex flex-col gap-4">
    <div v-if="error" class="alert alert-error py-2 text-xs">
      <i class="fa-solid fa-triangle-exclamation"></i>
      <span>{{ error }}</span>
    </div>

    <div class="alert py-2 text-[11px] bg-base-200 border-base-content/10">
      <i class="fa-solid fa-circle-info text-info"></i>
      <span>
        A preset decides which <strong>functions, links and views</strong> this
        installation exposes. The image is the same for every preset; only the
        surface changes. The selection is stored in Global Settings, so it
        survives a restart, is versioned and is exported with the rest of the
        settings.
      </span>
    </div>

    <div class="flex flex-wrap items-center gap-2 text-xs">
      <span class="badge badge-primary badge-sm">{{ currentLabel }}</span>
      <span class="badge badge-ghost badge-sm">
        source: {{ catalog.source || 'install' }}
      </span>
      <span class="badge badge-ghost badge-sm">
        {{ activeCount }} of {{ totalCount }} features
      </span>
      <span class="text-base-content/50">
        v{{ catalog.version || '?' }} · manifest {{ shortHash || '?' }} ·
        installer: {{ catalog.install_profile || '?' }}
      </span>
      <button class="btn btn-xs btn-ghost gap-1 ml-auto" :disabled="loading" @click="load">
        <i class="fa-solid fa-arrow-rotate-right" :class="loading ? 'animate-spin' : ''"></i>
        Reload
      </button>
    </div>

    <!-- Presets -->
    <div class="grid grid-cols-1 @lg:grid-cols-2 gap-2">
      <div
        v-for="preset in presets"
        :key="preset.id"
        class="rounded-lg border p-3 flex flex-col gap-2"
        :class="preset.selected ? 'border-primary bg-primary/5' : 'border-base-content/10'"
      >
        <div class="flex items-start gap-2">
          <div class="flex-1 min-w-0">
            <div class="flex flex-wrap items-center gap-2">
              <span class="text-sm font-semibold truncate">{{ preset.name }}</span>
              <span class="badge badge-xs badge-ghost font-mono">{{ preset.id }}</span>
              <span v-if="preset.selected" class="badge badge-xs badge-primary">active</span>
            </div>
            <p class="text-[11px] text-base-content/60 mt-1">{{ preset.description }}</p>
          </div>
          <button
            class="btn btn-xs shrink-0"
            :class="preset.selected ? 'btn-disabled' : 'btn-primary'"
            :disabled="saving || preset.selected"
            @click="applyPreset(preset)"
          >
            <i class="fa-solid fa-check"></i>
            {{ preset.selected ? 'In use' : 'Apply' }}
          </button>
        </div>
        <div class="text-[10px] text-base-content/50">
          {{ preset.features }} feature{{ preset.features === 1 ? '' : 's' }}
          <span v-if="preset.requires_features">· pick them below</span>
        </div>
      </div>
    </div>

    <!-- Custom selection -->
    <div class="rounded-lg border border-base-content/10 p-3 flex flex-col gap-3">
      <div class="flex flex-wrap items-center gap-2">
        <h3 class="text-sm font-bold flex-1">Custom selection</h3>
        <span class="text-[11px] text-base-content/60">{{ draftFeatures.length }} selected</span>
        <button class="btn btn-xs btn-ghost" :disabled="saving" @click="selectActive">
          Use current
        </button>
        <button
          class="btn btn-xs btn-primary gap-1"
          :disabled="saving || !draftFeatures.length"
          @click="applyCustom"
        >
          <i class="fa-solid fa-floppy-disk" :class="saving ? 'animate-pulse' : ''"></i>
          Apply custom
        </button>
      </div>

      <div class="max-h-[28rem] overflow-y-auto flex flex-col gap-4 pr-1">
        <div v-for="group in areas" :key="group.area">
          <div class="text-xs font-semibold text-base-content/70 mb-1 sticky top-0 bg-base-100 py-1">
            {{ group.area }}
            <span class="text-[10px] font-normal text-base-content/40">
              {{ enabledInGroup(group) }}/{{ group.features.length }}
            </span>
          </div>
          <label
            v-for="feature in group.features"
            :key="feature.id"
            class="flex items-start gap-2 p-1.5 rounded hover:bg-base-200 cursor-pointer"
          >
            <input
              type="checkbox"
              class="checkbox checkbox-xs mt-0.5"
              :checked="draftFeatures.includes(feature.id)"
              @change="toggle(feature.id)"
            />
            <span class="min-w-0">
              <span class="text-xs font-medium">{{ feature.name }}</span>
              <span class="text-[10px] font-mono text-base-content/40 ml-1">{{ feature.id }}</span>
              <span
                v-if="!feature.shipped"
                class="badge badge-xs badge-warning ml-1"
                title="Not part of the release surface yet"
              >wip</span>
              <span class="block text-[10px] text-base-content/50">{{ feature.description }}</span>
            </span>
          </label>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
export default {
  data() {
    return {
      loading: false,
      saving: false,
      error: null,
      catalog: {
        version: '',
        profile: '',
        source: 'install',
        install_profile: '',
        active: [],
        presets: [],
        areas: [],
        manifest_hash: ''
      },
      draftFeatures: []
    }
  },
  computed: {
    presets() {
      return this.catalog.presets || []
    },
    areas() {
      return this.catalog.areas || []
    },
    activeCount() {
      return (this.catalog.active || []).length
    },
    totalCount() {
      return this.areas.reduce((total, group) => total + group.features.length, 0)
    },
    currentLabel() {
      const preset = this.presets.find((item) => item.selected)
      return preset ? preset.name : (this.catalog.profile || 'unknown')
    },
    shortHash() {
      return String(this.catalog.manifest_hash || '').slice(0, 8)
    }
  },
  created() {
    this.load()
  },
  methods: {
    api() {
      return this.$storex?.api?.features
    },
    async load() {
      const api = this.api()
      if (!api || this.loading) return
      this.loading = true
      this.error = null
      try {
        const data = await api.presets()
        // The connection layer resolves with the backend error envelope
        // (`{status_code, message}`) instead of throwing.
        if (data && data.status_code) {
          this.error = data.message || 'The preset catalog could not be loaded'
          return
        }
        this.applyCatalog(data)
      } catch (error) {
        this.error = error?.message || String(error)
      } finally {
        this.loading = false
      }
    },
    applyCatalog(payload) {
      if (!payload) return
      this.catalog = { ...this.catalog, ...payload }
      this.selectActive()
    },
    selectActive() {
      this.draftFeatures = [...(this.catalog.active || [])]
    },
    toggle(featureId) {
      if (this.draftFeatures.includes(featureId)) {
        this.draftFeatures = this.draftFeatures.filter((id) => id !== featureId)
      } else {
        this.draftFeatures = [...this.draftFeatures, featureId]
      }
    },
    enabledInGroup(group) {
      return (group.features || []).filter((feature) => this.draftFeatures.includes(feature.id)).length
    },
    applyPreset(preset) {
      if (this.saving || preset.selected) return
      if (preset.requires_features) {
        // "Custom" is applied from the checkbox list, not with an empty set.
        this.selectActive()
        return
      }
      this.commit({ profile: preset.id, features: [] })
    },
    applyCustom() {
      this.commit({ profile: 'custom', features: this.draftFeatures })
    },
    async commit(payload) {
      const api = this.api()
      if (!api || this.saving) return
      this.saving = true
      this.error = null
      try {
        const data = await api.savePreset(payload)
        if (data && data.status_code) {
          this.error = data.message || 'The preset could not be saved'
          return
        }
        this.applyCatalog(data)
        const preset = (data?.presets || []).find((item) => item.selected)
        this.$ui.addNotification({
          text: `Feature preset switched to ${preset ? preset.name : payload.profile}`,
          type: 'success'
        })
        // Re-resolve the shell so gated links and views react immediately.
        await this.$storex.features.ensureLoaded({ force: true })
      } catch (error) {
        this.error = error?.message || String(error)
      } finally {
        this.saving = false
      }
    }
  }
}
</script>
