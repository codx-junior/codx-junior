<script setup>
import moment from 'moment'
import ContextMenu from './ContextMenu.vue'
import CreateFileDialog from './CreateFileDialog.vue'
import MoveDialog from './MoveDialog.vue'
import FileSlideShow from './FileSlideShow.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
</script>

<template>
  <!-- `data-ui="file-explorer"` is the anchor frontend automation targets to
       reach this panel without knowing the route or the panel title. -->
  <div class="w-full h-full flex flex-col gap-2 p-2 overflow-hidden bg-base-300" data-ui="file-explorer">
    <!-- Toolbar: breadcrumb + actions -->
    <div class="flex items-center gap-2 min-w-0">
      <div class="breadcrumbs text-sm py-0 flex-1 min-w-0 overflow-x-auto">
        <ul>
          <li>
            <a class="gap-1" @click="goToRoot">
              <i class="fa-solid fa-house text-xs"></i>
              {{ projectName }}
            </a>
          </li>
          <li v-for="(part, ix) in breadcrumbParts" :key="ix">
            <a v-if="ix < breadcrumbParts.length - 1" @click="goToPart(ix)">
              {{ part }}
            </a>
            <span class="font-semibold" v-else>{{ part }}</span>
          </li>
        </ul>
      </div>

      <div class="input input-sm input-bordered flex items-center gap-2 flex-1 min-w-0">
        <!-- Search mode dropdown -->
        <div tabindex="0" class="btn btn-ghost btn-xs px-2 h-auto" 
          title="Select search mode"
          @click.stop="tooggleSearchMode()"  
        >
          <i :class="isContentSearch ? 'fa-solid fa-file-lines' : 'fa-solid fa-magnifying-glass'"></i>
        </div>
          
        <input
          type="text"
          v-model="filter"
          @keydown.enter="onEnterKey"
          :placeholder="isContentSearch ? 'Search content...' : 'Filter...'"
          class="grow bg-transparent outline-none text-sm"
        />

        <span class="cursor-pointer" @click="clearFilter" v-if="filter">
          <i class="fa-regular fa-circle-xmark"></i>
        </span>
      </div>

      <!-- Search scope toggle -->
      <button 
        class="btn btn-sm btn-ghost"
        :title="`${searchAllFiles ? 'Searching all files' : 'Searching only project files'}`"
        @click="toggleSearchScope"
      >
        <i :class="searchAllFiles ? 'fa-solid fa-asterisk text-warning' : 'fa-solid fa-code-branch text-info'"></i>
      </button>

      <!-- View mode toggle (list / icon grid / preview) -->
      <button
        class="btn btn-sm btn-ghost"
        :title="viewToggleTitle"
        :aria-label="viewToggleTitle"
        @click="toggleViewMode"
      >
        <i :class="viewToggleIcon"></i>
      </button>

      <!-- Slide show -->
      <button
        class="btn btn-sm btn-ghost"
        title="Slide show"
        aria-label="Slide show"
        @click="openSlideShow"
      >
        <i class="fa-solid fa-photo-film"></i>
      </button>

      <button class="btn btn-sm btn-ghost" title="Refresh" @click="refresh">
        <i class="fa-solid fa-arrows-rotate" :class="loading && 'animate-spin'"></i>
      </button>
    </div>

    <!-- Search mode and scope indicator -->
    <div class="text-xs opacity-70 px-2 flex items-center gap-2" v-if="filter">
      <i class="fa-solid fa-circle-info"></i>
      <span v-if="isContentSearch">Searching file contents</span>
      <span v-else>Searching filenames</span>
      <span class="mx-1">•</span>
      <span :class="searchAllFiles ? 'text-warning' : 'text-info'">
        {{ searchAllFiles ? 'All files' : 'Project files only' }}
      </span>
    </div>

    <!-- Error banner -->
    <div class="alert alert-error py-2" v-if="error">
      <i class="fa-solid fa-triangle-exclamation"></i>
      <span class="text-sm">{{ error }}</span>
    </div>

    <!-- Upload progress -->
    <div class="alert alert-info py-2" v-if="isUploading">
      <i class="fa-solid fa-arrow-up-from-bracket animate-bounce"></i>
      <div class="flex-1">
        <div class="text-sm font-semibold">Uploading {{ uploadingFileName }}</div>
        <progress class="progress progress-primary w-full h-2 mt-1" :value="uploadProgress" max="100"></progress>
        <div class="text-xs opacity-70 mt-1">{{ uploadProgress }}% • {{ formatSize(uploadProgressBytes) }} / {{ formatSize(uploadTotalBytes) }}</div>
      </div>
    </div>

    <!-- Clipboard: what copy / cut left waiting for a paste (Ctrl+V) -->
    <div
      class="alert py-1 px-2 flex items-center gap-2 text-xs bg-base-200 border border-base-300 rounded-lg"
      v-if="hasClipboard"
    >
      <i :class="clipboard.mode === 'cut' ? 'fa-solid fa-scissors' : 'fa-solid fa-clone'"></i>
      <span class="flex-1 truncate">
        {{ clipboard.paths.length }} item{{ clipboard.paths.length > 1 ? 's' : '' }}
        {{ clipboard.mode === 'cut' ? 'cut' : 'copied' }} — paste into the folder being viewed
      </span>
      <button class="btn btn-xs btn-outline btn-primary gap-1" @click="pasteSelection">
        <i class="fa-solid fa-paste"></i> Paste here
      </button>
      <button class="btn btn-xs btn-ghost" title="Clear the clipboard" @click="clearClipboard">
        <i class="fa-regular fa-circle-xmark"></i>
      </button>
    </div>

    <!-- Directory tree listing -->
    <div 
      ref="listContainer"
      tabindex="0"
      class="grow overflow-auto border border-base-100 rounded-lg relative outline-none focus-visible:ring-1 focus-visible:ring-primary/40"
      @keydown="onKeyDown"
      @mousedown="onSelectionMouseDown"
      @dragover.prevent="onDragOver"
      @dragleave.prevent="onDragLeave"
      @drop.prevent="onDrop"
      @contextmenu.prevent="onContextMenu"
      :class="isDragOverBlank && 'bg-blue-50 dark:bg-blue-900 border-blue-400'"
    >
      <!-- Marquee selection rectangle (see onSelectionMouseDown) -->
      <div
        class="absolute border border-primary bg-primary/20 pointer-events-none z-10"
        :style="selectionBox"
        v-if="selectionBox"
      ></div>

      <div class="flex items-center justify-center h-32" v-if="loading">
        <span class="loading loading-spinner loading-md"></span>
      </div>

      <!-- List view -->
      <div class="flex flex-col divide-y divide-base-300" v-else-if="viewMode === 'list'">
        <!-- Parent folder row -->
        <div
          class="flex items-center gap-3 px-3 py-2 cursor-pointer hover:bg-base-200"
          @click="goUp"
          data-no-marquee
          v-if="currentPath !== '.' && !isSearching"
        >
          <i class="fa-solid fa-folder text-warning w-4"></i>
          <span class="text-sm font-mono">..</span>
        </div>

        <!-- Entries: folders and files -->
        <div
          v-for="entry in visibleEntries"
          :key="getEntryKey(entry)"
          class="flex flex-col px-3 py-2 cursor-pointer hover:bg-base-200 group transition-colors"
          :class="[
            isEntrySelected(entry) && 'bg-blue-100 dark:bg-blue-900',
            entry.is_ignored && 'opacity-50',
            isDragOverFolder === entryPath(entry) && entry.is_dir && 'bg-blue-50 dark:bg-blue-900 border-l-4 border-blue-400'
          ]"
          @click="handleEntryClick(entry, $event)"
          @contextmenu.prevent.stop="onEntryContextMenu($event, entry)"
          @dragstart="onDragStart($event, entry)"
          @dragend="onDragEnd"
          @dragover.stop.prevent="onDragOverEntry($event, entry)"
          @dragleave.prevent="onDragLeaveEntry"
          @drop.stop.prevent="onDropEntry($event, entry)"
          draggable="true"
          data-ui="file-entry"
          :data-entry-path="entryPath(entry)"
          :data-folder-path="entry.is_dir ? entryPath(entry) : null"
        >
          <!-- First row: icon, name, size, date -->
          <div class="flex items-center gap-3">
            <i
              class="w-4 text-sm flex-shrink-0"
              :class="getFileIcon(entry)"
            ></i>
            <!-- Cubes icon: the folder already is a codx-junior project.
                 `data-ui` is the stable anchor frontend automation targets
                 (ui_action action="highlight" target="project-folder-icon"). -->
            <i
              v-if="projectIconFor(entry)"
              data-ui="project-folder-icon"
              class="text-xs flex-shrink-0 text-primary"
              :class="projectIconFor(entry)"
              aria-hidden="true"
            ></i>

            <!-- Name: main colour when the folder is a codx-junior project, the
                 colour of its git status when the file changed (no badges, see
                 utils/fileEntryName) -->
            <span
              class="text-sm font-mono flex-1 truncate"
              :class="nameClassFor(entry)"
              :title="nameTitleFor(entry)"
            >
              {{ entry.name }}
            </span>

            <span class="text-xs opacity-70 flex-shrink-0" v-if="!entry.is_dir && !isContentSearching">
              {{ formatSize(entry.size) }}
            </span>
            <span class="text-xs opacity-70 flex-shrink-0 whitespace-nowrap">
              {{ formatLastModification(entry.last_modification) }}
            </span>
          </div>

          <!-- Second row: relative path (search results) or matched content (content search) -->
          <div class="text-xs opacity-60 font-mono pl-7 mt-1" v-if="isSearching">
            {{ getRelativeEntryPath(entry) }}
          </div>

          <!-- Content match preview (content search results only) -->
          <div class="text-xs opacity-70 pl-7 mt-1 bg-yellow-50 dark:bg-yellow-900 p-1 rounded" v-if="isContentSearching && entry.matches">
            <div v-for="(match, idx) in entry.matches.slice(0, 2)" :key="idx" class="line-clamp-1">
              <span class="font-semibold">Line {{ match.line_number }}:</span>
              {{ match.preview }}
            </div>
            <div v-if="entry.matches.length > 2" class="text-opacity-60">
              +{{ entry.matches.length - 2 }} more matches
            </div>
          </div>
        </div>

        <div class="text-center opacity-50 py-8 text-sm" v-if="!visibleEntries.length">
          {{ isSearching ? 'No files found matching your search' : 'No files found' }}
        </div>
      </div>

      <!-- Icon / grid view -->
      <div class="p-3" v-else-if="viewMode === 'grid'">
        <div class="grid gap-2 grid-cols-[repeat(auto-fill,minmax(96px,1fr))]">
          <!-- Parent folder tile -->
          <div
            class="flex flex-col items-center gap-2 p-3 rounded-lg cursor-pointer hover:bg-base-200 transition-colors"
            @click="goUp"
            data-no-marquee
            v-if="currentPath !== '.' && !isSearching"
          >
            <i class="fa-solid fa-folder text-warning text-4xl"></i>
            <span class="text-xs font-mono w-full text-center truncate">..</span>
          </div>

          <!-- Entries: folders and files -->
          <div
            v-for="entry in visibleEntries"
            :key="getEntryKey(entry)"
            class="flex flex-col items-center gap-2 p-3 rounded-lg cursor-pointer hover:bg-base-200 group transition-colors"
            :class="[
              isEntrySelected(entry) && 'bg-blue-100 dark:bg-blue-900',
              entry.is_ignored && 'opacity-50',
              isDragOverFolder === entryPath(entry) && entry.is_dir && 'bg-blue-50 dark:bg-blue-900 ring-2 ring-blue-400'
            ]"
            @click="handleEntryClick(entry, $event)"
            @contextmenu.prevent.stop="onEntryContextMenu($event, entry)"
            @dragstart="onDragStart($event, entry)"
            @dragend="onDragEnd"
            @dragover.stop.prevent="onDragOverEntry($event, entry)"
            @dragleave.prevent="onDragLeaveEntry"
            @drop.stop.prevent="onDropEntry($event, entry)"
            draggable="true"
            data-ui="file-entry"
            :data-entry-path="entryPath(entry)"
            :data-folder-path="entry.is_dir ? entryPath(entry) : null"
            :title="nameTitleFor(entry)"
          >
            <i class="text-4xl" :class="getFileIcon(entry)"></i>
            <!-- Cubes icon + name: main colour when the folder is a codx-junior
                 project, the colour of its git status when the file changed
                 (no badges, see utils/fileEntryName) -->
            <span class="text-xs font-mono w-full flex items-center justify-center gap-1">
              <i
                v-if="projectIconFor(entry)"
                data-ui="project-folder-icon"
                class="flex-shrink-0 text-primary"
                :class="projectIconFor(entry)"
                aria-hidden="true"
              ></i>
              <span class="truncate min-w-0" :class="nameClassFor(entry)">{{ entry.name }}</span>
            </span>

            <span class="text-[10px] opacity-60" v-if="!entry.is_dir && !isContentSearching">
              {{ formatSize(entry.size) }}
            </span>

            <!-- Content search match count badge -->
            <span class="badge badge-xs badge-warning" v-if="isContentSearching && entry.matches">
              {{ entry.matches.length }}
            </span>
          </div>

          <!-- Empty state -->
          <div class="col-span-full text-center opacity-50 py-8 text-sm" v-if="!visibleEntries.length">
            {{ isSearching ? 'No files found matching your search' : 'No files found' }}
          </div>
        </div>
      </div>

      <!-- Preview mode: visual thumbnails for images, video, PDF and audio -->
      <div class="p-3" v-else>
        <div class="grid gap-2 grid-cols-[repeat(auto-fill,minmax(140px,1fr))]">
          <!-- Parent folder tile -->
          <div
            class="flex flex-col items-center justify-center gap-2 aspect-square rounded-lg cursor-pointer bg-base-200 hover:bg-base-300 transition-colors"
            @click="goUp"
            data-no-marquee
            v-if="currentPath !== '.' && !isSearching"
          >
            <i class="fa-solid fa-folder-open text-warning text-3xl"></i>
            <span class="text-xs font-mono max-w-full px-2 truncate">..</span>
          </div>

          <!-- Entries: thumbnail tiles -->
          <div
            v-for="entry in visibleEntries"
            :key="getEntryKey(entry)"
            class="group relative aspect-square rounded-lg overflow-hidden cursor-pointer bg-base-200 border transition-colors"
            :class="[
              isEntrySelected(entry) ? 'border-primary ring-2 ring-primary/60' : 'border-base-100 hover:border-primary/40',
              entry.is_ignored && 'opacity-50',
              isDragOverFolder === entryPath(entry) && entry.is_dir && 'ring-2 ring-blue-400'
            ]"
            @click="handleEntryClick(entry, $event)"
            @contextmenu.prevent.stop="onEntryContextMenu($event, entry)"
            @dragstart="onDragStart($event, entry)"
            @dragend="onDragEnd"
            @dragover.stop.prevent="onDragOverEntry($event, entry)"
            @dragleave.prevent="onDragLeaveEntry"
            @drop.stop.prevent="onDropEntry($event, entry)"
            draggable="true"
            data-ui="file-entry"
            :data-entry-path="entryPath(entry)"
            :data-folder-path="entry.is_dir ? entryPath(entry) : null"
            :title="nameTitleFor(entry)"
          >
            <!-- Icon fallback: shown while the thumbnail loads or when it cannot be rendered -->
            <div class="absolute inset-0 flex flex-col items-center justify-center gap-2 px-2">
              <i class="text-4xl" :class="getFileIcon(entry)"></i>
              <span class="text-[10px] uppercase tracking-wide opacity-50">
                {{ fileTypeLabel(entry) }}
              </span>
            </div>

            <!-- Image thumbnail -->
            <img
              v-if="getPreviewKind(entry) === 'image' && !hasPreviewError(entry)"
              :src="previewUrl(entry)"
              :alt="entry.name"
              loading="lazy"
              decoding="async"
              class="absolute inset-0 w-full h-full object-cover"
              @error="onPreviewError(entry)"
            />

            <!-- Video thumbnail (first frame) -->
            <video
              v-else-if="getPreviewKind(entry) === 'video' && !hasPreviewError(entry)"
              :src="videoThumbUrl(entry)"
              preload="metadata"
              muted
              playsinline
              class="absolute inset-0 w-full h-full object-cover"
              @error="onPreviewError(entry)"
            ></video>

            <!-- PDF / audio: no thumbnail, a type badge over the icon -->
            <div class="absolute inset-0 flex items-center justify-center" v-else-if="getPreviewKind(entry)">
              <span
                class="badge badge-sm gap-1"
                :class="getPreviewKind(entry) === 'pdf' ? 'badge-error' : 'badge-secondary'"
              >
                <i :class="getPreviewKind(entry) === 'pdf' ? 'fa-solid fa-file-pdf' : 'fa-solid fa-music'"></i>
                {{ getPreviewKind(entry).toUpperCase() }}
              </span>
            </div>

            <!-- Name + size overlay: the name keeps the colour of the entry
                 (project folder / git status) instead of carrying badges -->
            <div class="absolute inset-x-0 bottom-0 px-2 py-1 bg-black/60">
              <div
                class="text-[11px] font-mono text-white flex items-center gap-1"
                :title="nameTitleFor(entry)"
              >
                <i
                  v-if="projectIconFor(entry)"
                  class="flex-shrink-0 text-primary"
                  :class="projectIconFor(entry)"
                  aria-hidden="true"
                ></i>
                <span class="truncate min-w-0" :class="nameClassFor(entry)">{{ entry.name }}</span>
              </div>
              <div class="text-[10px] text-white/60" v-if="!entry.is_dir">{{ formatSize(entry.size) }}</div>
            </div>
          </div>

          <!-- Empty state -->
          <div class="col-span-full text-center opacity-50 py-8 text-sm" v-if="!visibleEntries.length">
            {{ isSearching ? 'No files found matching your search' : 'No files found' }}
          </div>
        </div>
      </div>
    </div>

    <!-- Pagination controls (search results only) -->
    <div class="flex items-center justify-between px-2 py-2 border-t border-base-100" v-if="isSearching && totalFiles > pageSize">
      <span class="text-xs opacity-70">
        Showing {{ (currentPage) * pageSize + 1 }}-{{ Math.min((currentPage + 1) * pageSize, totalFiles) }} of {{ totalFiles }}
      </span>
      <div class="flex items-center gap-2">
        <button
          class="btn btn-xs btn-ghost"
          @click="previousPage"
          :disabled="currentPage === 0"
        >
          <i class="fa-solid fa-chevron-left"></i>
        </button>
        <span class="text-xs px-2">
          Page {{ currentPage + 1 }} / {{ totalPages }}
        </span>
        <button
          class="btn btn-xs btn-ghost"
          @click="nextPage"
          :disabled="currentPage >= totalPages - 1"
        >
          <i class="fa-solid fa-chevron-right"></i>
        </button>
      </div>
    </div>

    <!-- Context Menu -->
    <ContextMenu
      :isVisible="contextMenuVisible"
      :position="contextMenuPosition"
      :hasSelection="selectedEntries.length > 0"
      :isMultiSelect="selectedEntries.length > 1"
      :selectionCount="selectedEntries.length"
      :canCreateProject="canCreateProject"
      :gitAvailable="gitAvailable"
      :gitStatus="contextGitStatus"
      :clipboardCount="hasClipboard ? clipboard.paths.length : 0"
      :clipboardMode="clipboard ? clipboard.mode : 'copy'"
      :canExtract="canExtract"
      :isSingleFile="isSingleFileSelected"
      @upload="handleContextUpload"
      @upload-folder="handleContextUploadFolder"
      @copy="handleContextCopy"
      @cut="handleContextCut"
      @paste="handleContextPaste"
      @duplicate="handleContextDuplicate"
      @copy-to="handleContextCopyTo"
      @compress="handleContextCompress"
      @extract="handleContextExtract"
      @download="handleContextDownload"
      @refresh="refresh"
      @create="handleContextCreate"
      @create-project="handleContextCreateProject"
      @rename="handleContextRename"
      @move="handleContextMove"
      @go-to-folder="handleContextGoToFolder"
      @copy-path="handleContextCopyPath"
      @copy-relative-path="handleContextCopyRelativePath"
      @git-action="handleContextGitAction"
      @delete="handleContextDelete"
    />

    <!-- Hidden picker used by the "Upload files" context menu action -->
    <input
      ref="uploadInput"
      type="file"
      multiple
      class="hidden"
      @change="onUploadInputChange"
    />

    <!-- Hidden picker used by the "Upload folder" context menu action: the
         browser reports the relative subfolders through webkitRelativePath -->
    <input
      ref="uploadFolderInput"
      type="file"
      webkitdirectory
      directory
      multiple
      class="hidden"
      @change="onUploadFolderChange"
    />

    <!-- Create file/folder and rename dialog: a single name field, also used
         instead of the native prompt() — see handleContextRename -->
    <CreateFileDialog
      :isVisible="showCreateDialog"
      :isDir="createDialogIsDir"
      :mode="createDialogMode"
      :initialName="createDialogInitialName"
      @create="onCreateDialogSubmit"
      @rename="onRenameDialogSubmit"
      @cancel="closeCreateDialog"
    />

    <!-- Confirmation: the shared project dialog (base <modal>), replacing the
         native confirm() — see confirmAction() -->
    <ConfirmDialog
      v-if="confirmRequest"
      :title="confirmRequest.title"
      :message="confirmRequest.message"
      :details="confirmRequest.details"
      :hint="confirmRequest.hint"
      :icon="confirmRequest.icon"
      :icon-class="confirmRequest.iconClass"
      :confirm-label="confirmRequest.confirmLabel"
      :confirm-icon="confirmRequest.confirmIcon"
      :confirm-class="confirmRequest.confirmClass"
      @confirm="resolveConfirmation(true)"
      @cancel="resolveConfirmation(false)"
    />

    <!-- Move files/folders Dialog -->
    <MoveDialog
      :isVisible="showMoveDialog"
      :sources="moveSources"
      :startPath="getAbsolutePath(currentPath)"
      :mode="moveDialogMode"
      @move="onMoveConfirm"
      @cancel="showMoveDialog = false"
    />

    <!-- Slide show overlay -->
    <FileSlideShow
      v-if="showSlideShow"
      :files="slideShowFiles"
      :start-index="slideShowIndex"
      @close="showSlideShow = false"
    />
  </div>
