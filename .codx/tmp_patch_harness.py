"""One-shot patch for the harness ticket (temporary script, deleted after use)."""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
results = []


def patch(rel, changes):
    path = os.path.join(ROOT, rel)
    with io.open(path, encoding="utf-8") as fh:
        text = fh.read()
    original = text
    for search, replace in changes:
        count = text.count(search)
        if count != 1:
            raise SystemExit(f"{rel}: pattern found {count} times: {search[:70]!r}")
        text = text.replace(search, replace)
    if text != original:
        with io.open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    results.append(f"patched {rel}")


# ---------------------------------------------------------------- api/harness.py
SCHEDULER = '''#: Background turns started by the harness API. Keeping a reference prevents
#: asyncio from garbage-collecting a task that is still running.
_SESSION_TASKS: set = set()

#: One runner per session: ``{"task", "pending"}``. A turn is single-flight per
#: session, so a message posted while the session is working is processed AFTER
#: the running turn instead of racing it in a second concurrent turn.
_SESSION_RUNNERS: Dict[str, Dict[str, Any]] = {}


async def _drain_session_turns(
    service: Any, session_id: str, chat_session: Any
) -> None:
    """
    Run the turns of one session one after the other.

    The loop keeps the session single-flight: every message appended while a
    turn runs raises the ``pending`` flag, and as soon as the turn finishes the
    next turn starts with the queued messages already in the chat, so nothing
    the user wrote is dropped nor processed concurrently.
    """
    while True:
        try:
            await service.run_turn(session_id, chat_session)
        finally:
            entry = _SESSION_RUNNERS.get(session_id) or {}
            if not entry.get("pending"):
                break
            entry["pending"] = False


def _schedule_session_turn(request: Request, session_id: str) -> bool:
    """
    Start the first/next turn of a harness session in the background.

    The turn is executed by :meth:`HarnessSessionService.run_turn`, which uses
    the same ``ChatEngine.chat_with_project`` the ``codx-junior-chat`` socket
    handler reaches (in the task worktree when isolation is available), so
    streaming, cancellation, crash recovery and the chat events are identical.
    The HTTP request returns immediately; the client follows the chat socket /
    harness session endpoint.

    A session is single-flight: when a turn is already running the new message
    is queued and the running runner processes it when it finishes.

    Args:
        request: The FastAPI request (it owns the codx-junior session).
        session_id: Chat id of the harness session.

    Returns:
        True when the turn was scheduled or queued for the running runner.
    """
    running = _SESSION_RUNNERS.get(session_id)
    if running is not None:
        running["pending"] = True
        return True

    chat_session = _session(request)
    try:
        from codx.junior.harness.sessions import HarnessSessionService

        service = HarnessSessionService(
            settings=chat_session.settings,
            chat_manager=chat_session.get_chat_manager(),
            user=getattr(getattr(chat_session, "user", None), "username", "") or "harness",
        )
        task = asyncio.create_task(
            _drain_session_turns(service, session_id, chat_session),
            name=f"harness-session-{session_id}",
        )
    except Exception as ex:  # pragma: no cover - defensive
        logger.warning("Harness session: could not start turn %s: %s", session_id, ex)
        return False

    _SESSION_RUNNERS[session_id] = {"task": task, "pending": False}
    _SESSION_TASKS.add(task)

    def _done(completed: Any) -> None:
        _SESSION_TASKS.discard(completed)
        entry = _SESSION_RUNNERS.get(session_id)
        if entry is not None and entry.get("task") is completed:
            _SESSION_RUNNERS.pop(session_id, None)
        try:
            completed.result()
        except asyncio.CancelledError:  # pragma: no cover - normal stop
            logger.info("Harness session turn %s was cancelled", session_id)
        except Exception:  # pragma: no cover - logged, never crashes the API
            logger.exception("Harness session turn %s failed", session_id)

    task.add_done_callback(_done)
    return True
'''

