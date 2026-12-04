/**
 * Visual routing rules of the voice call.
 *
 * A call is not only speech: some answers are inherently visual — the status of
 * a board, a sprint burndown, a flow, a proposed screen, a deck. Those turns are
 * answered by one of the visual profiles so the artifact arrives as a message in
 * the transcript instead of being narrated number by number:
 *
 *   - `Slides`  — a deck (HTML slides)
 *   - `Mockups` — a functional HTML prototype
 *   - `Canvas`  — a Woven Canvas scene (board/status, diagram, flow, layout)
 *
 * Two rules keep the decision honest:
 *
 * 1. **Availability first.** The call keeps answering even when a pinned
 *    profile is unknown here (the server falls back to the chat's own profile),
 *    but a name the project does not list is never sent: routing only happens
 *    when the profile is listed by the project. When the list is unknown,
 *    nothing is routed.
 * 2. **An explicit role choice is respected.** A *visual* request always wins
 *    (the user asked for a deck, that is what they want now); an implicit one
 *    (a board status, "show me") only routes while the call has no pinned
 *    profile, so a deliberately chosen role is never silently replaced.
 */

/** Deck profile. */
export const SLIDES = 'Slides'

/** Functional HTML prototype profile. */
export const MOCKUPS = 'Mockups'

/** Woven Canvas scene profile. */
export const CANVAS = 'Canvas'

/** Profiles that produce a visual artifact, in evaluation order. */
export const VISUAL_PROFILES = [SLIDES, MOCKUPS, CANVAS]

/**
 * Lowercase, accent-free form of an utterance.
 *
 * Spanish is de-accented so "presentación" and "presentacion" match the same
 * rule; punctuation is dropped so "slides?" and "slides" do too.
 *
 * @param {string} value
 * @returns {string}
 */
