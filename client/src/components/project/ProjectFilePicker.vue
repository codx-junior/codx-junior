<script setup>
</script>

<template>
  <!--
    Project file picker used by the project icon setting.

    The icon can be a URL or a file inside the project (`assets/logo.png`), and
    the file must be chosen, not typed. Folders are browsed with the project
    files API (one level per request) and only images are listed: any other
    file would not render as an icon.
  -->
  <modal :close="true" title="Choose the project icon" @close="cancel">
    <div class="flex flex-col gap-3">
      <p class="text-xs text-base-content/60">
        Images of <strong>{{ projectName }}</strong>. The chosen file is stored as a path inside the
        project, so the icon survives a change of the project folder.
      </p>

      <!-- Breadcrumb: project root → current folder -->
      <nav class="flex items-center gap-1 overflow-x-auto text-xs" aria-label="Folder path">
        <button type="button" class="btn btn-xs btn-ghost gap-1 flex-shrink-0" @click="goTo('')">
          <i class="fa-solid fa-folder-open text-[10px]"></i>
          <span class="max-w-32 truncate">{{ projectName }}</span>
        </button>
        <template v-for="(part, index) in breadcrumb" :key="`${part}-${index}`">
          <i class="fa-solid fa-chevron-right text-[9px] opacity-40 flex-shrink-0" aria-hidden="true"></i>
          <button type="button" class="btn btn-xs btn-ghost flex-shrink-0" @click="goTo(pathUntil(index))">
            {{ part }}
          </button>
        </template>
      </nav>

      <div v-if="error" class="text-xs text-error" data-ui="project-icon-picker-error">{{ error }}</div>

      <div
        v-else
        class="max-h-80 overflow-y-auto scrollbar-thin divide-y divide-base-200"
        data-ui="project-icon-picker-files"
      >
        <button
          type="button"
          class="flex w-full items-center gap-2 px-2 py-2 text-left text-xs hover:bg-base-200"
          @click="load(pathUntil(breadcrumb.length - 2))"
          v-if="breadcrumb.length"
        >
          <i class="fa-solid fa-arrow-turn-up w-4 text-center opacity-60"></i>
          <span>..</span>
        </button>

        <button
          v-for="folder in folders"
          :key="`folder-${folder.path}`"
          type="button"
          class="flex w-full items-center gap-2 px-2 py-2 text-left text-xs hover:bg-base-200"
          @click="load(folder.absolute)"
        >
          <i class="fa-solid fa-folder w-4 text-center text-warning"></i>
          <span class="truncate">{{ folder.name }}</span>
        </button>

        <button
          v-for="file in images"
          :key="`file-${file.path}`"
          type="button"
          class="flex w-full items-center gap-2 px-2 py-2 text-left text-xs hover:bg-base-200"
          :title="file.path"
          @click="choose(file)"
        >
          <img :src="file.url" :alt="file.name" class="h-6 w-6 rounded object-cover" />
          <span class="truncate">{{ file.name }}</span>
        </button>

        <p v-if="loading" class="px-2 py-3 text-xs opacity-60">Loading…</p>
        <p v-else-if="!folders.length && !images.length" class="px-2 py-3 text-xs opacity-60">
          No images in this folder.
        </p>
      </div>
    </div>
  </modal>
</template>

<script>
import { projectIconFileUrl } from '@/utils/projectIcon'

/** Extensions a browser renders inside an `<img>` tag. */
const IMAGE_EXTENSIONS = ['.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp', '.svg', '.ico', '.avif']

export default {
  name: 'ProjectFilePicker',
  emits: ['select', 'close'],
  props: {
    /** Extensions offered by the picker (lowercase, with the dot). */
    accept: {
      type: Array,
      default: () => IMAGE_EXTENSIONS
    }
  },
  data() {
    return {
      // Project-relative folder being listed ('' = project root)
      currentPath: '',
      entries: [],
      loading: false,
      error: null
    }
  },
  computed: {
    // `$project.$api` is the convention used by the file explorer; the store
    // API is the fallback when the project of the current view is not resolved.
    api() {
      return this.$project?.$api || this.$storex?.api || null
    },
    project() {
      return this.$project || this.$storex?.projects?.activeProject || {}
    },
    projectName() {
      return this.project?.project_name || 'project'
    },
    basePath() {
      return String(this.project?.abs_project_path || '').replace(/\/+$/, '')
    },
    breadcrumb() {
      return this.currentPath ? this.currentPath.split('/').filter(Boolean) : []
    },
    folders() {
      return this.entries.filter(entry => entry.is_dir)
    },
    images() {
      return this.entries.filter(entry => !entry.is_dir)
    }
  },
  methods: {
    /** Project-relative path of the crumbs up to `index` (inclusive). */
    pathUntil(index) {
      if (index < 0) return ''
      return this.breadcrumb.slice(0, index + 1).join('/')
    },
    absolutePath(relativePath) {
      return relativePath ? `${this.basePath}/${relativePath}` : this.basePath
    },
    /** Absolute path → project-relative (the stored form of the icon). */
    relativePath(absolutePath) {
      const absolute = String(absolutePath || '').replace(/\/+$/, '')
      if (this.basePath && absolute.startsWith(this.basePath)) {
        return absolute.slice(this.basePath.length).replace(/^\//, '')
      }
      return absolute
    },
    async load(relativePath) {
      const target = this.absolutePath(relativePath)
      if (!this.api?.files?.list || !target) {
        this.error = 'File API not available for this project'
        this.entries = []
        return
      }
      this.loading = true
      this.error = null
      try {
        const response = await this.api.files.list(target)
        this.entries = (response?.files || [])
          .map((entry) => {
            const absolute = String(entry?.file_path || '').replace(/\/+$/, '')
            const path = this.relativePath(absolute)
            return {
              name: entry?.name || path,
              path,
              absolute,
              is_dir: Boolean(entry?.is_dir)
            }
          })
          .filter(entry => entry.path)
          .map(entry => ({
            ...entry,
            url: entry.is_dir ? '' : projectIconFileUrl(this.project, entry.absolute)
          }))
          .filter(entry => entry.is_dir || this.accepts(entry.name))
          .sort((a, b) => String(a.name).localeCompare(String(b.name)))
        this.currentPath = relativePath
      } catch (ex) {
        console.error('[ProjectFilePicker] Error listing the project files:', ex)
        this.error = ex?.message || 'Could not list the project files'
        this.entries = []
      } finally {
        this.loading = false
      }
    },
    accepts(fileName) {
      const name = String(fileName || '').toLowerCase()
      return this.accept.some(extension => name.endsWith(extension))
    },
    goTo(relativePath) {
      this.load(relativePath || '')
    },
    choose(file) {
      // The relative path is what gets stored: the icon keeps working when the
      // project is moved or mounted under another folder.
      this.$emit('select', file.path)
      this.$emit('close')
    },
    cancel() {
      this.$emit('close')
    },
    handleWindowKeydown(event) {
      if (event.key === 'Escape') this.cancel()
    }
  },
  mounted() {
    window.addEventListener('keydown', this.handleWindowKeydown)
    this.load('')
  },
  beforeUnmount() {
    window.removeEventListener('keydown', this.handleWindowKeydown)
  }
}
</script>