patch(
    "api/codx/junior/api/harness.py",
    [
        (
            "#: Background turns started by the harness API. Keeping a reference prevents\n"
            "#: asyncio from garbage-collecting a task that is still running.\n"
            "_SESSION_TASKS: set = set()\n",
            SCHEDULER,
        ),
        (
            "class HarnessSessionArchiveRequest(BaseModel):",
            '''class HarnessSessionMergeRequest(BaseModel):
    """Body of ``POST /api/harness/sessions/{session_id}/merge``."""

    message: Optional[str] = Field(
        default=None, description="Merge commit message (a default is used when empty)."
    )


@router.post("/harness/sessions/{session_id}/merge")
def harness_session_merge(
    request: Request,
    session_id: str,
    payload: Optional[HarnessSessionMergeRequest] = None,
) -> Dict[str, Any]:
    """
    Merge the session worktree into its base branch and remove the worktree.

    Exactly two side effects: the task branch of the session is merged
    (``--no-ff``) into the branch it was cut from, and the task worktree is
    removed. The branch is kept and nothing is pushed. When git cannot merge
    automatically the conflicting files are returned with ``status="conflict"``,
    the merge is aborted and the worktree stays, so the user (or the assistant)
    resolves the conflicts and merges again.
    """
    from codx.junior.harness.sessions import HarnessSessionError

    service = _harness_session_service(request)
    try:
        return service.merge(
            session_id, message=(payload.message if payload else "") or ""
        )
    except HarnessSessionError as ex:
        raise HTTPException(status_code=400, detail=str(ex)) from ex
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Harness session merge failed: %s", ex)
        raise HTTPException(status_code=500, detail=str(ex)) from ex


class HarnessSessionArchiveRequest(BaseModel):''',
        ),
    ],
)

# ------------------------------------------------- chat_engine.py (no warning)
engine_rel = "api/codx/junior/chat/chat_engine.py"
engine_path = os.path.join(ROOT, engine_rel)
with io.open(engine_path, encoding="utf-8") as fh:
    lines = fh.readlines()
start = next(
    i for i, line in enumerate(lines)
    if "Profiles that do not pin a model inherit the project default" in line
)
end = None
for i in range(start, min(start + 60, len(lines))):
    if lines[i].strip() == 'model_warning["message"],':
        # the closing parenthesis of logger.warning(...) is the next line
        end = i + 1
        while end < len(lines) and lines[end].strip() != ")":
            end += 1
        break
if end is None:
    raise SystemExit("chat_engine: model warning block not found")
lines[start:end + 1] = [
    "            # Profiles that do not pin a model inherit the project default.\n",
    "            # The fallback is silent by design: no warning banner is stamped\n",
    "            # on the response nor logged as a chat event.\n",
]
with io.open(engine_path, "w", encoding="utf-8") as fh:
    fh.writelines(lines)
results.append(f"patched {engine_rel}")

# ------------------------------------------------------- client: model warning
patch(
    "client/src/components/chat/ChatMessageEvents.vue",
    [
        (
            """      // 2. Model fallback: the active profiles did not pin a model, so the
      //    turn used the project default. The server records it on the
      //    message (meta_data.model_warning) with the profile names, so the
      //    user can review and pin a model instead of the fallback being
      //    silent.
      const modelWarning = message?.meta_data?.model_warning
      if (modelWarning?.message) {
        return {
          class: 'bg-warning/10 text-warning',
          icon: 'fa-solid fa-triangle-exclamation',
          title: 'Using the default model',
          detail: modelWarning.message
        }
      }

""",
            "",
        ),
        ("      // 3. The turn is over: report HOW it ended, errors first.",
         "      // 2. The turn is over: report HOW it ended, errors first."),
        ("      // 4. Agile target: the turn is NEVER stopped by the clock",
         "      // 3. Agile target: the turn is NEVER stopped by the clock"),
    ],
)

# --------------------------------------------------- client: harnessSteps model
steps_path = os.path.join(ROOT, "client/src/utils/harnessSteps.js")
with io.open(steps_path, encoding="utf-8") as fh:
    steps = fh.read()
