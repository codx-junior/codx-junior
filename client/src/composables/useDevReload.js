/**
 * Shared state/actions for the Development menu (dev instances only).
 *
 * Used by the "Dev mode" submenu (`DevMenu.vue`), rendered from both the
 * sidebar footer menu and the avatar menu, so the reload logic and the polling
 * live in one place.
 *
 * Backend: `GET /api/dev/info`, `POST /api/dev/reload`
 * (`api/codx/junior/api/dev.py`, `codx/junior/dev_mode.py`). Both are
 * admin-only, and the instance must run with `CODX_JUNIOR_DEV=1`.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { $storex } from '@/store'

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

function firstLine(value) {
  return String(value || '').split('\n').filter(Boolean)[0] || ''
}

export function useDevReload() {
  const info = ref(null)
  const busy = ref('')

  const isAdmin = computed(() => !!$storex.api?.permissions?.isAdmin)
  const dev = computed(() => isAdmin.value && !!info.value?.dev)
  const git = computed(() => info.value?.git || {})
  const branchLabel = computed(() => {
    if (!git.value.available) return 'not a git checkout'
    const dirty = git.value.dirty ? ` · ${git.value.dirty} changed` : ''
    return `${git.value.branch} @ ${git.value.commit}${dirty}`
  })

  // The toast store is registered after login; resolve it lazily so this menu
  // can never break a whole menubar if it is not ready yet.
  function notify(kind, message) {
    const api = $storex.toast?.toastApi
    if (api && typeof api[kind] === 'function') api[kind](message)
  }

  async function loadInfo() {
    try {
      info.value = await $storex.api.dev.info()
    } catch {
      // 403 for non-admins / 404 on an older image: simply stay hidden.
      info.value = { dev: false }
    }
  }

  onMounted(loadInfo)
  // The menu can mount before the session (and its permissions) is restored;
  // retry as soon as the user becomes an admin.
  watch(isAdmin, (admin) => {
    if (admin && !info.value) loadInfo()
  })

  /**
   * Wait until the process behind `url` answers again.
   *
   * Accepting the first 200 is not enough: the old API (or the old Vite) may
   * still answer while the restart is being scheduled. A success is trusted
   * only after one failed probe, or after `minWaitMs`.
   */
  async function waitUntilBack(url, { minWaitMs = 6000, attempts = 90 } = {}) {
    const startedAt = Date.now()
    let sawDown = false
    for (let i = 0; i < attempts; i += 1) {
      try {
        const response = await fetch(url, { cache: 'no-store', credentials: 'same-origin' })
        if (!response.ok) {
          sawDown = true
        } else if (sawDown || Date.now() - startedAt >= minWaitMs) {
          return true
        }
      } catch {
        sawDown = true
      }
      await sleep(1000)
    }
    return false
  }

  async function reload(target) {
    if (busy.value) return
    busy.value = target
    try {
      const result = await $storex.api.dev.reload(target, { git: target === 'all' })
      if (result?.git && result.git.ok === false) {
        notify('warning', `git: ${firstLine(result.git.output) || 'pull failed'}`)
      }

      if (target === 'background') {
        notify('success', 'Background worker restarted')
        return
      }

      if (target === 'client') {
        notify('info', 'Restarting the client server…')
        // Let supervisor stop Vite before probing, then reload the page when it
        // serves again.
        await sleep(2500)
        const url = `${window.location.origin}/?dev-reload=${Date.now()}`
        if (await waitUntilBack(url, { minWaitMs: 6000 })) {
          window.location.reload()
        } else {
          notify('error', 'The client server did not come back; reload the page manually.')
        }
        return
      }

      // api / all: the API answers 202 and restarts a moment later.
      notify('info', target === 'all' ? 'Pulling latest and restarting everything…' : 'Restarting the API…')
      await sleep(3000)
      if (await waitUntilBack(`${window.location.origin}/api/health`, { minWaitMs: 6000 })) {
        window.location.reload()
      } else {
        notify('error', 'The API did not come back in time.')
      }
    } catch (error) {
      notify('error', error?.message || 'Reload failed')
    } finally {
      busy.value = ''
    }
  }

  return {
    info,
    busy,
    dev,
    git,
    branchLabel,
    reload,
    loadInfo,
    notify
  }
}
