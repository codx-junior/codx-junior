/**
 * QA API module.
 *
 * Backend of the QA feature (`codx/junior/api/qa.py` over
 * `codx/junior/quality/qa/service.py`): the state of QA for a project, every
 * test it can run, the runs themselves (single file, group of files, one suite
 * or everything), the run history/KPIs, the policy and the profiles whose rules
 * define the QA behaviour.
 *
 * The deterministic engine is shared with the agent tools (`qa_plan`,
 * `qa_run_tests`, `qa_review_changes`), so the screen and the agent can never
 * disagree about what happened.
 *
 * Every call is project-scoped through the API instance (the connection layer
 * appends `codx_path`), so the module must be built over the API of the active
 * project.
 *
 * @example
 * const api = await $storex.api.project(project)
 * const qa = qaModule(api)
 * const status = await qa.status()
 */

const qaPath = (suffix = '') =>
  `/api/qa${suffix.startsWith('/') ? suffix : `/${suffix}`}`

/**
 * Build the QA API bound to one project API instance.
 * @param {Object} API - Project API instance.
 * @returns {Object} QA API.
 */
export const qaModule = (API) => ({
  /**
   * Whole state of QA: policy, suites, tests, KPIs, coverage, profiles and the
   * explanation of how QA works.
   *
   * @param {{runs?: number}} [options] How many run summaries to include.
   */
  status({ runs = 20 } = {}) {
    return API.get(qaPath(`/status?runs=${runs}`))
  },

  /** Every test file of the project, grouped by folder and by suite. */
  tests() {
    return API.get(qaPath('/tests'))
  },

  /** Suites that can be executed (name, kind, command, availability). */
  suites() {
    return API.get(qaPath('/suites'))
  },

  /**
   * Run tests.
   *
   * @param {Object} payload
   * @param {string} payload.scope `all` | `suite` | `group` | `paths` | `single`
   * @param {string} [payload.suite] Suite name/kind (`auto` = project default)
   * @param {string[]} [payload.paths] Test files or folders
   * @param {string[]} [payload.extra_args] Extra runner arguments
   * @param {number} [payload.timeout] Seconds before the run is killed
   * @returns {Promise<Object>} The stored run: `{ id, ok, action, totals, runs, verdict, report }`
   */
  execute(payload = {}) {
    return API.post(qaPath('/run'), {
      scope: payload.scope || 'all',
      suite: payload.suite || '',
      paths: payload.paths || null,
      extra_args: payload.extra_args || null,
      timeout: payload.timeout ?? null
    })
  },

  /** Run history: newest first, with the KPIs derived from them. */
  runs(limit = 20) {
    return API.get(qaPath(`/runs?limit=${limit}`))
  },

  /** One full run (counters, failures, output tail, Markdown report). */
  run(runId) {
    return API.get(qaPath(`/runs/${encodeURIComponent(runId)}`))
  },

  /** Delete the run history of the project (the policy is kept). */
  clearRuns() {
    return API.del(qaPath('/runs'))
  },

  /** Effective QA policy, stored overrides, defaults, ladder and Markdown. */
  policy() {
    return API.get(qaPath('/policy'))
  },

  /** Merge updates into the project QA policy. */
  updatePolicy(updates = {}) {
    return API.put(qaPath('/policy'), { updates })
  },

  /** Drop the project overrides (back to the defaults). */
  resetPolicy() {
    return API.post(qaPath('/policy/reset'), {})
  },

  /**
   * The `qa` profile and every profile with a `file_match`, with their rules.
   *
   * Rules are edited through the profile knowledge API
   * (`PUT /api/profiles/{name}/knowledge/rules`, see `api/modules/profiles.js`),
   * which owns the permissions, the limits and the inheritance.
   */
  profiles() {
    return API.get(qaPath('/profiles'))
  },

  /**
   * Open a chat with the `qa` profile about the policy and the rules.
   *
   * @param {Object} payload
   * @param {string} [payload.question] What to change or understand
   * @param {string} [payload.profile] File profile being polished
   * @param {string[]} [payload.rules] Rule titles under revision
   * @param {boolean} [payload.auto_analyze] Start the first turn immediately
   */
  chat({ question = '', profile = '', rules = null, auto_analyze = true } = {}) {
    return API.post(qaPath('/chat'), { question, profile, rules, auto_analyze })
  }
})

export default qaModule

// Made with ❤️ by codx-junior
