/**
 * Development-mode control API module.
 *
 * Thin client over `/api/dev/*` (see `codx/junior/api/dev.py` and
 * `codx/junior/dev_mode.py`). Only a dev instance (`CODX_JUNIOR_DEV=1`) answers
 * usefully; every route is admin-only.
 *
 * A dev instance runs the checkout from a bind mount, so applying a change is a
 * restart, not a deploy:
 *
 *   client      restart the Vite dev server (HMR already applies source edits;
 *               a restart is for vite.config.ts / plugin changes)
 *   api         restart uvicorn (the code is read at process start)
 *   background  restart the orchestration worker
 *   all         `git pull --ff-only` on the current branch, then restart
 *               web + worker + API (the API last)
 *
 * `api` and `all` answer `202`: the restart is scheduled after the response so
 * the caller is not cut off. Poll `/api/health` and reload the page when it
 * answers.
 */

const BASE = '/api/dev'

export const devModule = (API) => ({
  /**
   * Capability + branch/program state for the Development menu.
   *
   * @returns {Promise<{
   *   dev: boolean,
   *   source: string,
   *   git: {available: boolean, path: string, branch: string, commit: string,
   *         subject: string, dirty: number},
   *   programs: Record<string, string>,
   *   targets: {client: boolean, api: boolean, background: boolean},
   *   supervisor: boolean
   * }>}
   */
  info() {
    return API.get(`${BASE}/info`)
  },

  /**
   * Restart one part of the dev stack.
   *
   * @param {'client'|'api'|'background'|'all'} target
   * @param {{git?: boolean}} [options] `git: true` pulls the current branch
   *        first (only meaningful for `all`; individual reloads use the
   *        working tree as it is).
   */
  reload(target, { git = false } = {}) {
    return API.post(`${BASE}/reload`, { target, git })
  }
})