steps = re.sub(
    r"  // The model fallback warning is stamped on the assistant response by the\n"
    r"(?:.*?\n)*?    \.find\(warning => warning && warning\.message\) \|\| null\n",
    "",
    steps,
)
steps = re.sub(r"^[ \t]*modelWarning,\n", "", steps, flags=re.M)
steps = re.sub(r"^[ \t]*modelWarning: ?[^\n]*\n", "", steps, flags=re.M)
with io.open(steps_path, "w", encoding="utf-8") as fh:
    fh.write(steps)
results.append("patched client/src/utils/harnessSteps.js")

# ------------------------------------------------ client: HarnessSessionView
patch(
    "client/src/components/harness/mode/HarnessSessionView.vue",
    [
        (
            """// The model fallback warning is stamped on the assistant response by the turn
// engine. Surface it once, at the top of the transcript.
const modelWarning = computed(() => {
  const assistants = [...messages.value].reverse().filter(message => message.role === 'assistant')
  return assistants
    .map(message => message?.meta_data?.model_warning)
    .find(warning => warning && warning.message) || null
})

""",
            "",
        ),
        (
            """        <div v-if="modelWarning?.message" class="alert alert-warning text-xs py-2 mb-3 items-start">
          <i class="fa-solid fa-triangle-exclamation mt-0.5"></i>
          <div class="min-w-0">
            <div class="font-semibold">Using the default model</div>
            <div class="opacity-80 break-words">{{ modelWarning.message }}</div>
          </div>
        </div>

""",
            "",
        ),
        (
            """  // Effort tier selected for the NEXT turn (`standard` / `deep`). It is
  // reachable from the session header, not only from the new-session composer.
  mode: { type: String, default: 'standard' }
})""",
            """  // Effort tier selected for the NEXT turn (`standard` / `deep`). It is
  // reachable from the session header, not only from the new-session composer.
  mode: { type: String, default: 'standard' },
  // Git actions of the changed-files block: a merge is in flight / its outcome.
  merging: { type: Boolean, default: false },
  mergeResult: { type: Object, default: null }
})""",
        ),
        ("  'open-git',\n  'open-diagnostics',", "  'open-git',\n  'merge',\n  'open-diagnostics',"),
        (
            """  if ((!text && !attachments.length) || props.busy || live.value) return""",
            """  // A running turn never blocks the composer: the message is appended and the
  // runner processes it as soon as the current turn finishes.
  if (!text && !attachments.length) return""",
        ),
        (
            """        <HarnessFiles
          v-if="detail"
          :files="files"
          :workspace="detail.workspace"
          :diff="detail.diff"
          class="mt-4"
        />""",
            """        <HarnessFiles
          v-if="detail"
          :files="files"
          :branch="sessionBranch"
          :workspace="detail.workspace"
          :diff="detail.diff"
          :merging="merging"
          :merge-result="mergeResult"
          class="mt-4"
          @view-diff="emit('open-git')"
          @merge="emit('merge')"
        />""",
        ),
        (
            """          :waiting="processing || loading\"""",
            """          :waiting="loading\"""",
        ),
    ],
)

# ------------------------------------------------------- client: HarnessFiles
harness_files = '''<script setup>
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
'''
with io.open(
    os.path.join(ROOT, "client/src/components/harness/mode/HarnessFiles.vue"),
    "w",
    encoding="utf-8",
) as fh:
    fh.write(harness_files)
results.append("rewrote client/src/components/harness/mode/HarnessFiles.vue")

# ------------------------------------------------------- client: harness API
patch(
    "client/src/api/modules/harness.js",
    [
        (
            """  /** Append a follow-up message; the API schedules its turn. */
  promptSession(sessionId, payload = {}) {
    return API.post(
      `/api/harness/sessions/${encodeURIComponent(sessionId)}/prompt`,
      payload
    )
  }
})""",
            """  /**
   * Append a follow-up message; the API schedules its turn.
   *
   * A message sent while the session is working is queued: the API keeps one
   * runner per session and processes the queued messages when the running turn
   * finishes.
   */
  promptSession(sessionId, payload = {}) {
    return API.post(
      `/api/harness/sessions/${encodeURIComponent(sessionId)}/prompt`,
      payload
    )
  },

  /**
   * Merge the session worktree into its base branch and remove the worktree.
   *
   * Only the worktree is merged and removed (`worktree` workspace sessions):
   * the task branch is kept and nothing is pushed. A conflict is returned as
   * `{status: 'conflict', conflicts: [...], message}` with the worktree intact,
   * so it can be resolved and merged again.
   */
  mergeSession(sessionId, payload = {}) {
    return API.post(
      `/api/harness/sessions/${encodeURIComponent(sessionId)}/merge`,
      payload
    )
  }
})""",
        )
    ],
)

