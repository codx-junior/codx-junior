/**
 * Frontend automation — applies the `ui_action` tool to THIS screen.
 *
 * The backend owns no DOM and no router: the tool only publishes an intent on
 * the socket (`codx-junior-ui-action`, see api/codx/junior/tools/ui_tools.py)
 * and this module — running in the browser that shows the conversation — opens
 * the screen, presses the element or rings it so the user can see what the
 * answer is talking about.
 *
 * Why it lives here and not in a component: the actions must work from any
 * route and any panel (chat, desktop shell, mobile), so the executor is plain
 * JS driven by the session store (see store/session.js `onEvent`). Only
 * navigation is delegated to `$storex.$navigation`, which is the single place
 * that knows whether an app is a route or a desktop panel.
 *
 * Targeting, in order:
 *   1. `[data-ui="<target>"]`  — the stable anchors the UI declares
 *   2. a CSS selector          — when the target looks like one (`.row > button`)
 *   3. the visible text        — `Save`, `File Explorer` (the fallback that makes
 *                                the whole app addressable without annotating it)
 * Hidden elements are never chosen while a visible one exists, and element
 * actions retry for a few seconds so `navigate` + `highlight` works in one tool
 * call even though the screen mounts asynchronously.
 */

export const UI_ACTION_EVENT = 'codx-junior-ui-action'

/**
 * Event the client emits back once an action has been applied: the outcome,
 * the screen it landed on and the `[data-ui]` anchors that screen declares.
 *
 * Keep in sync with `api/codx/junior/tools/ui_feedback.py`
 * (`UI_ACTION_RESULT_EVENT`). The tool call stays one-way — the answer lands
 * after the turn, so the backend reads it in a later round — but the loop is
 * closed: without it the assistant cannot tell a highlight that landed from one
 * that missed, and it could never learn an anchor name for the next action.
 */
export const UI_ACTION_RESULT_EVENT = 'codx-junior-ui-action-result'

const HIGHLIGHT_ID = 'codx-junior-ui-highlight'
const HIGHLIGHT_MS = 6000
const WAIT_MS = 4000
const POLL_MS = 120

const CLICKABLE_SELECTOR = [
  'button',
  'a[href]',
  '[role="button"]',
  '[data-ui]',
  'input[type="submit"]',
  'input[type="checkbox"]',
  'select',
  'input'
].join(', ')