export function normalizeUtterance(value) {
  return String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9ñ\s'-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

/**
 * Ordered routing rules. The first match wins, so the narrowest request is
 * declared first (a deck is a deck, not a scene).
 */
const RULES = [
  {
    profile: SLIDES,
    kind: 'slides',
    confidence: 'explicit',
    reason: 'the answer is a deck',
    patterns: [
      /\b(slides?|decks?|presentations?|presentacion|diapositivas?|keynote|pitch)\b/
    ]
  },
  {
    profile: MOCKUPS,
    kind: 'mockup',
    confidence: 'explicit',
    reason: 'the answer is a functional prototype',
    patterns: [
      /\b(mock ?ups?|mockup|prototypes?|prototipos?|wireframes?|maquetas?|clickable ui|hi-?fi)\b/
    ]
  },
  {
    profile: CANVAS,
    kind: 'canvas',
    confidence: 'explicit',
    reason: 'the answer is a scene',
    patterns: [
      /\b(canvas|scenes?|escenas?|diagrams?|diagramas?|flow ?charts?|flow|mind ?maps?|draw|dibuja\w*|sketch|layouts?|esquema)\b/
    ]
  },
  {
    profile: CANVAS,
    kind: 'board',
    confidence: 'implicit',
    reason: 'a board or a sprint is inherently visual',
    patterns: [
      /\b(task status|status of (the )?tasks?|estado de (las )?tareas?|board|boards|tablero|tableros|kanban|sprint|sprints|burndown|dashboard|backlog|milestones?|roadmap)\b/
    ]
  },
  {
    profile: CANVAS,
    kind: 'canvas',
    confidence: 'implicit',
    reason: 'the user asked to see it',
    patterns: [
      /\b(show me|let me see|muestrame|muestra|quiero ver|ensename|visualize|visualiza|paint)\b/
    ]
  }
]

/**
 * What the user is asking to *see*, if anything.
 *
 * @param {string} text Spoken or typed utterance.
 * @returns {{profile: string, kind: string, confidence: string, reason: string}|null}
 */
export function visualIntent(text) {
  const value = normalizeUtterance(text)
  if (!value) return null
  for (const rule of RULES) {
    if (rule.patterns.some(pattern => pattern.test(value))) {
      return {
        profile: rule.profile,
        kind: rule.kind,
        confidence: rule.confidence,
        reason: rule.reason
      }
    }
  }
  return null
}

/**
 * Is `name` one of the profiles that produce a visual artifact?
 *
 * @param {string} name
 * @returns {boolean}
 */
export function isVisualProfile(name) {
  return VISUAL_PROFILES.includes(String(name || '').trim().replace(/^@/, ''))
}

/**
 * Profile names of the project, from the store entries or plain strings.
 *
 * @param {Array<string|{name?: string}>|null} available
 * @returns {string[]}
 */
export function availableProfileNames(available) {
  return (Array.isArray(available) ? available : [])
    .map(entry =>
      String(typeof entry === 'string' ? entry : entry?.name || '')
        .trim()
        .replace(/^@/, '')
    )
    .filter(Boolean)
}

/**
 * Can this profile answer a turn? Unknown lists never route, because the server
 * would fail the turn with an unknown profile name.
 *
 * @param {string} profile
 * @param {Array<string|{name?: string}>|null} available
 * @returns {boolean}
 */
export function canRouteProfile(profile, available) {
  const names = availableProfileNames(available)
  if (!names.length) return false
  return names.includes(String(profile || '').trim().replace(/^@/, ''))
}

/**
 * A pinned profile that is safe to send with the turn.
 *
 * A call can be pinned to a profile this project does not list (the chat came
 * from another project, the profile was renamed or deleted). Sending that name
 * made the server fail the whole turn, so it is dropped instead: the turn then
 * inherits the chat's own profile. An unknown list keeps the caller's choice,
 * because there is nothing better to compare it with.
 *
 * @param {string} profile
 * @param {Array<string|{name?: string}>|null} available
 * @returns {string} the name to send, '' to inherit the chat's profile.
 */
export function knownProfile(profile, available) {
  const name = String(profile || '').trim().replace(/^@/, '')
  if (!name) return ''
  const names = availableProfileNames(available)
  if (!names.length) return name
  return names.includes(name) ? name : ''
}

/**
 * Profile to request for this turn: the routed one, else the pinned one.
 *
 * @param {{turnProfile?: string, profile?: string, available?: Array|string[]|null}} [options]
 * @returns {string} profile name, '' to let the server use the chat's profile.
 */
export function requestProfileFor({ turnProfile = '', profile = '', available = null } = {}) {
  const routed = String(turnProfile || '').trim().replace(/^@/, '')
  if (routed) return routed
  return knownProfile(profile, available)
}

/**
 * Profile that answers this turn ('' means "keep the call's profile").
 *
 * @param {{text?: string, profile?: string, available?: Array|string[]|null}} [options]
 * @returns {string}
 */
export function turnProfileFor({ text = '', profile = '', available = null } = {}) {
  const intent = visualIntent(text)
  if (!intent) return ''
  if (!canRouteProfile(intent.profile, available)) return ''
  const current = String(profile || '').trim().replace(/^@/, '')
  // The user already picked a visual role for this call: never fight it.
  if (isVisualProfile(current)) return current
  if (intent.confidence === 'explicit') return intent.profile
  // Implicit: only while the call has no pinned profile.
  return current ? '' : intent.profile
}

/**
 * Everything the call needs to say *how* it is showing this turn.
 *
 * @param {{text?: string, profile?: string, available?: Array|string[]|null}} [options]
 * @returns {{profile: string, kind: string, confidence: string, reason: string}|null}
 */
export function visualRoute({ text = '', profile = '', available = null } = {}) {
  const intent = visualIntent(text)
  if (!intent) return null
  const turnProfile = turnProfileFor({ text, profile, available })
  if (!turnProfile) return null
  return { ...intent, profile: turnProfile }
}

export default {
  CANVAS,
  MOCKUPS,
  SLIDES,
  VISUAL_PROFILES,
  availableProfileNames,
  canRouteProfile,
  isVisualProfile,
  knownProfile,
  normalizeUtterance,
  requestProfileFor,
  turnProfileFor,
  visualIntent,
  visualRoute
}