# ------------------------------------------------------------ client: store
patch(
    "client/src/store/harness.js",
    [
        (
            """      commit('setDetail', detail)
      if (detail?.chat?.id && $storex.chats?.registerChatDocument) {
        $storex.chats.registerChatDocument(detail.chat)
      }
      return detail
    },
""",
            """      commit('setDetail', detail)
      if (detail?.chat?.id && $storex.chats?.registerChatDocument) {
        $storex.chats.registerChatDocument(detail.chat)
      }
      return detail
    },

    /**
     * Merge the session worktree into its base branch and remove the worktree.
     *
     * The action has exactly those two side effects: the task branch is merged
     * and the worktree deleted. A conflict comes back as
     * `{status: 'conflict', conflicts: [...], message}` with the worktree kept,
     * so the user (or the assistant) resolves it and merges again.
     *
     * @param {object} payload - { id }
     * @returns {Promise<object|null>} The merge result.
     */
    async mergeSession({ commit }, { id } = {}) {
      const api = harnessApi()
      if (!api?.harness?.mergeSession) throw new Error('Harness API is not available')
      const result = await api.harness.mergeSession(id)
      commit('setError', null)
      return result
    },
""",
        )
    ],
)

# ------------------------------------------------------- client: HarnessModeView
patch(
    "client/src/views/HarnessModeView.vue",
    [
        (
            "const busy = ref(false)",
            "const busy = ref(false)\nconst merging = ref(false)\nconst mergeResult = ref(null)",
        ),
        (
            "  if ((!text && !attachments.length) || !activeSessionId.value || busy.value) return",
            "  // A running turn does not block the composer: the API queues the message\n"
            "  // and processes it when the current turn finishes.\n"
            "  if ((!text && !attachments.length) || !activeSessionId.value) return",
        ),
        (
            "async function stopSession() {",
            """/** Merge the session worktree: merges the task branch and drops the worktree. */
async function mergeSession() {
  if (!activeSessionId.value || merging.value) return
  merging.value = true
  mergeResult.value = null
  actionError.value = ''
  try {
    const result = await $storex.harness.mergeSession({ id: activeSessionId.value })
    mergeResult.value = result
    if (result?.status && result.status !== 'merged') {
      $storex.ui?.addNotification?.({ text: result.message, type: 'warning' })
    }
    await $storex.harness.loadSession({ id: activeSessionId.value, silent: true })
  } catch (ex) {
    actionError.value = errorMessage(ex)
  } finally {
    merging.value = false
  }
}

async function stopSession() {""",
        ),
        (
            '          :busy="busy"',
            '          :busy="busy"\n          :merging="merging"\n          :merge-result="mergeResult"\n          @merge="mergeSession"',
        ),
    ],
)

# --------------------------------------------------------- client: apps menu
patch(
    "client/src/components/layout/AppsSection.vue",
    [
        (
            """      <!-- Harness diagnostics: runs, plan stages, worker health and the audit
           journal. It is a normal view (registered as 'harness' in
           config/apps.js), so it opens exactly like Git or File Explorer —
           a dockview panel on desktop, "/:projectName/harness" otherwise. -->
      <NavItem
        icon="fas fa-heart-pulse"
        label="Harness"
        :is-collapsed="isCollapsed"
        @click="handleNavigateToHarness"
      />

""",
            "",
        ),
        (
            """    // Harness diagnostics: runs, plan stages, worker health and the audit
    // journal of the active project. It is a normal app entry, so the single
    // unified opener picks the dockview panel on desktop and the route
    // otherwise — the same behaviour as the Git and File Explorer items.
    handleNavigateToHarness() {
      this.openApp('harness')
    },
""",
            "",
        ),
    ],
)

print("\n".join(results))
