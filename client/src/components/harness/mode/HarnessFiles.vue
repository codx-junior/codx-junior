<script setup>
/**
 * Changed-files block of a harness session (DSH "Edited N files +X -Y").
 *
 * Paths come from the session API: the diff of the task worktree when the run
 * used one, otherwise the session's write-tool arguments. The block also shows
 * the branch the harness is working with, plus the git actions of the session:
 * review the diff in the Git view or merge the worktree (the merge merges the
 * task branch and removes the worktree; conflicts are reported to the user
 * instead of being guessed).
 */
import { computed } from 'vue'


const props = defineProps({
  files: { type: Array, default: () => [] },
  // Branch the harness is working with: the task branch of the worktree, or
  // the ticket branch when the session runs in the project checkout.
  branch: { type: String, default: '' },
  workspace: { type: Object, default: null },
  diff: { type: Object, default: null },
  merging: { type: Boolean, default: false },
  mergeResult: { type: Object, default: null }
})

const emit = defineEmits(['view-diff', 'merge'])

const summary = computed(() => {
  const count = props.files.length
  if (!count) return 'No files changed'
  return `Edited ${count} file${count === 1 ? '' : 's'}`
})
const branch = computed(() =>
  props.branch || props.workspace?.branch || props.diff?.branch || ''
)
// Only a worktree can be merged: a session running in the checkout already
// leaves its changes in the working tree.
const worktreeBranch = computed(() => props.workspace?.branch || '')
const canMerge = computed(() => !!props.workspace?.path && !!worktreeBranch.value)
const additions = computed(() =>
  props.files.reduce((total, file) => total + (Number(file.additions) || 0), 0)
)
const deletions = computed(() =>
  props.files.reduce((total, file) => total + (Number(file.deletions) || 0), 0)
)

function statusIcon(status) {
  if (status === 'added') return 'fa-solid fa-plus text-success'
  if (status === 'deleted') return 'fa-solid fa-minus text-error'
  if (status === 'renamed') return 'fa-solid fa-arrow-right-arrow-left text-info'
  return 'fa-solid fa-pen text-warning'
}
</script>

<template>
  <div class="rounded-xl border border-base-content/10 bg-base-200/40 overflow-hidden">
    <div class="flex items-center gap-2 px-3 py-2">
      <i class="fa-solid fa-code-compare text-base-content/50 text-xs"></i>
      <span class="text-xs font-semibold">{{ summary }}</span>
      <span v-if="branch" class="badge badge-ghost badge-xs font-mono truncate max-w-48" :title="branch">
        <i class="fa-solid fa-code-branch text-[9px] mr-1"></i>{{ branch }}
      </span>
      <span class="grow"></span>
      <span v-if="additions" class="text-[11px] text-success tabular-nums">+{{ additions }}</span>
      <span v-if="deletions" class="text-[11px] text-error tabular-nums">-{{ deletions }}</span>
    </div>

    <div v-if="files.length" class="border-t border-base-content/10 divide-y divide-base-content/5 max-h-64 overflow-y-auto">
      <div
        v-for="file in files"
        :key="file.path"
        class="w-full flex items-center gap-2 px-3 py-1.5 text-left"
        :title="file.path"
      >
        <i :class="[statusIcon(file.status), 'w-3 text-center text-[10px] shrink-0']"></i>
        <span class="font-mono text-[11px] truncate min-w-0">{{ file.path }}</span>
        <span class="grow"></span>
        <span v-if="file.additions" class="text-[10px] text-success/80 tabular-nums shrink-0">+{{ file.additions }}</span>
        <span v-if="file.deletions" class="text-[10px] text-error/80 tabular-nums shrink-0">-{{ file.deletions }}</span>
      </div>
    </div>
    <p v-else class="border-t border-base-content/10 px-3 py-2 text-[11px] text-base-content/40">
      No files changed yet.
    </p>

    <!-- Git actions of the session: review the diff or merge the worktree. -->
    <div class="flex flex-wrap items-center gap-2 border-t border-base-content/10 px-3 py-2">
      <button
        type="button"
        class="btn btn-xs btn-ghost gap-1"
        title="Review the session diff in the Git view"
        @click="emit('view-diff')"
      >
        <i class="fa-solid fa-code-compare text-[10px]"></i>
        <span>View diff</span>
      </button>
      <button
        v-if="canMerge"
        type="button"
        class="btn btn-xs btn-ghost gap-1"
        :disabled="merging"
        :title="`Merge ${worktreeBranch} and remove the task worktree (the branch is kept)`"
        @click="emit('merge')"
      >
        <i class="fa-solid fa-code-merge text-[10px]" :class="{ 'animate-pulse': merging }"></i>
        <span>{{ merging ? 'Merging…' : 'Merge' }}</span>
      </button>
      <span class="grow"></span>
      <span v-if="mergeResult?.status === 'merged'" class="text-[11px] text-success truncate max-w-full">
        <i class="fa-solid fa-circle-check mr-1"></i>{{ mergeResult.message }}
      </span>
      <span v-else-if="mergeResult?.status === 'conflict'" class="text-[11px] text-warning truncate max-w-full">
        <i class="fa-solid fa-triangle-exclamation mr-1"></i>{{ mergeResult.message }}
      </span>
    </div>
  </div>
</template>