</template>

<script>
import ContextMenu from './ContextMenu.vue'
import CreateFileDialog from './CreateFileDialog.vue'
import MoveDialog from './MoveDialog.vue'
import FileSlideShow from './FileSlideShow.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import { onFileEvent, isDirectoryAffected } from '@/utils/fileEvents'
import { entryNameClass, entryNameTitle, entryProjectIcon } from '@/utils/fileEntryName'

// Formats the browser can render a thumbnail / preview for.
// Anything else falls back to its file-type icon.
const IMAGE_PREVIEW_EXTENSIONS = ['png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp', 'avif', 'ico', 'svg']
const VIDEO_PREVIEW_EXTENSIONS = ['mp4', 'webm', 'mov', 'm4v', 'ogv', 'mkv']
const AUDIO_PREVIEW_EXTENSIONS = ['mp3', 'wav', 'ogg', 'oga', 'flac', 'aac', 'm4a', 'opus']
const PDF_PREVIEW_EXTENSIONS = ['pdf']

// Git statuses shown on the entries (see loadGitStatus). `badge` is the letter
// rendered next to the name, `badgeClass` the DaisyUI badge used by the grid and
// preview tiles and `color` the text colour of the letter in the list view.
const GIT_STATUS_META = {
  A: { code: 'A', badge: 'A', label: 'Added', color: 'text-success', badgeClass: 'badge-success' },
  M: { code: 'M', badge: 'M', label: 'Modified', color: 'text-warning', badgeClass: 'badge-warning' },
  D: { code: 'D', badge: 'D', label: 'Deleted', color: 'text-error', badgeClass: 'badge-error' },
  R: { code: 'R', badge: 'R', label: 'Renamed', color: 'text-info', badgeClass: 'badge-info' },
  C: { code: 'C', badge: 'C', label: 'Copied', color: 'text-info', badgeClass: 'badge-info' },
  T: { code: 'T', badge: 'T', label: 'Type changed', color: 'text-warning', badgeClass: 'badge-warning' },
  U: { code: 'U', badge: 'U', label: 'Conflict', color: 'text-error', badgeClass: 'badge-error' },
  '?': { code: '?', badge: 'N', label: 'New (untracked)', color: 'text-success', badgeClass: 'badge-success' }
}