/** True when the target is written as a CSS selector instead of a name. */
export function looksLikeSelector(target) {
  const value = String(target || '').trim()
  if (!value) return false
  if (/^[.#[]/.test(value)) return true
  if (/^[a-z][a-z0-9-]*[.#[:]/i.test(value)) return true
  return value.includes('>')
}

/** An element is usable when it has a box (not `display:none`, not detached). */
export function isVisible(el) {
  if (!el) return false
  if (typeof el.getClientRects === 'function') {
    return el.getClientRects().length > 0
  }
  return true
}

function textOf(el) {
  return String(el?.textContent || '').trim().replace(/\s+/g, ' ')
}

function firstVisible(items) {
  const list = Array.from(items || [])
  return list.find(isVisible) || null
}

/**
 * Resolve a target against a document (or any compatible root).
 *
 * @param {Document|Element} root
 * @param {string} target `data-ui` name, CSS selector or visible text
 * @returns {Element|null}
 */
export function selectTarget(root, target) {
  const value = String(target || '').trim()
  if (!root || !value || typeof root.querySelectorAll !== 'function') return null

  const escaped = value.replace(/"/g, '\\"')
  const anchored = firstVisible(root.querySelectorAll(`[data-ui="${escaped}"]`))
  if (anchored) return anchored

  if (looksLikeSelector(value)) {
    const bySelector = firstVisible(root.querySelectorAll(value))
    if (bySelector) return bySelector
  }

  const candidates = Array.from(root.querySelectorAll(CLICKABLE_SELECTOR))
  const exact = candidates.find((el) => isVisible(el) && textOf(el) === value)
  if (exact) return exact
  const lowered = value.toLowerCase()
  return (
    candidates.find((el) => isVisible(el) && textOf(el).toLowerCase() === lowered) ||
    candidates.find((el) => isVisible(el) && textOf(el).toLowerCase().includes(lowered)) ||
    null
  )
}

/**
 * Does this action belong to the screen the user is looking at?
 *
 * The socket broadcast reaches every open tab and every connected user, so the
 * action carries the chat and the project it was requested from: a tab showing
 * another chat/project must not navigate or click.
 */
export function scopeMatches(data, { chatId = null, codxPath = null } = {}) {
  if (!data) return false
  const actionChat = data.chat_id
  if (actionChat && chatId && String(actionChat) !== String(chatId)) return false
  const actionProject = data.codx_path
  if (actionProject && codxPath && String(actionProject) !== String(codxPath)) return false
  return true
}

/** One short line describing the action, for the notification/toast. */
export function describeUiAction(data) {
  const action = String(data?.action || '').toLowerCase()
  const target = String(data?.target || '')
  if (action === 'navigate') return `Opening ${target}`
  if (action === 'open_project') return `Opening project ${data?.project_name || target}`
  if (action === 'open_chat') return `Opening ${data?.chat_name || target}`
  if (action === 'click') return `Clicking ${target}`
  if (action === 'highlight') return `Showing ${target}`
  if (action === 'fill') return `Writing in ${target}`
  if (action === 'scroll') return `Scrolling to ${target}`
  return `${action} ${target}`.trim()
}

/**
 * The `[data-ui]` anchors the current screen declares, as reported upwards.
 *
 * The backend cannot enumerate the anchors of a screen it does not render, so
 * every element target used to be a guess (`target="Save"`). The screen tells
 * what it declares and `ui_map` publishes it; uniqueness and order are stable so
 * the catalogue does not churn on every report.
 *
 * @param {Document|Element} [doc]
 * @param {number} [limit]
 * @returns {Array<{name: string, label: string, tag: string}>}
 */
export function collectAnchors(doc = null, limit = 60) {
  const owner = doc || (typeof document !== 'undefined' ? document : null)
  if (!owner || typeof owner.querySelectorAll !== 'function') return []
  const seen = new Set()
  const anchors = []
  Array.from(owner.querySelectorAll('[data-ui]')).forEach((el) => {
    const name = String(el?.getAttribute?.('data-ui') || '').trim()
    if (!name || seen.has(name) || anchors.length >= limit) return
    seen.add(name)
    anchors.push({
      name,
      label: textOf(el).slice(0, 80),
      tag: String(el?.tagName || '').toLowerCase()
    })
  })
  return anchors
}

/** Where the action was applied: the route and the document title. */
export function currentScreen(doc = null) {
  const owner = doc || (typeof document !== 'undefined' ? document : null)
  if (!owner) return { path: '', title: '' }
  return {
    path: String(owner.location?.pathname || ''),
    title: String(owner.title || '')
  }
}

/**
 * Build the report sent to the API after an action.
 *
 * @param {Object} data - The `codx-junior-ui-action` payload that was applied.
 * @param {Object} result - Outcome from `applyUiAction`.
 * @returns {Object} `codx-junior-ui-action-result` payload.
 */
export function buildUiActionResult(data, result, { doc = null, ts = Date.now() } = {}) {
  return {
    action: String(data?.action || '').toLowerCase(),
    target: String(data?.target || ''),
    ok: Boolean(result?.ok),
    missing: Boolean(result?.missing),
    message: String(result?.message || ''),
    // Echoed back so the backend can scope the report to the same chat/project
    chat_id: data?.chat_id ?? null,
    codx_path: data?.codx_path ?? null,
    screen: currentScreen(doc),
    anchors: collectAnchors(doc),
    ts: Math.round(Number(ts) / 1000)
  }
}

/** Emit on the shared socket, through the store when it is available. */
function emitToServer(storex, event, payload) {
  try {
    if (typeof storex?.session?.emit === 'function') {
      storex.session.emit({ event, data: payload })
      return true
    }
    const socket = storex?.session?.socket || storex?.socket || null
    if (socket && typeof socket.emit === 'function') {
      socket.emit(event, payload)
      return true
    }
  } catch (ex) {
    console.warn('[uiAutomation] could not report the action result', ex)
  }
  return false
}

/**
 * Tell the API what happened to an action (see `UI_ACTION_RESULT_EVENT`).
 *
 * A failure to report never breaks the UI: the user still sees the highlight and
 * the notification, only the assistant loses the confirmation.
 *
 * @returns {Object} The payload that was sent.
 */
export function reportUiActionResult(data, result, { storex = null, doc = null } = {}) {
  const payload = buildUiActionResult(data, result, { doc })
  emitToServer(storex, UI_ACTION_RESULT_EVENT, payload)
  return payload
}

function notify(storex, text, type = 'info') {
  if (!storex?.ui?.addNotification) return
  storex.ui.addNotification({ text, type })
}

function clearHighlight(doc) {
  const box = doc?.getElementById?.(HIGHLIGHT_ID)
  if (box) box.remove()
}

/** Ring the element and show the reason above it. */
export function paintHighlight(el, label = '', doc = null, durationMs = HIGHLIGHT_MS) {
  const owner = doc || el?.ownerDocument
  if (!owner || typeof owner.createElement !== 'function') return null
  if (typeof el.scrollIntoView === 'function') {
    el.scrollIntoView({ block: 'center', inline: 'nearest', behavior: 'smooth' })
  }
  const rect = el.getBoundingClientRect()
  clearHighlight(owner)
  const box = owner.createElement('div')
  box.id = HIGHLIGHT_ID
  box.setAttribute('aria-hidden', 'true')
  Object.assign(box.style, {
    position: 'fixed',
    left: `${Math.max(rect.left - 4, 0)}px`,
    top: `${Math.max(rect.top - 4, 0)}px`,
    width: `${Math.max(rect.width + 8, 8)}px`,
    height: `${Math.max(rect.height + 8, 8)}px`,
    border: '2px solid #f59e0b',
    borderRadius: '8px',
    boxShadow: '0 0 0 4px rgba(245, 158, 11, 0.25)',
    pointerEvents: 'none',
    zIndex: '2147483000',
    transition: 'opacity 200ms ease-in-out'
  })
  const caption = owner.createElement('div')
  caption.textContent = label || 'codx-junior'
  Object.assign(caption.style, {
    position: 'absolute',
    top: '-22px',
    left: '0',
    maxWidth: '420px',
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
    background: '#f59e0b',
    color: '#111827',
    font: '600 11px/1.6 system-ui, sans-serif',
    padding: '1px 8px',
    borderRadius: '9999px'
  })
  box.appendChild(caption)
  ;(owner.body || owner.documentElement).appendChild(box)
  if (durationMs > 0 && typeof owner.defaultView?.setTimeout === 'function') {
    owner.defaultView.setTimeout(() => clearHighlight(owner), durationMs)
  } else if (durationMs > 0 && typeof setTimeout === 'function') {
    setTimeout(() => clearHighlight(owner), durationMs)
  }
  return box
}

function setFieldValue(doc, el, value) {
  const View = doc?.defaultView || (typeof window !== 'undefined' ? window : null)
  if (typeof el.focus === 'function') el.focus()
  el.value = value
  if (View?.Event) {
    el.dispatchEvent(new View.Event('input', { bubbles: true }))
    el.dispatchEvent(new View.Event('change', { bubbles: true }))
  }
}

/** Apply one already-scoped action synchronously (element must exist). */
/** Resolve a project from the loaded catalogue by id, name or path. */
function findProject(storex, target, projectId = '') {
  const all = storex?.projects?.allProjects || []
  const wanted = String(target || '').trim().toLowerCase()
  const wantedId = String(projectId || target || '').trim().toLowerCase()
  if (!all.length) return null
  return (
    all.find((project) => String(project.project_id || '').toLowerCase() === wantedId) ||
    all.find((project) => String(project.project_name || '').toLowerCase() === wanted) ||
    all.find((project) => String(project.codx_path || '').toLowerCase() === wanted) ||
    all.find((project) =>
      String(project.project_name || '').toLowerCase().includes(wanted) && wanted
    ) ||
    null
  )
}

/** Open a project in the workspace (refused while a voice call is attached). */
function openProjectAction(data, { storex, navigation, target }) {
  const project = findProject(storex, target, data?.project_id)
  if (!project) {
    return { ok: false, missing: true, message: `I could not find project "${target}"` }
  }
  if (storex?.$voice?.session?.status === 'active') {
    return {
      ok: false,
      message: 'I cannot switch projects while the voice call is open: it is attached to this project.'
    }
  }
  if (typeof storex?.projects?.activeProjectChanged !== 'function') {
    return { ok: false, message: 'project switching is not available on this screen' }
  }
  return Promise.resolve(storex.projects.activeProjectChanged(project)).then(() => {
    // The task board is the project's home for voice management; the user can
    // ask for another screen right after.
    if (typeof navigation?.openApp === 'function') navigation.openApp('tasks')
    return {
      ok: true,
      message: `Opened ${project.project_name || project.project_id}`,
      project_id: project.project_id
    }
  })
}

/** Open a task/chat, switching project first when needed. */
function openChatAction(data, { storex, navigation, target }) {
  const chat =
    storex?.chats?.chats?.[target] ||
    (storex?.chats?.allChats || []).find((item) => String(item.id) === String(target)) ||
    null
  const projectId = data?.project_id || chat?.owner_project_id
  const project = projectId ? findProject(storex, projectId, projectId) : null
  if (project && storex?.$voice?.session?.status === 'active' &&
      project.project_id !== storex?.projects?.activeProject?.project_id) {
    return {
      ok: false,
      message: 'I cannot switch projects while the voice call is open: it is attached to this project.'
    }
  }
  if (!chat && !projectId) {
    return { ok: false, missing: true, message: `I could not find task "${target}"` }
  }
  const open = async () => {
    if (project && project.project_id !== storex?.projects?.activeProject?.project_id) {
      await storex.projects.activeProjectChanged(project)
    }
    if (typeof storex?.chats?.loadChat === 'function') {
      try {
        await storex.chats.loadChat({ id: target, owner_project_id: projectId })
      } catch (error) {
        console.warn('[uiAutomation] could not load the target chat', error)
      }
    }
    if (typeof navigation?.chats?.open !== 'function') {
      return { ok: false, message: 'chat navigation is not available on this screen' }
    }
    navigation.chats.open(target, chat?.name || data?.chat_name)
    return { ok: true, message: `Opened ${chat?.name || target}` }
  }
  return Promise.resolve().then(open)
}

export function applyUiAction(data, { storex = null, doc = null } = {}) {
  const owner = doc || (typeof document !== 'undefined' ? document : null)
  const action = String(data?.action || '').toLowerCase()
  const target = String(data?.target || '')
  const navigation = storex?.$navigation

  if (action === 'navigate') {
    if (data?.kind === 'path') {
      if (typeof navigation?.openPath !== 'function') {
        return { ok: false, message: 'navigation is not available on this screen' }
      }
      navigation.openPath(target)
      return { ok: true, message: `Opening ${target}` }
    }
    if (typeof navigation?.openApp !== 'function') {
      return { ok: false, message: 'navigation is not available on this screen' }
    }
    navigation.openApp(target)
    return { ok: true, message: `Opening ${target}` }
  }

  if (action === 'open_project') {
    return openProjectAction(data, { storex, navigation, target })
  }

  if (action === 'open_chat') {
    return openChatAction(data, { storex, navigation, target })
  }

  if (action === 'wait') {
    return { ok: true, message: `Waiting for ${target}` }
  }

  const el = selectTarget(owner, target)
  if (!el) {
    return { ok: false, missing: true, message: `I could not find "${target}" on this screen` }
  }

  if (action === 'click') {
    if (typeof el.click === 'function') el.click()
    return { ok: true, message: `Clicked ${target}` }
  }
  if (action === 'highlight') {
    paintHighlight(el, data?.reason || target, owner)
    return { ok: true, message: `Highlighted ${target}` }
  }
  if (action === 'fill') {
    setFieldValue(owner, el, String(data?.value ?? ''))
    return { ok: true, message: `Filled ${target}` }
  }
  if (action === 'scroll') {
    if (typeof el.scrollIntoView === 'function') {
      el.scrollIntoView({ block: 'center', behavior: 'smooth' })
    }
    return { ok: true, message: `Scrolled to ${target}` }
  }
  return { ok: false, message: `Unknown action "${action}"` }
}

/**
 * Wait until the target exists, then apply it.
 *
 * `navigate` + `highlight` in one answer needs this: the screen the action
 * targets is mounted after the route change.
 */
export function waitForAction(data, { storex = null, doc = null, waitMs = WAIT_MS, pollMs = POLL_MS } = {}) {
  const owner = doc || (typeof document !== 'undefined' ? document : null)
  if (!owner) return Promise.resolve({ ok: false, message: 'no document available' })

  const action = String(data?.action || '').toLowerCase()
  if (['navigate', 'open_project', 'open_chat', 'wait'].includes(action)) {
    return Promise.resolve(applyUiAction(data, { storex, doc: owner }))
  }

  const deadline = Date.now() + Math.max(0, waitMs)
  const attempt = () => {
    const result = applyUiAction(data, { storex, doc: owner })
    if (!result.missing) return result
    if (Date.now() >= deadline) return result
    return new Promise((resolve) => {
      const View = owner.defaultView || (typeof window !== 'undefined' ? window : null)
      const later = () => resolve(attempt())
      if (View?.setTimeout) View.setTimeout(later, pollMs)
      else setTimeout(later, pollMs)
    })
  }
  return Promise.resolve(attempt())
}

/**
 * Entry point used by the session store: scope, apply and report.
 *
 * @returns {Promise<{ok: boolean, skipped?: boolean, message: string}>}
 */
export function handleUiActionEvent(data, { storex = null, doc = null, waitMs } = {}) {
  const owner = doc || (typeof document !== 'undefined' ? document : null)
  if (!owner) return Promise.resolve({ ok: false, message: 'no document available' })

  const chatId = storex?.$navigation?.getChatId?.() ?? null
  const codxPath = storex?.projects?.activeProject?.codx_path ?? null
  if (!scopeMatches(data, { chatId, codxPath })) {
    return Promise.resolve({ ok: false, skipped: true, message: 'not for this screen' })
  }

  return waitForAction(data, { storex, doc: owner, waitMs }).then((result) => {
    // Close the loop: the API learns whether the target existed, on which screen
    // and which anchors that screen declares (`ui_state` / `ui_map`).
    if (!result.skipped) reportUiActionResult(data, result, { storex, doc: owner })
    if (!result.ok && !result.skipped) {
      notify(storex, result.message, 'warning')
    } else if (result.ok && !['navigate', 'open_project', 'open_chat'].includes(
      String(data?.action || '').toLowerCase()
    )) {
      notify(storex, describeUiAction(data), 'info')
    }
    return result
  })
}