// A folder aggregates the statuses of its contents: the most significant wins
const GIT_STATUS_RANK = { '?': 1, A: 2, C: 3, R: 4, T: 5, D: 6, M: 7, U: 8 }

// Toolbar view modes, in cycling order
const VIEW_MODES = ['list', 'grid', 'preview']

// Archive formats the backend can create / extract (see files.archive and
// files.extract). Longest first: a name is matched against the whole list.
const ARCHIVE_EXTENSIONS = [
  '.tar.gz', '.tar.bz2', '.tar.xz', '.tgz', '.tbz2', '.txz', '.zip', '.tar'
]

// Delay used to coalesce the backend file events: a single save emits several
// of them (write + reload) and a bulk operation emits one per file.
const FILE_EVENT_REFRESH_DELAY = 400

export default {
  name: 'FileExplorer',
  components: { ContextMenu, CreateFileDialog, MoveDialog, FileSlideShow, ConfirmDialog },
  props: ['root-path'],
  data() {
    return {
      currentPath: '.',
      entries: [],
      filter: '',
      searchMode: 'filename',
      searchAllFiles: false,
      // File navigation presentation: 'list' | 'grid' | 'preview'
      viewMode: 'grid',
      loading: false,
      error: null,
      draggedEntry: null,
      selectedEntries: [],
      lastSelectedIndex: null,
      // Marquee ("rubber band") selection: drag state + rectangle geometry.
      // `selectionBox` holds CSS values (content coordinates, see
      // updateSelectionBox) and is null while not dragging.
      marquee: null,
      marqueeBaseSelection: [],
      selectionBox: null,
      // Thumbnails that failed to load, keyed by entry path (see onPreviewError)
      previewErrors: {},
      searchDebounceTimer: null,
      currentPage: 0,
      totalFiles: 0,
      pageSize: 50,
      isDragOverBlank: false,
      isDragOverFolder: null,
      isUploading: false,
      uploadProgress: 0,
      uploadProgressBytes: 0,
      uploadTotalBytes: 0,
      uploadingFileName: '',
      contextMenuVisible: false,
      contextMenuPosition: { x: 0, y: 0 },
      contextMenuEntry: null,
      // Working tree status of the project (see loadGitStatus): indexed by
      // absolute path, folders included.
      gitAvailable: false,
      gitStatusByPath: {},
      // Absolute path of the git root, used to translate the paths reported by
      // the API (relative to the repository) into project paths.
      gitRepoRoot: null,
      showCreateDialog: false,
      createDialogIsDir: false,
      // 'create' | 'rename': the same dialog asks for the new name
      createDialogMode: 'create',
      createDialogInitialName: '',
      // Entry being renamed, set by handleContextRename
      renameSourcePath: '',
      renameSourceName: '',
      showMoveDialog: false,
      moveSources: [],
      // 'move' | 'copy' for the folder picker (see MoveDialog)
      moveDialogMode: 'move',
      // Copy / cut clipboard: { mode: 'copy' | 'cut', paths: [...] }. Paste
      // reads it, so a copy survives navigating to another folder.
      clipboard: null,
      // Slide show overlay state (see openSlideShow)
      showSlideShow: false,
      slideShowFiles: [],
      slideShowIndex: 0,
      // Pending confirmation handled by the shared <ConfirmDialog>: the dialog
      // props plus the resolver of the promise returned by confirmAction().
      confirmRequest: null,
      // Backend file events (see `utils/fileEvents`): unsubscribe function and
      // the debounce timer of the automatic refreshes.
      unsubscribeFileEvents: null,
      fileEventRefreshTimer: null,
      extensionIconMap: {
        'js': 'fa-brands fa-js text-yellow-500',
        'ts': 'fa-brands fa-js text-blue-500',
        'jsx': 'fa-brands fa-react text-blue-400',
        'tsx': 'fa-brands fa-react text-blue-400',
        'vue': 'fa-brands fa-vuejs text-green-500',
        'py': 'fa-brands fa-python text-blue-600',
        'java': 'fa-brands fa-java text-red-600',
        'cpp': 'fa-regular fa-file-code text-blue-600',
        'c': 'fa-regular fa-file-code text-blue-600',
        'cs': 'fa-brands fa-microsoft text-purple-600',
        'rb': 'fa-brands fa-gem text-red-700',
        'php': 'fa-brands fa-php text-indigo-600',
        'go': 'fa-regular fa-file-code text-cyan-500',
        'rs': 'fa-regular fa-file-code text-orange-600',
        'swift': 'fa-brands fa-swift text-orange-500',
        'kt': 'fa-regular fa-file-code text-purple-600',
        'html': 'fa-brands fa-html5 text-orange-600',
        'css': 'fa-brands fa-css3-alt text-blue-500',
        'scss': 'fa-brands fa-sass text-pink-600',
        'sass': 'fa-brands fa-sass text-pink-600',
        'less': 'fa-regular fa-file-code text-blue-400',
        'xml': 'fa-regular fa-file-code text-orange-600',
        'json': 'fa-regular fa-file-code text-yellow-600',
        'yaml': 'fa-regular fa-file-code text-red-600',
        'yml': 'fa-regular fa-file-code text-red-600',
        'toml': 'fa-regular fa-file-code text-orange-700',
        'svg': 'fa-regular fa-file-image text-orange-400',
        'ejs': 'fa-regular fa-file-code text-yellow-600',
        'hbs': 'fa-regular fa-file-code text-orange-700',
        'pug': 'fa-regular fa-file-code text-brown-600',
        'sql': 'fa-solid fa-database text-blue-600',
        'db': 'fa-solid fa-database text-slate-600',
        'sqlite': 'fa-solid fa-database text-blue-400',
        'md': 'fa-brands fa-markdown text-slate-600',
        'txt': 'fa-regular fa-file-lines text-slate-500',
        'pdf': 'fa-solid fa-file-pdf text-red-600',
        'doc': 'fa-solid fa-file-word text-blue-600',
        'docx': 'fa-solid fa-file-word text-blue-600',
        'xls': 'fa-solid fa-file-excel text-green-600',
        'xlsx': 'fa-solid fa-file-excel text-green-600',
        'ppt': 'fa-solid fa-file-powerpoint text-orange-600',
        'pptx': 'fa-solid fa-file-powerpoint text-orange-600',
        'png': 'fa-regular fa-file-image text-pink-500',
        'jpg': 'fa-regular fa-file-image text-pink-500',
        'jpeg': 'fa-regular fa-file-image text-pink-500',
        'gif': 'fa-regular fa-file-image text-pink-500',
        'webp': 'fa-regular fa-file-image text-pink-500',
        'ico': 'fa-regular fa-file-image text-slate-500',
        'mp4': 'fa-regular fa-file-video text-red-500',
        'avi': 'fa-regular fa-file-video text-red-500',
        'mov': 'fa-regular fa-file-video text-red-500',
        'mkv': 'fa-regular fa-file-video text-red-500',
        'flv': 'fa-regular fa-file-video text-red-500',
        'wmv': 'fa-regular fa-file-video text-red-500',
        'webm': 'fa-regular fa-file-video text-red-500',
        'mp3': 'fa-regular fa-file-audio text-purple-500',
        'wav': 'fa-regular fa-file-audio text-purple-500',
        'flac': 'fa-regular fa-file-audio text-purple-500',
        'aac': 'fa-regular fa-file-audio text-purple-500',
        'wma': 'fa-regular fa-file-audio text-purple-500',
        'ogg': 'fa-regular fa-file-audio text-purple-500',
        'zip': 'fa-regular fa-file-zipper text-slate-600',
        'rar': 'fa-regular fa-file-zipper text-slate-600',
        'tar': 'fa-regular fa-file-zipper text-slate-600',
        'gz': 'fa-regular fa-file-zipper text-slate-600',
        '7z': 'fa-regular fa-file-zipper text-slate-600',
        'bz2': 'fa-regular fa-file-zipper text-slate-600',
        'env': 'fa-solid fa-gear text-slate-500',
        'config': 'fa-solid fa-gear text-slate-500',
        'conf': 'fa-solid fa-gear text-slate-500',
        'ini': 'fa-solid fa-gear text-slate-500',
        'sh': 'fa-solid fa-terminal text-slate-700',
        'bash': 'fa-solid fa-terminal text-slate-700',
        'zsh': 'fa-solid fa-terminal text-slate-700',
        'fish': 'fa-solid fa-terminal text-slate-700',
        'bat': 'fa-solid fa-terminal text-slate-700',
        'git': 'fa-brands fa-git-alt text-orange-600',
        'gitignore': 'fa-brands fa-git-alt text-orange-600',
        'lock': 'fa-solid fa-lock text-amber-600',
        'key': 'fa-solid fa-key text-yellow-600'
      }
    }
  },
  computed: {
    basePath() {
      return this.normalizePath(this.rootPath || this.$project.abs_project_path)
    },
    $api() {
      return this.$project.$api
    },
    projectName() {
      return this.$storex.projects.activeProject?.project_name || 'root'
    },
    projectId() {
      return this.$storex.projects.activeProject?.project_id
    },
    breadcrumbParts() {
      return this.currentPath === '.' ? [] : this.currentPath.split('/')
    },
    isSearching() {
      return this.filter.trim().length > 0
    },
    isContentSearch() {
      return this.searchMode === 'content'
    },
    isContentSearching() {
      return this.isSearching && this.isContentSearch
    },
    totalPages() {
      return Math.ceil(this.totalFiles / this.pageSize)
    },
    // Next value of the toolbar view toggle (the button shows where it leads)
    nextViewMode() {
      const index = VIEW_MODES.indexOf(this.viewMode)
      return VIEW_MODES[(index + 1) % VIEW_MODES.length]
    },
    viewToggleIcon() {
      return {
        list: 'fa-solid fa-list',
        grid: 'fa-solid fa-grip',
        preview: 'fa-solid fa-images'
      }[this.nextViewMode]
    },
    viewToggleTitle() {
      return {
        list: 'List view',
        grid: 'Grid view',
        preview: 'Preview mode'
      }[this.nextViewMode]
    },
    // The "New codx-junior project" action targets one folder: the selected one,
    // or the folder being viewed when the menu was opened on the empty area.
    canCreateProject() {
      if (this.selectedEntries.length > 1) return false
      if (!this.selectedEntries.length) return true
      const entry = this.selectedEntries[0]
      // A folder that already holds a codx-junior project cannot become one again
      return !!entry.is_dir && !entry.is_codx_project
    },
    // Git status of the context menu target: the selected entry, or the folder
    // being viewed when the menu was opened on the empty area.
    contextGitStatus() {
      if (this.selectedEntries.length > 1) return null
      if (this.selectedEntries.length === 1) return this.gitStatusFor(this.selectedEntries[0])
      return this.gitStatusForPath(this.getAbsolutePath(this.currentPath))
    },
    // True when the copy / cut clipboard holds something to paste
    hasClipboard() {
      return !!this.clipboard?.paths?.length
    },
    // Single selected file: the target of Download and Extract
    isSingleFileSelected() {
      return this.selectedEntries.length === 1 && !this.selectedEntries[0].is_dir
    },
    // The single selected entry is an archive the backend can extract
    canExtract() {
      return this.isSingleFileSelected && this.isArchiveName(this.selectedEntries[0].name)
    },
    visibleEntries() {
      return this.entries
        .filter(e => e.name?.trim())
        .sort((a, b) => {
          if (a.is_dir !== b.is_dir) return a.is_dir ? -1 : 1
          return a.name.localeCompare(b.name)
        })
    }
  },
  watch: {
    projectId() {
      this.currentPath = '.'
      this.currentPage = 0
      this.clearSelection()
      this.loadDir(this.basePath)
      this.loadGitStatus()
    }
  },
  mounted() {
    this.loadDir(this.basePath)
    this.loadGitStatus()
    document.addEventListener('click', this.closeContextMenu)
    // Keep the listing in sync with files changed anywhere else (a chat, the
    // terminal, another tab...). See `utils/fileEvents`.
    this.unsubscribeFileEvents = onFileEvent(this.onFileEvent)
  },
  beforeUnmount() {
    document.removeEventListener('click', this.closeContextMenu)
    // A drag can still be running when the explorer is unmounted
    this.endMarquee()
    // Never leave a caller awaiting a confirmation that can no longer be shown
    this.resolveConfirmation(false)
    this.unsubscribeFileEvents?.()
    this.unsubscribeFileEvents = null
    clearTimeout(this.fileEventRefreshTimer)
    this.fileEventRefreshTimer = null
  },
  methods: {
    normalizePath(path) {
      if (!path) return ''
      return path.replace(/\/+/g, '/').replace(/\/$/, '')
    },
    getFileExtension(fileName) {
      return fileName.split('.').pop()?.toLowerCase() || ''
    },
    // True when the name is an archive the backend can extract
    isArchiveName(name) {
      const lower = String(name || '').toLowerCase()
      return ARCHIVE_EXTENSIONS.some(extension => lower.endsWith(extension))
    },
    // Name of the archive without its (compound) extension: `a.tar.gz` → `a`
    archiveBaseName(name) {
      const lower = String(name || '').toLowerCase()
      const extension = ARCHIVE_EXTENSIONS.find(item => lower.endsWith(item))
      return extension ? String(name).slice(0, name.length - extension.length) : String(name || '')
    },
    getFileIcon(entry) {
      if (entry.is_dir) {
        return 'fa-solid fa-folder text-warning'
      }
      const ext = this.getFileExtension(entry.name)
      return this.extensionIconMap[ext] || 'fa-regular fa-file text-info'
    },
    // Preview kind the browser can render for an entry: image | video | audio | pdf
    getPreviewKind(entry) {
      if (!entry || entry.is_dir) return null
      const ext = this.getFileExtension(entry.name || '')
      if (IMAGE_PREVIEW_EXTENSIONS.includes(ext)) return 'image'
      if (VIDEO_PREVIEW_EXTENSIONS.includes(ext)) return 'video'
      if (AUDIO_PREVIEW_EXTENSIONS.includes(ext)) return 'audio'
      if (PDF_PREVIEW_EXTENSIONS.includes(ext)) return 'pdf'
      return null
    },
    // Streaming URL of the raw file, safe for <img>/<video> sources
    previewUrl(entry) {
      if (!this.getPreviewKind(entry)) return ''
      return this.$api.files.getFilePreviewUrl(this.entryPath(entry))
    },
    // Ask the browser to render the first frame instead of a black poster
    videoThumbUrl(entry) {
      const url = this.previewUrl(entry)
      return url ? `${url}#t=0.1` : ''
    },
    onPreviewError(entry) {
      this.previewErrors = { ...this.previewErrors, [this.entryPath(entry)]: true }
    },
    hasPreviewError(entry) {
      return !!this.previewErrors[this.entryPath(entry)]
    },
    // Short label shown under the fallback icon of a preview tile
    fileTypeLabel(entry) {
      if (entry.is_dir) return ''
      const name = entry.name || ''
      if (!name.includes('.')) return 'file'
      return this.getFileExtension(name)
    },
    // Open the slide show with the files of the current listing, starting on the
    // selected file when there is one. Size and icon travel with each file so the
    // slide show thumbnails render exactly like the explorer's preview mode.
    openSlideShow() {
      const files = this.visibleEntries
        .filter(entry => !entry.is_dir)
        .map(entry => ({
          path: this.entryPath(entry),
          name: entry.name,
          size: entry.size ?? null,
          icon: this.getFileIcon(entry)
        }))

      if (!files.length) {
        this.$ui.addNotification({ text: 'No files to show in a slide show' })
        return
      }

      const selected = this.selectedEntries.find(entry => !entry.is_dir)
      const selectedIndex = selected
        ? files.findIndex(file => file.path === this.entryPath(selected))
        : -1

      this.slideShowFiles = files
      this.slideShowIndex = selectedIndex > 0 ? selectedIndex : 0
      this.showSlideShow = true
    },
    async loadDir(path) {
      const normalizedPath = this.normalizePath(path)
      this.loading = true
      this.error = null
      try {
        const response = await this.$api.files.list(normalizedPath)
        this.currentPath = this.getRelativePath(normalizedPath)
        this.entries = response.files || []
        this.totalFiles = 0
        this.currentPage = 0
        this.filter = ''
        this.searchMode = 'filename'
        this.previewErrors = {}
        this.clearSelection()
      } catch (ex) {
        console.error('Error listing files', ex)
        this.error = `Error listing "${normalizedPath}"`
      } finally {
        this.loading = false
      }
    },
    async performSearch(searchText) {
      if (!searchText.trim()) {
        this.loadDir(this.getAbsolutePath(this.currentPath))
        return
      }

      const absolutePath = this.getAbsolutePath(this.currentPath)
      this.loading = true
      this.error = null
      this.currentPage = 0

      try {
        if (this.isContentSearch) {
          await this.searchContentFiles(searchText, absolutePath)
        } else {
          await this.searchFilenames(searchText, absolutePath)
        }
        this.clearSelection()
      } catch (ex) {
        console.error('Error searching files', ex)
        this.error = `Error searching for "${searchText}"`
      } finally {
        this.loading = false
      }
    },
    async searchFilenames(searchText, absolutePath) {
      const response = await this.$api.files.search({
        search: searchText,
        searchPath: absolutePath,
        rawSearch: this.searchAllFiles,
        page: this.currentPage,
        pageSize: this.pageSize
      })
      this.entries = response.files || []
      this.totalFiles = response.total_files || 0
    },
    async searchContentFiles(searchText, absolutePath) {
      const response = await this.$api.files.searchContent({
        query: searchText,
        searchPath: absolutePath,
        rawSearch: this.searchAllFiles,
        page: this.currentPage,
        pageSize: this.pageSize
      })
      this.entries = response.files || []
      this.totalFiles = response.total_files || 0
    },
    onEnterKey() {
      if (this.filter.trim()) {
        this.performSearch(this.filter)
      }
    },
    tooggleSearchMode() {
      if (this.isContentSearch) {
        this.searchMode = 'filename'
      } else {
        this.searchMode = 'content'
      }
    },
    toggleSearchScope() {
      this.searchAllFiles = !this.searchAllFiles
      if (this.isSearching) {
        this.performSearch(this.filter)
      }
    },
    // Cycle list -> grid -> preview -> list
    toggleViewMode() {
      this.viewMode = this.nextViewMode
    },
    clearFilter() {
      this.filter = ''
      this.loadDir(this.getAbsolutePath(this.currentPath))
    },
    getRelativePath(absolutePath) {
      const normalized = this.normalizePath(absolutePath)
      if (normalized === this.basePath) {
        return '.'
      }
      if (normalized.startsWith(this.basePath)) {
        return normalized.substring(this.basePath.length).replace(/^\//, '')
      }
      return normalized
    },
    // Project scoped path: `project-name/relative/path` (used by chats and prompts)
    getProjectRelativePath(absolutePath) {
      const relative = this.getRelativePath(absolutePath)
      return relative === '.' ? this.projectName : `${this.projectName}/${relative}`
    },
    getAbsolutePath(relativePath) {
      if (relativePath === '.') {
        return this.basePath
      }
      return this.normalizePath(`${this.basePath}/${relativePath}`)
    },
    entryPath(entry) {
      return this.normalizePath(entry.file_path)
    },
    getRelativeEntryPath(entry) {
      const absolutePath = this.entryPath(entry)
      return this.getRelativePath(absolutePath)
    },
    getEntryKey(entry) {
      return `${this.entryPath(entry)}-${this.searchMode}`
    },
    isEntrySelected(entry) {
      return this.selectedEntries.some(e => this.entryPath(e) === this.entryPath(entry))
    },
    clearSelection() {
      this.selectedEntries = []
      this.lastSelectedIndex = null
    },
    // Ctrl+A: every entry of the current listing becomes selected
    selectAllEntries() {
      this.selectedEntries = [...this.visibleEntries]
      this.lastSelectedIndex = this.visibleEntries.length - 1
    },
    /**
     * Keyboard shortcuts of the explorer (the listing container is focusable).
     *
     * Ctrl/Cmd + C / X / V / A, Delete, F2 (rename), F5 (refresh), Escape
     * (clear) and Enter (open the first selected entry). Keys typed into an
     * input, a textarea or an editor are never intercepted, and nothing is
     * handled while a dialog of the explorer is open.
     */
    onKeyDown(event) {
      if (event.target?.closest?.('input, textarea, select, [contenteditable="true"]')) return
      if (this.showCreateDialog || this.showMoveDialog || this.confirmRequest || this.showSlideShow) return

      const meta = event.ctrlKey || event.metaKey
      const key = event.key
      const lower = key.length === 1 ? key.toLowerCase() : key

      if (meta && lower === 'c') {
        event.preventDefault()
        this.setClipboard('copy')
        return
      }
      if (meta && lower === 'x') {
        event.preventDefault()
        this.setClipboard('cut')
        return
      }
      if (meta && lower === 'v') {
        event.preventDefault()
        this.pasteSelection()
        return
      }
      if (meta && lower === 'a') {
        event.preventDefault()
        this.selectAllEntries()
        return
      }
      if (key === 'Delete') {
        event.preventDefault()
        this.handleContextDelete()
        return
      }
      if (key === 'F2') {
        event.preventDefault()
        this.handleContextRename()
        return
      }
      if (key === 'F5') {
        event.preventDefault()
        this.refresh()
        return
      }
      if (key === 'Escape') {
        this.clearSelection()
        this.closeContextMenu()
        return
      }
      if (key === 'Enter') {
        const entry = this.selectedEntries[0]
        if (!entry) return
        event.preventDefault()
        this.handleEntryClick(entry, { ctrlKey: false, metaKey: false, shiftKey: false })
      }
    },
    /**
     * Entry click.
     *
     *  - Shift      → range selection from the anchor (never opens anything)
     *  - Ctrl / Cmd → toggles the entry in the selection (no new tab)
     *  - plain      → single selection + open (file) / enter (folder)
     */
    handleEntryClick(entry, event) {
      const isCtrlClick = event.ctrlKey || event.metaKey
      const isShiftClick = event.shiftKey
      const index = this.visibleEntries.indexOf(entry)

      if (isShiftClick) {
        if (this.lastSelectedIndex === null) {
          // No anchor yet: behave like a single selection
          this.clearSelection()
          this.addSelection(entry)
        } else {
          this.selectRange(this.lastSelectedIndex, index)
        }
        this.lastSelectedIndex = index
        return
      }

      if (isCtrlClick) {
        this.toggleSelection(entry)
        this.lastSelectedIndex = index
        return
      }

      this.clearSelection()
      this.addSelection(entry)
      if (entry.is_dir && !this.isSearching) {
        this.loadDir(this.entryPath(entry))
      } else if (!entry.is_dir) {
        this.$emit('open', {
          path: this.entryPath(entry),
          name: entry.name
        })
      }

      this.lastSelectedIndex = index
    },
    addSelection(entry) {
      if (!this.isEntrySelected(entry)) {
        this.selectedEntries.push(entry)
      }
    },
    toggleSelection(entry) {
      const index = this.selectedEntries.findIndex(e => this.entryPath(e) === this.entryPath(entry))
      if (index >= 0) {
        this.selectedEntries.splice(index, 1)
      } else {
        this.selectedEntries.push(entry)
      }
    },
    selectRange(startIndex, endIndex) {
      const start = Math.min(startIndex, endIndex)
      const end = Math.max(startIndex, endIndex)
      const rangeEntries = this.visibleEntries.slice(start, end + 1)
      this.selectedEntries = rangeEntries
    },

    // ── Marqueize ("rubber band") selection ───────────────────────────────
    // Pressing on the empty area and dragging selects every entry the
    // rectangle touches. Entries are `draggable`, so the gesture may only
    // start on blank space: drags from a tile/row keep moving files around.
    onSelectionMouseDown(event) {
      if (event.button !== 0) return
      if (event.target.closest('[data-entry-path]')) return
      if (event.target.closest('[data-no-marquee]')) return
      const container = this.$refs.listContainer
      if (!container) return

      // Avoid the native text selection while the rectangle is drawn
      event.preventDefault()

      const additive = event.ctrlKey || event.metaKey
      this.marquee = {
        additive,
        startX: event.clientX,
        startY: event.clientY
      }
      this.marqueeBaseSelection = additive ? [...this.selectedEntries] : []
      if (!additive) this.clearSelection()

      this.applyMarqueeSelection(event)
      window.addEventListener('mousemove', this.onSelectionMouseMove)
      window.addEventListener('mouseup', this.endMarquee)
    },
    onSelectionMouseMove(event) {
      if (!this.marquee) return
      this.applyMarqueeSelection(event)
    },
    endMarquee() {
      window.removeEventListener('mousemove', this.onSelectionMouseMove)
      window.removeEventListener('mouseup', this.endMarquee)
      const hadSelection = !!this.marquee && this.selectedEntries.length > 0
      this.marquee = null
      this.selectionBox = null
      this.marqueeBaseSelection = []
      if (!hadSelection) return
      // Keep shift+click anchored on the last entry the marquee selected
      const last = this.selectedEntries[this.selectedEntries.length - 1]
      this.lastSelectedIndex = this.visibleEntries.indexOf(last)
    },
    // Rectangle in viewport coordinates: used for hit-testing, so scrolling
    // mid-drag can never skew which entries are considered "touched".
    marqueeRect(event) {
      const { startX, startY } = this.marquee
      return {
        left: Math.min(startX, event.clientX),
        top: Math.min(startY, event.clientY),
        right: Math.max(startX, event.clientX),
        bottom: Math.max(startY, event.clientY)
      }
    },
    // The overlay is positioned in the container's CONTENT coordinates so it
    // scrolls together with the entries instead of floating above them.
    updateSelectionBox(rect) {
      const container = this.$refs.listContainer
      if (!container) return
      const bounds = container.getBoundingClientRect()
      const offsetX = bounds.left + container.clientLeft - container.scrollLeft
      const offsetY = bounds.top + container.clientTop - container.scrollTop
      this.selectionBox = {
        left: `${rect.left - offsetX}px`,
        top: `${rect.top - offsetY}px`,
        width: `${rect.right - rect.left}px`,
        height: `${rect.bottom - rect.top}px`
      }
    },
    applyMarqueeSelection(event) {
      const container = this.$refs.listContainer
      if (!container || !this.marquee) return

      const rect = this.marqueeRect(event)
      this.updateSelectionBox(rect)

      const selected = [...this.marqueeBaseSelection]
      container.querySelectorAll('[data-entry-path]').forEach(element => {
        const bounds = element.getBoundingClientRect()
        const intersects = bounds.left < rect.right &&
          bounds.right > rect.left &&
          bounds.top < rect.bottom &&
          bounds.bottom > rect.top
        if (!intersects) return

        const path = element.dataset.entryPath
        if (selected.some(entry => this.entryPath(entry) === path)) return

        const entry = this.visibleEntries.find(item => this.entryPath(item) === path)
        if (entry) selected.push(entry)
      })

      this.selectedEntries = selected
    },

    goToRoot() {
      this.clearSelection()
      this.loadDir(this.basePath)
    },
    goToPart(ix) {
      this.clearSelection()
      const relativePath = this.breadcrumbParts.slice(0, ix + 1).join('/')
      this.loadDir(this.getAbsolutePath(relativePath))
    },
    goUp() {
      const parts = this.breadcrumbParts.slice(0, -1)
      this.clearSelection()
      const relativePath = parts.length ? parts.join('/') : '.'
      this.loadDir(this.getAbsolutePath(relativePath))
    },
    previousPage() {
      if (this.currentPage > 0) {
        this.currentPage--
        this.loadSearchPage()
      }
    },
    nextPage() {
      if (this.currentPage < this.totalPages - 1) {
        this.currentPage++
        this.loadSearchPage()
      }
    },
    async loadSearchPage() {
      const absolutePath = this.getAbsolutePath(this.currentPath)
      this.loading = true
      this.error = null
      try {
        if (this.isContentSearch) {
          await this.searchContentFiles(this.filter, absolutePath)
        } else {
          await this.searchFilenames(this.filter, absolutePath)
        }
        this.clearSelection()
      } catch (ex) {
        console.error('Error loading search page', ex)
        this.error = `Error loading page ${this.currentPage + 1}`
      } finally {
        this.loading = false
      }
    },
    refresh() {
      this.currentPage = 0
      this.previewErrors = {}
      // The working tree status is repository wide: refreshing the listing is
      // also the moment to pick up the changes made outside the explorer.
      this.loadGitStatus()
      if (this.isSearching) {
        this.performSearch(this.filter)
      } else {
        this.loadDir(this.getAbsolutePath(this.currentPath))
      }
    },

    // ── Backend file events ────────────────────────────────────────────────
    /**
     * A file changed somewhere else: a chat wrote it, the terminal deleted it,
     * another tab renamed it...
     *
     * Only the folder on screen matters: the event is ignored when it belongs to
     * another project, or when the changed file lives deeper in the tree.
     */
    onFileEvent(fileEvent) {
      if (!this.belongsToThisProject(fileEvent)) return
      if (!isDirectoryAffected(this.getAbsolutePath(this.currentPath), fileEvent)) return
      this.scheduleFileEventRefresh()
    },
    /**
     * The event must belong to the project open in this explorer. Projects are
     * matched by id, then by `codx_path`; when the event carries neither, the
     * path itself decides (it has to be inside the project root).
     */
    belongsToThisProject({ projectId, codxPath, filePath }) {
      const project = this.$storex.projects.activeProject
      if (projectId && project?.project_id) return projectId === project.project_id
      if (codxPath && project?.codx_path) return codxPath === project.codx_path
      return !!filePath && filePath.startsWith(`${this.basePath}/`)
    },
    /**
     * Coalesce bursts of events into a single reload: a save emits more than one
     * event and a bulk operation emits one per file.
     *
     * Skipped while a request is in flight or a marquee selection is running —
     * reloading the list then would fight with the user.
     */
    scheduleFileEventRefresh() {
      clearTimeout(this.fileEventRefreshTimer)
      this.fileEventRefreshTimer = setTimeout(() => {
        this.fileEventRefreshTimer = null
        if (this.loading || this.marquee) return
        this.refresh()
      }, FILE_EVENT_REFRESH_DELAY)
    },

    formatSize(size) {
      if (size === null || size === undefined) return ''
      if (size < 1024) return `${size} B`
      if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
      return `${(size / (1024 * 1024)).toFixed(1)} MB`
    },
    formatLastModification(timestamp) {
      if (!timestamp) return '—'
      const modified = moment(timestamp)
      const daysDiff = moment().diff(modified, 'days')
      return daysDiff < 5 ? modified.fromNow() : modified.format('MMM DD, YYYY')
    },
    // ── Git status ─────────────────────────────────────────────────────────
    /**
     * Read the working tree status and index it by absolute path.
     *
     * `git status` is repository wide, so it is read once — on mount, on refresh
     * and after every git action — instead of on each folder change: navigating
     * the tree reuses the same map.
     *
     * The API reports paths relative to the **repository root**, which is the
     * project itself or one of its parents (a checkout living inside a bigger
     * repository), so every entry is translated with `repo_path` first.
     */
    async loadGitStatus() {
      const repo = this.$project?.$api?.repo
      if (!repo?.info) {
        this.clearGitStatus()
        return
      }
      try {
        const info = (await repo.info()) || {}
        const root = this.normalizePath(info.repo_path || info.project_path || this.basePath)
        this.gitRepoRoot = root
        this.gitAvailable = true
        this.gitStatusByPath = this.buildGitStatusMap(info, root)
      } catch (error) {
        // Not a git checkout (or the repository API is unavailable): no badges
        console.debug('Git status is not available for this project', error)
        this.clearGitStatus()
      }
    },
    clearGitStatus() {
      this.gitAvailable = false
      this.gitRepoRoot = null
      this.gitStatusByPath = {}
    },
    /**
     * Build `absolute path -> status` from the repository status payload.
     *
     * The staged list is read first and the unstaged one last, so a file changed
     * in both places shows the working tree status (what is on disk). Each file
     * status is also folded into its parent folders, which therefore show the
     * most significant status of their contents.
     */
    buildGitStatusMap(info, root) {
      const map = {}
      const add = (file, staged) => {
        const relative = this.cleanGitPath(file?.path || file?.file_name)
        if (!relative) return
        const path = this.normalizePath(`${root}/${relative}`)
        const meta = GIT_STATUS_META[this.gitCodeFor(file)] || GIT_STATUS_META.M
        const status = { ...meta, staged, unstaged: !staged }
        map[path] = this.mergeGitStatus(map[path], status, !staged)

        let parent = path.substring(0, path.lastIndexOf('/'))
        while (parent && parent !== root && parent.startsWith(`${root}/`)) {
          map[parent] = this.mergeGitStatus(map[parent], status)
          parent = parent.substring(0, parent.lastIndexOf('/'))
        }
      }
      ;(info.staged || []).forEach(file => add(file, true))
      ;(info.unstaged || []).forEach(file => add(file, false))
      return map
    },
    /**
     * Combine two statuses of the same path.
     *
     * `preferNext` lets the working tree status win the letter when the same
     * file appears in both the staged and the unstaged list; otherwise the most
     * significant code wins (folders). The staged / unstaged flags are always
     * OR-ed so the context menu knows which actions apply.
     */
    mergeGitStatus(current, next, preferNext = false) {
      if (!current) return next
      const base = preferNext || GIT_STATUS_RANK[next.code] > GIT_STATUS_RANK[current.code]
        ? next
        : current
      return {
        ...base,
        staged: current.staged || next.staged,
        unstaged: current.unstaged || next.unstaged
      }
    },
    // Status paths can be quoted and renames carry `old -> new`
    cleanGitPath(path) {
      let value = String(path || '').trim()
      if (value.includes(' -> ')) value = value.split(' -> ').pop()
      return value.replace(/^"|"$/g, '').trim()
    },
    // Status code of an API entry, which exposes either a code or a status name
    gitCodeFor(file) {
      const code = String(file?.code || '').trim()
      if (code) return code
      const codes = {
        added: 'A',
        modified: 'M',
        deleted: 'D',
        renamed: 'R',
        copied: 'C',
        typechange: 'T',
        conflict: 'U',
        untracked: '?'
      }
      return codes[String(file?.status || '').toLowerCase()] || 'M'
    },
    gitStatusForPath(path) {
      return this.gitStatusByPath[this.normalizePath(path)] || null
    },
    gitStatusFor(entry) {
      return this.gitStatusForPath(this.entryPath(entry))
    },
    // Text colour of the entry name: the main colour when the folder already is
    // a codx-junior project, the colour of its git status when the file changed
    // (modified → warning). Folders never take a status colour: theirs
    // aggregates the contents (see buildGitStatusMap).
    nameClassFor(entry) {
      return entryNameClass(entry, this.gitStatusFor(entry))
    },
    nameTitleFor(entry) {
      return entryNameTitle(entry, this.gitStatusFor(entry))
    },
    // Icon rendered before the name: the cubes icon marks the folders that
    // already are a codx-junior projects (it replaces the removed pill).
    projectIconFor(entry) {
      return entryProjectIcon(entry)
    },
    // Path relative to the repository root, as the git API expects it
    toRepoRelativePath(path) {
      const normalized = this.normalizePath(path)
      const root = this.gitRepoRoot
      if (!root) return normalized
      if (normalized === root) return '.'
      if (normalized.startsWith(`${root}/`)) return normalized.substring(root.length + 1)
      return normalized
    },

    onContextMenu(event) {
      // Right clicking the empty area targets the current folder
      this.clearSelection()
      this.contextMenuPosition = {
        x: event.clientX,
        y: event.clientY
      }
      this.contextMenuEntry = null
      this.contextMenuVisible = true
    },
    onEntryContextMenu(event, entry) {
      if (!this.isEntrySelected(entry)) {
        this.clearSelection()
        this.addSelection(entry)
      }
      this.contextMenuPosition = {
        x: event.clientX,
        y: event.clientY
      }
      this.contextMenuEntry = entry
      this.contextMenuVisible = true
    },
    closeContextMenu() {
      this.contextMenuVisible = false
    },
    /**
     * Ask for confirmation using the project's shared <ConfirmDialog> (built on
     * the global <modal>) — same helper every other view already uses, instead
     * of the native `confirm()` or a local dialog copy.
     *
     * Resolves to `true` (confirmed) or `false` (cancelled), so call sites stay
     * linear: `if (!(await this.confirmAction({ ... }))) return`
     */
    confirmAction(options = {}) {
      // Only one confirmation at a time: the previous one counts as cancelled
      this.resolveConfirmation(false)
      return new Promise(resolve => {
        this.confirmRequest = { ...options, resolve }
      })
    },
    // Settle the pending confirmation (no-op when there is none)
    resolveConfirmation(accepted) {
      const request = this.confirmRequest
      this.confirmRequest = null
      if (request?.resolve) request.resolve(accepted)
    },
    handleContextUpload() {
      this.closeContextMenu()
      this.triggerUpload()
    },
    // Opens the native file picker; uploads always go to the folder currently open
    triggerUpload() {
      this.$refs.uploadInput?.click()
    },
    async onUploadInputChange(event) {
      const input = event.target
      try {
        await this.handleFilesUpload(this.getAbsolutePath(this.currentPath), input.files)
      } finally {
        input.value = ''
      }
    },
    // "Upload folder": same picker, but the whole folder tree is recreated
    handleContextUploadFolder() {
      this.closeContextMenu()
      this.$refs.uploadFolderInput?.click()
    },
    async onUploadFolderChange(event) {
      const input = event.target
      try {
        await this.uploadFolderFiles(input.files)
      } finally {
        input.value = ''
      }
    },
    /**
     * Upload a picked folder keeping its subfolders.
     *
     * The browser reports each file's location inside the picked folder through
     * `webkitRelativePath` (`folder/sub/file.txt`). The folders are created first
     * (create_file also creates the missing parents) and every file is then
     * uploaded into its own folder, so the tree lands under the folder being
     * viewed instead of flattening every file into it.
     */
    async uploadFolderFiles(fileList) {
      const files = Array.from(fileList || [])
      if (!files.length) return

      const targetPath = this.getAbsolutePath(this.currentPath)
      const relativeDir = (file) => (file.webkitRelativePath || file.name)
        .split('/')
        .slice(0, -1)
        .join('/')

      const directories = [...new Set(files.map(relativeDir).filter(Boolean))]
        // Parents before children, so a missing parent is never an error
        .sort((a, b) => a.split('/').length - b.split('/').length)

      this.isUploading = true
      this.uploadProgress = 0
      this.uploadProgressBytes = 0
      this.uploadTotalBytes = files.reduce((sum, file) => sum + file.size, 0)
      this.uploadingFileName = `${files.length} file${files.length > 1 ? 's' : ''}`
      this.error = null

      try {
        for (const directory of directories) {
          try {
            await this.$api.files.create(this.normalizePath(`${targetPath}/${directory}`), true)
          } catch (ex) {
            // Already there: the upload below is what matters
          }
        }

        let uploadedBytes = 0
        for (const file of files) {
          const directory = relativeDir(file)
          await this.$api.files.upload(
            file,
            directory ? this.normalizePath(`${targetPath}/${directory}`) : targetPath
          )
          uploadedBytes += file.size
          this.uploadProgressBytes = uploadedBytes
          this.uploadProgress = Math.round((uploadedBytes / (this.uploadTotalBytes || 1)) * 100)
        }

        this.$ui.addNotification({
          text: `Uploaded ${files.length} file${files.length > 1 ? 's' : ''}`
        })
        await this.refresh()
      } catch (error) {
        console.error('Folder upload error', error)
        this.error = `Failed to upload the folder: ${error?.response?.data?.detail || error.message}`
      } finally {
        this.isUploading = false
        this.uploadProgress = 0
        this.uploadProgressBytes = 0
        this.uploadTotalBytes = 0
        this.uploadingFileName = ''
      }
    },
    handleContextCreate({ isDir }) {
      this.closeContextMenu()
      this.createDialogIsDir = isDir
      this.createDialogMode = 'create'
      this.createDialogInitialName = ''
      this.showCreateDialog = true
    },
    /**
     * Open the global "New project" dialog (rendered once in App.vue) started on
     * the folder under the cursor: the selected folder, or the folder being
     * viewed when the menu was opened on the empty area.
     *
     * The dialog owns the creation (name, repository, .codx path, templates), so
     * the explorer only hands the folder over: `$ui.showNewProject({ path })`
     * carries it in `newProject`, and NewProject.vue prefills the location path
     * and the project name from it.
     */
    handleContextCreateProject() {
      this.closeContextMenu()

      // Folder the menu was opened on: the folder under the cursor, or the
      // folder being viewed when the menu was opened on the empty area.
      const folder = this.contextMenuEntry?.is_dir
        ? this.contextMenuEntry
        : this.selectedEntries.find(entry => entry.is_dir)
      const targetPath = folder ? this.entryPath(folder) : this.getAbsolutePath(this.currentPath)

      const existing = (this.$storex.projects.allProjects || [])
        .find(project => this.normalizePath(project.abs_project_path) === this.normalizePath(targetPath))
      if (existing) {
        this.$ui.addNotification({ text: `"${targetPath}" is already the project "${existing.project_name}"` })
        return
      }

      // The dialog is rendered once at the app root (App.vue) and driven by the
      // ui store: `{ path }` prefills the location and the project name with the
      // folder the menu was opened on.
      try {
        this.$storex.ui.showNewProject({ path: targetPath })
      } catch (error) {
        console.error('Error opening the new project dialog', error)
        this.error = `Could not open the new project dialog: ${error.message}`
      }
    },
    // Hide the dialog and forget the mode it was opened with
    closeCreateDialog() {
      this.showCreateDialog = false
      this.createDialogMode = 'create'
      this.createDialogInitialName = ''
    },
    async onCreateDialogSubmit({ name }) {
      this.closeCreateDialog()
      const parentPath = this.getAbsolutePath(this.currentPath)
      const newPath = this.normalizePath(`${parentPath}/${name}`)
      
      try {
        await this.$api.files.create(newPath, this.createDialogIsDir)
        
        if (!this.createDialogIsDir) {
          this.$emit('createFile', {
            path: newPath,
            name: name,
            isNew: true
          })
        } else {
          await this.refresh()
        }
      } catch (error) {
        console.error('Error creating file/folder', error)
        this.error = `Failed to create ${this.createDialogIsDir ? 'folder' : 'file'}: ${error.message}`
      }
    },
    // ── Git actions ─────────────────────────────────────────────────────────
    /**
     * Run a git operation on the selection (or on the folder being viewed when
     * the menu was opened on the empty area), then refresh listing and badges.
     *
     * Paths are sent relative to the repository root, which is what the repo API
     * resolves against; `gitignore` keeps its own handler because the backend
     * takes `{ path, is_dir }` entries instead of a plain path list.
     */
    async handleContextGitAction({ action }) {
      if (action === 'gitignore') {
        await this.handleContextGitignore()
        return
      }
      this.closeContextMenu()

      const repo = this.$project?.$api?.repo
      if (!repo) {
        this.error = 'The repository API is not available'
        return
      }

      const selection = this.selectedEntries.length
        ? this.selectedEntries
        : [{ file_path: this.getAbsolutePath(this.currentPath), is_dir: true }]
      const paths = selection.map(entry => this.toRepoRelativePath(this.entryPath(entry)))
      const count = paths.length

      try {
        if (action === 'stage') {
          await repo.stage(paths)
          this.$ui.addNotification({ text: `Staged ${count} item${count > 1 ? 's' : ''}` })
        } else if (action === 'unstage') {
          await repo.unstage(paths)
          this.$ui.addNotification({ text: `Unstaged ${count} item${count > 1 ? 's' : ''}` })
        } else if (action === 'discard') {
          const accepted = await this.confirmAction({
            title: 'Discard changes',
            message: count === 1
              ? `Roll back "${this.getRelativePath(this.entryPath(selection[0]))}" to its last committed version?`
              : `Roll back ${count} selected items to their last committed version?`,
            hint: 'All the uncommitted changes of these paths are lost.',
            icon: 'fa-rotate-left',
            iconClass: 'text-error',
            confirmLabel: 'Discard changes',
            confirmClass: 'btn-error'
          })
          if (!accepted) return
          await repo.discard(paths)
          this.$ui.addNotification({ text: `Rolled back ${count} item${count > 1 ? 's' : ''}` })
        } else {
          return
        }
        this.clearSelection()
        await this.refresh()
      } catch (error) {
        console.error(`Error running git ${action}`, error)
        this.error = `git ${action} failed: ${error?.response?.data?.detail || error.message}`
      }
    },
    async handleContextRename() {
      this.closeContextMenu()
      if (this.selectedEntries.length !== 1) return
      
      const entry = this.selectedEntries[0]
      // Ask for the new name with the shared dialog, never the native prompt()
      this.renameSourcePath = this.entryPath(entry)
      this.renameSourceName = entry.name
      this.createDialogIsDir = !!entry.is_dir
      this.createDialogMode = 'rename'
      this.createDialogInitialName = entry.name
      this.showCreateDialog = true
    },
    /**
     * Rename submitted by the create dialog (single name field).
     *
     * The dialog replaces the native `prompt()` that used to ask for the name.
     */
    async onRenameDialogSubmit({ name }) {
      const oldPath = this.renameSourcePath
      const oldName = this.renameSourceName
      this.closeCreateDialog()
      if (!oldPath || !name || name === oldName) return

      const newPath = this.normalizePath(`${this.parentFolderPath(oldPath)}/${name}`)

      try {
        await this.$api.files.rename(oldPath, newPath)
        await this.refresh()
      } catch (error) {
        console.error('Error renaming file', error)
        this.error = `Failed to rename: ${error?.response?.data || error.message}`
      }
    },
    // Opens the folder picker for the current selection (one or many entries)
    handleContextMove() {
      this.closeContextMenu()
      if (!this.selectedEntries.length) return
      this.moveSources = this.selectedEntries.map(entry => this.entryPath(entry))
      this.moveDialogMode = 'move'
      this.showMoveDialog = true
    },
    /**
     * Jump to the folder that contains the (first) selected entry.
     *
     * Search results point to files living anywhere in the tree, so this is the
     * quick way back to their location: the explorer loads the parent folder and
     * leaves the entry selected to make the landing obvious.
     */
    async handleContextGoToFolder() {
      this.closeContextMenu()
      const entry = this.selectedEntries[0]
      if (!entry) return

      const targetPath = this.parentFolderPath(this.entryPath(entry))
      this.clearSelection()
      await this.loadDir(targetPath)

      const landed = this.entries.find(item => this.entryPath(item) === this.entryPath(entry))
      if (!landed) return
      this.selectedEntries = [landed]
      this.lastSelectedIndex = this.visibleEntries.indexOf(landed)
    },
    // Folder that contains `path`, never above the project root
    parentFolderPath(path) {
      const normalized = this.normalizePath(path)
      const index = normalized.lastIndexOf('/')
      if (index <= 0) return this.basePath
      const parent = normalized.substring(0, index)
      return parent.startsWith(this.basePath) ? parent : this.basePath
    },
    // Copy the absolute path(s) of the selection to the clipboard
    handleContextCopyPath() {
      this.copySelectedPaths(false)
    },
    // Copy the project relative path(s): `project-name/relative/path`
    handleContextCopyRelativePath() {
      this.copySelectedPaths(true)
    },
    /**
     * Copy one path per line to the clipboard.
     *
     * Uses the current selection, or the folder being viewed when nothing is
     * selected (right click on the empty area).
     */
    copySelectedPaths(relative) {
      this.closeContextMenu()
      const paths = this.selectedEntries.length
        ? this.selectedEntries.map(entry => this.entryPath(entry))
        : [this.getAbsolutePath(this.currentPath)]
      const text = paths
        .map(path => relative ? this.getProjectRelativePath(path) : path)
        .join('\n')

      this.$ui.copyTextToClipboard(text)
      this.$ui.addNotification({
        text: `Copied ${relative ? 'relative' : 'absolute'} path${paths.length > 1 ? 's' : ''}`
      })
    },

    // ── Clipboard: copy / cut / paste / duplicate ───────────────────────────
    /**
     * Remember the selection for a later paste.
     *
     * Nothing is transferred here: the paths stay in `clipboard` until the user
     * pastes them, so a copy survives navigating to another folder.
     */
    setClipboard(mode) {
      const paths = this.selectedEntries.map(entry => this.entryPath(entry))
      if (!paths.length) return
      this.clipboard = { mode, paths }
      this.$ui.addNotification({
        text: `${mode === 'cut' ? 'Cut' : 'Copied'} ${paths.length} item${paths.length > 1 ? 's' : ''}`
      })
    },
    handleContextCopy() {
      this.closeContextMenu()
      this.setClipboard('copy')
    },
    handleContextCut() {
      this.closeContextMenu()
      this.setClipboard('cut')
    },
    clearClipboard() {
      this.clipboard = null
    },
    // Context menu / banner "Paste": the destination is the folder being viewed
    handleContextPaste() {
      this.closeContextMenu()
      this.pasteSelection()
    },
    async pasteSelection() {
      const clipboard = this.clipboard
      if (!clipboard?.paths?.length) return

      const target = this.getAbsolutePath(this.currentPath)
      const targetPath = this.normalizePath(target)
      const mode = clipboard.mode === 'cut' ? 'move' : 'copy'
      // Cutting and pasting inside the same folder has nothing to move
      const paths = mode === 'move'
        ? clipboard.paths.filter(path => this.normalizePath(this.parentFolderPath(path)) !== targetPath)
        : clipboard.paths
      if (!paths.length) {
        this.$ui.addNotification({ text: 'The items are already in this folder' })
        this.clearClipboard()
        return
      }
      const result = await this.transferEntries(paths, target, { mode })
      // A cut clipboard is consumed once the move went through; a copy stays
      // available so the same selection can be pasted into several folders.
      if (mode === 'move' && result) this.clearClipboard()
      if (!result) return
      this.clearSelection()
      await this.refresh()
    },
    // "Duplicate": copy the selection into the folder being viewed; a taken
    // name is numbered by the backend ("notes (1).md")
    async handleContextDuplicate() {
      this.closeContextMenu()
      if (!this.selectedEntries.length) return
      const sources = this.selectedEntries.map(entry => this.entryPath(entry))
      const result = await this.transferEntries(
        sources,
        this.getAbsolutePath(this.currentPath),
        { mode: 'copy' }
      )
      if (!result) return
      this.clearSelection()
      await this.refresh()
    },
    // "Copy to…": same folder picker as Move, in copy mode
    handleContextCopyTo() {
      this.closeContextMenu()
      if (!this.selectedEntries.length) return
      this.moveSources = this.selectedEntries.map(entry => this.entryPath(entry))
      this.moveDialogMode = 'copy'
      this.showMoveDialog = true
    },
    /**
     * Copy or move a list of paths into `targetDir`, asking before overwriting.
     *
     * Copies never clash: the backend numbers a taken destination
     * (`notes (1).md`), so pasting the same file twice keeps both. A move
     * reports the clashing names in `conflicts` (HTTP 200) and the batch is
     * retried with `overwrite=true` once the user confirms in the dialog.
     *
     * @param {string[]} sources - Paths to transfer.
     * @param {string} targetDir - Destination folder.
     * @param {Object} [options] - Options.
     * @param {string} [options.mode] - 'copy' (default) or 'move'.
     * @param {string} [options.nameSuffix] - Suffix added to the copied names.
     * @returns {Promise<Object|null>} The backend result, null on failure.
     */
    async transferEntries(sources, targetDir, { mode = 'copy', nameSuffix = '' } = {}) {
      const paths = (sources || []).filter(Boolean)
      if (!paths.length) return null

      const isMove = mode === 'move'
      const verb = isMove ? 'Moved' : 'Copied'
      const send = (overwrite) => isMove
        ? this.$api.files.moveMany(paths, targetDir, { overwrite })
        : this.$api.files.copy(paths, targetDir, { overwrite, nameSuffix })

      this.error = null
      try {
        let result = await send(false)

        const conflicts = result?.conflicts || []
        if (conflicts.length) {
          const accepted = await this.confirmAction({
            title: 'Overwrite items?',
            message: `${conflicts.length} item${conflicts.length > 1 ? 's' : ''} in the destination folder ${conflicts.length > 1 ? 'have' : 'has'} the same name${conflicts.length > 1 ? 's' : ''}.`,
            hint: 'The existing items are replaced and cannot be recovered.',
            icon: 'fa-triangle-exclamation',
            iconClass: 'text-warning',
            confirmLabel: 'Overwrite',
            confirmClass: 'btn-warning'
          })
          if (!accepted) {
            this.$ui.addNotification({
              text: `Skipped ${conflicts.length} existing item${conflicts.length > 1 ? 's' : ''}`
            })
            return result
          }
          result = await send(true)
        }

        const done = (result?.items || []).length
        const failed = (result?.failed || []).length
        this.$ui.addNotification({
          text: `${verb} ${done} item${done === 1 ? '' : 's'} to ${this.relativeFolderLabel(targetDir)}`
        })
        if (failed) {
          this.error = `Could not transfer ${failed} item${failed > 1 ? 's' : ''}`
        }
        return result
      } catch (error) {
        console.error(`Error ${isMove ? 'moving' : 'copying'} files`, error)
        this.error = `Failed to ${isMove ? 'move' : 'copy'} items: ${error?.response?.data?.detail || error.message}`
        return null
      }
    },
    // `/src/components` style label of a folder, for the notifications
    relativeFolderLabel(path) {
      const relative = this.getRelativePath(path)
      return relative === '.' ? '/' : `/${relative}`
    },
    // `/src/main.js` style label of a file, for the notifications
    relativePathLabel(path) {
      const relative = this.getRelativePath(path)
      return relative === '.' ? path : `/${relative}`
    },

    // ── Archives ────────────────────────────────────────────────────────────
    /**
     * Compress the selection into an archive created next to it.
     *
     * The format comes from the Compress submenu (zip / tar.gz / tar) and the
     * name is derived by the backend, so the archive lands beside the entries.
     */
    async handleContextCompress({ format }) {
      this.closeContextMenu()
      const sources = this.selectedEntries.map(entry => this.entryPath(entry))
      if (!sources.length) return

      try {
        const result = await this.$api.files.archive(sources, { format })
        this.$ui.addNotification({
          text: `Created ${this.relativePathLabel(result.abs_archive_path || result.archive_path)}`
        })
        this.clearSelection()
        await this.refresh()
      } catch (error) {
        if (error?.response?.status === 409) {
          const accepted = await this.confirmAction({
            title: 'Overwrite archive?',
            message: 'An archive with the same name already exists in this folder.',
            hint: 'The existing archive is replaced.',
            icon: 'fa-triangle-exclamation',
            iconClass: 'text-warning',
            confirmLabel: 'Overwrite',
            confirmClass: 'btn-warning'
          })
          if (!accepted) return
          try {
            const result = await this.$api.files.archive(sources, { format, overwrite: true })
            this.$ui.addNotification({
              text: `Created ${this.relativePathLabel(result.abs_archive_path || result.archive_path)}`
            })
            this.clearSelection()
            await this.refresh()
          } catch (retryError) {
            console.error('Error creating archive', retryError)
            this.error = `Failed to compress: ${retryError?.response?.data?.detail || retryError.message}`
          }
          return
        }
        console.error('Error creating archive', error)
        this.error = `Failed to compress: ${error?.response?.data?.detail || error.message}`
      }
    },
    /**
     * Extract the selected archive.
     *
     * `here`      → the archive's own folder.
     * `folder`    → a sibling folder named after the archive (`dist.zip` → `dist`).
     *
     * A destination that already holds entries answers 409: the user is asked
     * once and the extraction is retried with `overwrite=true`.
     */
    async handleContextExtract({ mode }) {
      this.closeContextMenu()
      const entry = this.selectedEntries[0]
      if (!entry || entry.is_dir) return

      const archivePath = this.entryPath(entry)
      const archiveFolder = this.parentFolderPath(archivePath)
      const targetDir = mode === 'folder'
        ? this.normalizePath(`${archiveFolder}/${this.archiveBaseName(entry.name)}`)
        : archiveFolder

      try {
        if (mode === 'folder') {
          try {
            await this.$api.files.create(targetDir, true)
          } catch (ex) {
            // Folder already exists: extracting into it is the intent anyway
          }
        }

        let result = await this.$api.files.extract(archivePath, { targetDir })
        if (result?.failed || result?.conflicts) {
          const accepted = await this.confirmAction({
            title: 'Overwrite extracted files?',
            message: 'The destination folder already contains files from this archive.',
            hint: 'Existing files are replaced.',
            icon: 'fa-triangle-exclamation',
            iconClass: 'text-warning',
            confirmLabel: 'Overwrite',
            confirmClass: 'btn-warning'
          })
          if (!accepted) return
          result = await this.$api.files.extract(archivePath, { targetDir, overwrite: true })
        }

        const count = result?.extracted ?? 0
        this.$ui.addNotification({
          text: `Extracted ${count} entr${count === 1 ? 'y' : 'ies'} into ${this.relativeFolderLabel(result?.abs_target_dir || targetDir)}`
        })
        this.clearSelection()
        await this.refresh()
      } catch (error) {
        if (error?.response?.status === 409) {
          const accepted = await this.confirmAction({
            title: 'Overwrite extracted files?',
            message: 'Some entries of this archive already exist in the destination folder.',
            hint: 'Existing files are replaced.',
            icon: 'fa-triangle-exclamation',
            iconClass: 'text-warning',
            confirmLabel: 'Overwrite',
            confirmClass: 'btn-warning'
          })
          if (!accepted) return
          try {
            const result = await this.$api.files.extract(archivePath, { targetDir, overwrite: true })
            this.$ui.addNotification({ text: `Extracted ${result.extracted} entries` })
            this.clearSelection()
            await this.refresh()
          } catch (retryError) {
            console.error('Error extracting archive', retryError)
            this.error = `Failed to extract: ${retryError?.response?.data?.detail || retryError.message}`
          }
          return
        }
        console.error('Error extracting archive', error)
        this.error = `Failed to extract: ${error?.response?.data?.detail || error.message}`
      }
    },
    // Download the selected file through the streaming endpoint
    handleContextDownload() {
      this.closeContextMenu()
      const entry = this.selectedEntries[0]
      if (!entry || entry.is_dir) return

      const link = document.createElement('a')
      link.href = this.$api.files.getFileDownloadUrl(this.entryPath(entry))
      link.download = entry.name
      link.rel = 'noopener'
      document.body.appendChild(link)
      link.click()
      link.remove()
    },
    /**
     * Append the selected files/folders (or the current folder) to `.gitignore`.
     *
     * The backend anchors each pattern at the checkout root and skips patterns
     * that are already present, so clicking this action twice is harmless.
     */
    async handleContextGitignore() {
      this.closeContextMenu()
      const entries = this.selectedEntries.length
        ? this.selectedEntries.map(entry => ({
            path: this.entryPath(entry),
            is_dir: !!entry.is_dir
          }))
        : [{ path: this.getAbsolutePath(this.currentPath), is_dir: true }]
      try {
        if (!this.$api?.repo?.addToGitignore) {
          throw new Error('The repository API is not available')
        }
        const result = await this.$api.repo.addToGitignore(entries)
        const added = result?.added || []
        this.$ui.addNotification({
          text: added.length
            ? `Added to .gitignore: ${added.join(', ')}`
            : 'Already ignored (no duplicate added)'
        })
      } catch (error) {
        console.error('Error adding to .gitignore', error)
        this.error = `Failed to update .gitignore: ${error?.response?.data?.detail || error.message}`
      }
    },
    async onMoveConfirm(targetPath) {
      this.showMoveDialog = false
      const sources = this.moveSources
      const mode = this.moveDialogMode
      this.moveSources = []
      this.moveDialogMode = 'move'
      if (mode === 'copy') {
        await this.transferEntries(sources, targetPath, { mode: 'copy' })
        return
      }
      await this.moveEntries(sources, targetPath)
    },
    /**
     * Move the given paths into `targetDir`.
     *
     * No-op moves (already inside the folder), moves into itself and moves that
     * would clash with an existing name are filtered out before calling the API.
     */
    async moveEntries(sources, targetDir) {
      const target = this.normalizePath(targetDir) || '/'
      const paths = [...new Set((sources || []).filter(Boolean))].filter(source => {
        const parent = source.substring(0, source.lastIndexOf('/')) || '/'
        if (parent === target || source === target) return false
        return !target.startsWith(`${source}/`)
      })

      if (!paths.length) return

      this.error = null
      try {
        const listing = await this.$api.files.list(target)
        const existing = new Set((listing.files || []).map(file => file.name))
        const clashes = paths
          .map(source => source.split('/').filter(Boolean).pop())
          .filter(name => existing.has(name))

        if (clashes.length) {
          this.error = `Target folder already contains: ${clashes.join(', ')}`
          return
        }

        await this.$api.files.move(paths, target)
        this.$ui.addNotification({
          text: `Moved ${paths.length} item${paths.length > 1 ? 's' : ''} to ${this.getRelativePath(target) === '.' ? '/' : '/' + this.getRelativePath(target)}`
        })
        this.clearSelection()
        await this.refresh()
      } catch (error) {
        console.error('Error moving files', error)
        this.error = `Failed to move items: ${error.message}`
      }
    },
    // Paths carried by the current internal drag (multi-select aware)
    draggedSources() {
      if (!this.draggedEntry) return []
      const entries = this.isEntrySelected(this.draggedEntry) && this.selectedEntries.length > 1
        ? this.selectedEntries
        : [this.draggedEntry]
      return entries.map(entry => this.entryPath(entry))
    },
    async moveDraggedTo(targetDir) {
      const sources = this.draggedSources()
      this.draggedEntry = null
      this.isDragOverBlank = false
      this.isDragOverFolder = null
      await this.moveEntries(sources, targetDir)
    },
    async handleContextDelete() {
      this.closeContextMenu()
      if (this.selectedEntries.length === 0) return

      const count = this.selectedEntries.length
      const accepted = await this.confirmAction({
        title: count === 1 ? 'Delete item' : 'Delete items',
        message: count === 1
          ? `Delete "${this.selectedEntries[0].name}"?`
          : `Delete ${count} selected items?`,
        details: this.selectedEntries.map(entry => this.getProjectRelativePath(this.entryPath(entry))),
        hint: 'This cannot be undone.',
        icon: 'fa-trash',
        iconClass: 'text-error',
        confirmLabel: count === 1 ? 'Delete' : `Delete ${count} items`,
        confirmClass: 'btn-error'
      })
      if (!accepted) return

      try {
        for (const entry of this.selectedEntries) {
          await this.$api.files.delete(this.entryPath(entry))
        }
        await this.refresh()
      } catch (error) {
        console.error('Error deleting files', error)
        this.error = `Failed to delete items: ${error.message}`
      }
    },
    onDragStart(event, entry) {
      this.draggedEntry = entry
      const filesToDrag = this.isEntrySelected(entry) && this.selectedEntries.length > 1
        ? this.selectedEntries
        : [entry]

      const plainTextPaths = filesToDrag.map(e => this.entryPath(e)).join('\n')
      event.dataTransfer.setData('text/plain', plainTextPaths)

      const fileData = JSON.stringify({
        source: 'file-explorer',
        files: filesToDrag.map(e => ({
          path: this.entryPath(e),
          name: e.name,
          is_dir: e.is_dir
        }))
      })
      event.dataTransfer.setData('application/x-file-list-json', fileData)
    },
    onDragEnd() {
      this.draggedEntry = null
      this.isDragOverBlank = false
      this.isDragOverFolder = null
    },
    onDragOver(event) {
      event.dataTransfer.dropEffect = this.draggedEntry ? 'move' : 'copy'
      this.isDragOverBlank = true
    },
    onDragLeave(event) {
      if (event.target === event.currentTarget) {
        this.isDragOverBlank = false
      }
    },
    onDragOverEntry(event, entry) {
      if (!entry.is_dir) return
      // Internal drag: moving entries into a folder of the same explorer
      event.dataTransfer.dropEffect = this.draggedEntry ? 'move' : 'copy'
      this.isDragOverFolder = this.entryPath(entry)
    },
    onDragLeaveEntry() {
      this.isDragOverFolder = null
    },
    async onDrop(event) {
      this.isDragOverBlank = false

      // Internal drag dropped on the empty area: move into the folder being viewed
      if (this.draggedEntry) {
        await this.moveDraggedTo(this.getAbsolutePath(this.currentPath))
        return
      }

      const files = event.dataTransfer.files
      if (files.length === 0) return
      
      const targetPath = this.getAbsolutePath(this.currentPath)
      await this.handleFilesUpload(targetPath, files)
    },
    async onDropEntry(event, entry) {
      this.isDragOverFolder = null
      if (!entry.is_dir) return

      // Internal drag dropped on a folder: move the dragged entries there
      if (this.draggedEntry) {
        await this.moveDraggedTo(this.entryPath(entry))
        return
      }

      const files = event.dataTransfer.files
      if (files.length === 0) return
      
      const targetPath = this.entryPath(entry)
      await this.handleFilesUpload(targetPath, files)
    },
    async handleFilesUpload(targetPath, fileList) {
      if (!fileList || fileList.length === 0) return
      
      this.isUploading = true
      this.uploadProgress = 0
      this.uploadProgressBytes = 0
      this.uploadTotalBytes = 0
      this.error = null
      
      try {
        const files = Array.from(fileList)
        
        this.uploadTotalBytes = files.reduce((sum, f) => sum + f.size, 0)
        this.uploadingFileName = files.length === 1 ? files[0].name : `${files.length} files`
        
        await Promise.all(
          files.map(file => this.$api.files.upload(file, targetPath)))
        
        await this.refresh()
      } catch (error) {
        console.error('Upload error:', error)
        this.error = `Failed to upload: ${error.message}`
      } finally {
        this.isUploading = false
        this.uploadProgress = 0
        this.uploadProgressBytes = 0
        this.uploadTotalBytes = 0
      }
    }
  }
}
</script>