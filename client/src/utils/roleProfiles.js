/**
 * Plain-language model of a user role.
 *
 * The API (`codx/junior/security/user_roles.py`) owns the truth: a role carries
 * a feature allow/deny policy, a tool policy, chat rules and limits. Those names
 * are written for the engine (`allowlist`, `project_read_file`, `mcp`…), and an
 * administrator is not expected to read them.
 *
 * This module is the translation layer used by the security screens:
 *
 * * every catalog feature gets a human label and one of five friendly areas,
 *   so 49 technical switches become four readable groups (plus a collapsed
 *   "technical" one that is never lost, just folded away);
 * * the tool policy is presented as four **presets** ("Full access", "Careful",
 *   "Look up only", "Chat only") that map onto the exact `mode/allow/deny`
 *   document the backend already applies;
 * * a role can be described in one sentence, without jargon.
 *
 * Nothing here decides access: the helpers only read and write the same
 * document the API enforces, so a saved role behaves exactly as before.
 */

/**
 * Friendly areas. `advanced` groups are folded under a disclosure: they are
 * real permissions (themes, API, installer…), but an administrator rarely
 * changes them and their presence is what made the old screen unreadable.
 */
export const FEATURE_GROUPS = [
  {
    id: 'collaboration',
    label: 'Talk & meet',
    icon: 'fa-solid fa-comments',
    hint: 'Chat, channels, meetings, calendar, voice.'
  },
  {
    id: 'work',
    label: 'Work & files',
    icon: 'fa-solid fa-folder-tree',
    hint: 'Projects, boards, files, knowledge, review.'
  },
  {
    id: 'automation',
    label: 'Assistants & automation',
    icon: 'fa-solid fa-robot',
    hint: 'Extra assistants, work that runs alone, remote machines.'
  },
  {
    id: 'admin',
    label: 'Company & settings',
    icon: 'fa-solid fa-building-shield',
    hint: 'People, budgets, security, logs, infrastructure.'
  },
  {
    id: 'technical',
    label: 'Technical extras',
    icon: 'fa-solid fa-microchip',
    hint: 'Layout, languages, API, installer. Usually left as it is.',
    advanced: true
  }
]

/**
 * Human label + short explanation per catalog feature id.
 *
 * An id that is not listed here still works: it falls back to the manifest
 * name and lands in the technical group, so a feature added later can never
 * disappear from the screen (which would silently revoke it on save).
 */
export const FEATURES = {
  // Talk & meet
  chats: { group: 'collaboration', label: 'Chat with the assistant', hint: 'Open chats and ask for work.' },
  teams: { group: 'collaboration', label: 'Channels & teams', hint: 'Team channels in the messenger.' },
  meetings: { group: 'collaboration', label: 'Meetings', hint: 'Start and join video meetings.' },
  calendar: { group: 'collaboration', label: 'Calendar', hint: 'Schedule and accept events.' },
  voice: { group: 'collaboration', label: 'Voice calls', hint: 'Talk to the assistant out loud.' },
  mentions: { group: 'collaboration', label: '@ mentions', hint: 'Reference files and people with @.' },
  'channel-creator': { group: 'collaboration', label: 'Channel content', hint: 'Have content written into a channel.' },
  'external-actors': { group: 'collaboration', label: 'External contacts', hint: 'People from outside the company.' },
  'slack-whatsapp': { group: 'collaboration', label: 'Slack & WhatsApp', hint: 'Channels bridged to Slack or WhatsApp.' },

  // Work & files
  projects: { group: 'work', label: 'Projects', hint: 'Open projects and switch between them.' },
  'file-explorer': { group: 'work', label: 'Files', hint: 'Browse and view project files.' },
  knowledge: { group: 'work', label: 'Knowledge search', hint: 'Search what the project has learned.' },
  wiki: { group: 'work', label: 'Wiki', hint: 'Read and edit the project wiki.' },
  kanban: { group: 'work', label: 'Tasks board', hint: 'See and move cards on the board.' },
  'company-tickets': { group: 'work', label: 'Company tickets', hint: 'Ask another team for work.' },
  'company-files': { group: 'work', label: 'Company files', hint: 'Shared folders of the company.' },
  'git-review': { group: 'work', label: 'Code review', hint: 'Read history, diffs and pull requests.' },
  qa: { group: 'work', label: 'Tests & quality', hint: 'Run the test suites and quality gates.' },
  'vibe-coding': { group: 'work', label: 'Vibe coding', hint: 'Let the assistant write code in the editor.' },
  images: { group: 'work', label: 'Images', hint: 'Generate and read images.' },

  // Assistants & automation
  profiles: { group: 'automation', label: 'Assistant roles', hint: 'Pick which assistant answers (@mention).' },
  'agent-tools': { group: 'automation', label: 'Assistant can use tools', hint: 'Let the assistant act, not only answer.' },
  'autonomous-agents': { group: 'automation', label: 'Assistants that work alone', hint: 'Background agents with their own agenda.' },
  'autonomous-tickets': { group: 'automation', label: 'Tickets worked alone', hint: 'Tickets the assistant closes without help.' },
  'company-assistant': { group: 'automation', label: 'Company assistant', hint: 'The assistant that knows the whole company.' },
  workspaces: { group: 'automation', label: 'Dev workspaces', hint: 'Coding containers with a terminal.' },
  coworking: { group: 'automation', label: 'Shared computers', hint: 'Desktops shared with other people.' },
  'browser-use': { group: 'automation', label: 'Browser automation', hint: 'Drive a real browser.' },
  'computer-use': { group: 'automation', label: 'Desktop automation', hint: 'Control a whole desktop.' },
  plugins: { group: 'automation', label: 'Plugins', hint: 'Extra capabilities installed by an admin.' },
  mcp: { group: 'automation', label: 'Connected apps (MCP)', hint: 'Tools served by another application.' },

  // Company & settings
  'multi-user': { group: 'admin', label: 'People & roles', hint: 'Invite people and choose their role.' },
  auth: { group: 'admin', label: 'Login & passwords', hint: 'Sign in and change a password.' },
  budget: { group: 'admin', label: 'Budgets & coins', hint: 'Wallets and spending limits.' },
  analytics: { group: 'admin', label: 'Usage analytics', hint: 'How much the assistant is used.' },
  'company-business': { group: 'admin', label: 'Company dashboard', hint: 'Teams, missions and results.' },
  'company-security': { group: 'admin', label: 'Security posture', hint: 'Audits and security findings.' },
  settings: { group: 'admin', label: 'Settings', hint: 'Change how the product behaves.' },
  logs: { group: 'admin', label: 'Logs & monitoring', hint: 'See what the server is doing.' },
  infra: { group: 'admin', label: 'Infrastructure', hint: 'Containers, proxy and host state.' },
  'self-update': { group: 'admin', label: 'In-app update', hint: 'Upgrade the installation from the UI.' },

  // Technical extras
  install: { group: 'technical', label: 'Installer', hint: 'Install and configure the instance.' },
  onboarding: { group: 'technical', label: 'First-run wizard', hint: 'The guided setup on a new install.' },
  'workspace-shell': { group: 'technical', label: 'Main navigation', hint: 'The app shell and its menus.' },
  api: { group: 'technical', label: 'API access', hint: 'REST and Socket.IO endpoints.' },
  mobile: { group: 'technical', label: 'Mobile layout', hint: 'The phone-sized interface.' },
  'themes-i18n': { group: 'technical', label: 'Themes & languages', hint: 'Light/dark and translations.' },
  'suggested-replies': { group: 'technical', label: 'Suggested replies', hint: 'Answer buttons under a message.' },
  desktop: { group: 'technical', label: 'Desktop layout', hint: 'Floating windows on a canvas.' }
}

/**
 * Tools an assistant must not use when the person is expected to *talk* with it
 * rather than to let it operate the machine: commands, containers and settings.
 */
const CAREFUL_DENY = [
  'run_command',
  'docker_*',
  'dockerhub_*',
  'settings_apply',
  'restore_changes'
]

/**
 * Read-only toolkit: look, search, read. Nothing that writes, runs or spends.
 */
const READ_ONLY_TOOLS = [
  'assistant_workspace',
  'browser_status',
  'channel_resources',
  'channel_summary',
  'chat_attachment',
  'computer_activity',
  'computer_status',
  'docker_images',
  'docker_inspect',
  'docker_logs',
  'docker_ps',
  'docker_stats',
  'doc_converter',
  'explain_image',
  'fetch_webpage',
  'generate_page',
  'get_browser_script',
  'get_profile',
  'get_screenshot',
  'list_browser_scripts',
  'list_profiles',
  'list_profiles_summary',
  'profile_knowledge_search',
  'project_changes',
  'project_health',
  'project_impact',
  'project_locate',
  'project_map',
  'project_read_file',
  'project_trace',
  'qa_coverage',
  'qa_plan',
  'read_folder',
  'repository_log',
  'repository_overview',
  'repository_status',
  'search_codx',
  'secrets_list',
  'settings_read',
  'settings_schema',
  'team_context',
  'ticket_query',
  'traefik',
  'ui_state',
  'web_search'
]

/**
 * The four tool policies an administrator can pick, in plain words.
 *
 * `tools` is the exact document stored by the API (`mode`, `allow`, `deny`), so
 * choosing a preset is the same as writing the policy by hand.
 */
export const TOOL_PRESETS = [
  {
    id: 'full',
    label: 'Full access',
    icon: 'fa-solid fa-lock-open',
    hint: 'Can do anything this person can do, including running commands.',
    tools: { mode: 'all', allow: [], deny: [] }
  },
  {
    id: 'careful',
    label: 'Careful',
    icon: 'fa-solid fa-shield-halved',
    hint: 'Everything, except running commands, Docker or changing settings.',
    recommended: true,
    tools: { mode: 'all', allow: [], deny: [...CAREFUL_DENY] }
  },
  {
    id: 'readonly',
    label: 'Look up only',
    icon: 'fa-solid fa-magnifying-glass',
    hint: 'Can read and search, but never create, change or run anything.',
    tools: { mode: 'allowlist', allow: [...READ_ONLY_TOOLS], deny: [] }
  },
  {
    id: 'none',
    label: 'Chat only',
    icon: 'fa-solid fa-comment-slash',
    hint: 'No tools at all: the assistant only answers with what it knows.',
    tools: { mode: 'allowlist', allow: [], deny: [] }
  }
]

/** Quick picks offered next to the daily token budget. */
export const TOKEN_PRESETS = [
  { label: 'No limit', value: null },
  { label: '50,000', value: 50000 },
  { label: '250,000', value: 250000 },
  { label: '1,000,000', value: 1000000 }
]

const numberFormat = new Intl.NumberFormat('en-US')

/** Normalised feature policy of a role (never `undefined`). */
export function roleFeatures(role) {
  const features = role?.features || {}
  return {
    mode: features.mode === 'all' ? 'all' : 'allowlist',
    allow: Array.isArray(features.allow) ? [...features.allow] : [],
    deny: Array.isArray(features.deny) ? [...features.deny] : []
  }
}

/** Normalised tool policy of a role (never `undefined`). */
export function roleTools(role) {
  const tools = role?.tools || {}
  return {
    mode: tools.mode === 'allowlist' ? 'allowlist' : 'all',
    allow: Array.isArray(tools.allow) ? [...tools.allow] : [],
    deny: Array.isArray(tools.deny) ? [...tools.deny] : []
  }
}

/** True when the role grants one feature (deny always wins). */
export function featureEnabled(role, featureId) {
  const features = roleFeatures(role)
  if (features.deny.includes(featureId)) return false
  if (features.mode === 'all') return true
  return features.allow.includes(featureId)
}

/** Human label of a catalog feature, with a safe fallback. */
export function featureLabel(feature) {
  if (!feature) return ''
  const meta = FEATURES[feature.id]
  return meta?.label || feature.name || feature.id
}

/**
 * Flatten `GET /api/user-roles`'s `features` areas into one list.
 *
 * @param {{area: string, features: Object[]}[]} areas
 * @returns {{id: string, label: string, hint: string, group: string}[]}
 */
export function catalogFeatures(areas = []) {
  const result = []
  const seen = new Set()
  for (const area of areas || []) {
    for (const feature of area?.features || []) {
      if (!feature?.id || seen.has(feature.id)) continue
      seen.add(feature.id)
      const meta = FEATURES[feature.id]
      result.push({
        id: feature.id,
        label: featureLabel(feature),
        hint: meta?.hint || feature.description || '',
        group: meta?.group || 'technical'
      })
    }
  }
  return result
}

/**
 * Group the catalog for the editor, keeping **every** feature of the catalog so
 * a role saved from the screen never loses a permission it had.
 *
 * @param {{area: string, features: Object[]}[]} areas - catalog payload
 * @param {Object} role - the role being edited
 * @returns {{id: string, label: string, icon: string, hint: string,
 *            advanced: boolean, granted: number, total: number,
 *            features: {id: string, label: string, hint: string, enabled: boolean}[]}[]}
 */
export function groupFeatures(areas = [], role = null) {
  const catalog = catalogFeatures(areas)
  return FEATURE_GROUPS.map((group) => {
    const features = catalog
      .filter((feature) => feature.group === group.id)
      .map((feature) => ({
        id: feature.id,
        label: feature.label,
        hint: feature.hint,
        enabled: featureEnabled(role, feature.id)
      }))
    return {
      ...group,
      advanced: !!group.advanced,
      features,
      granted: features.filter((feature) => feature.enabled).length,
      total: features.length
    }
  }).filter((group) => group.features.length > 0)
}

/** Friendly area labels the role grants something in, e.g. `['Talk & meet']`. */
export function groupLabels(role, areas = [], max = 3) {
  const labels = groupFeatures(areas, role)
    .filter((group) => !group.advanced && group.granted > 0)
    .map((group) => group.label)
  if (labels.length <= max) return labels
  return [...labels.slice(0, max), `+${labels.length - max} more`]
}

/** How many catalog features the role grants. */
export function grantedFeatureCount(role, areas = []) {
  return catalogFeatures(areas).filter((feature) => featureEnabled(role, feature.id)).length
}

/** Short headline for the role card. */
export function accessHeadline(role, areas = []) {
  const features = roleFeatures(role)
  const total = catalogFeatures(areas).length
  if (features.mode === 'all') {
    if (!features.deny.length) return 'Every feature'
    return `Everything except ${features.deny.length}`
  }
  const granted = grantedFeatureCount(role, areas)
  if (!granted) return 'No features'
  return `${granted} of ${total} features`
}

/** The tool preset a role matches, or `custom` when it was hand written. */
export function toolPresetOf(role) {
  const tools = roleTools(role)
  const signature = (value) => JSON.stringify({
    mode: value.mode,
    allow: [...value.allow].sort(),
    deny: [...value.deny].sort()
  })
  const current = signature(tools)
  const match = TOOL_PRESETS.find((preset) => signature(preset.tools) === current)
  return match ? match.id : 'custom'
}

/** Deep copy of the tool policy of a preset (safe to edit in place). */
export function toolsForPreset(presetId) {
  const preset = TOOL_PRESETS.find((item) => item.id === presetId)
  const tools = preset?.tools || TOOL_PRESETS[0].tools
  return {
    mode: tools.mode,
    allow: [...tools.allow],
    deny: [...tools.deny]
  }
}

/** Label of the tool preset a role uses (including the custom case). */
export function toolPresetLabel(role) {
  const presetId = toolPresetOf(role)
  if (presetId === 'custom') return 'Custom rules'
  return TOOL_PRESETS.find((preset) => preset.id === presetId)?.label || presetId
}

/**
 * One sentence per aspect of the role, no jargon: what it can use, what the
 * assistant may do for it, how it is protected and its limit.
 *
 * @returns {string[]} up to four short lines, ready to render as a list.
 */
export function roleSummaryLines(role, areas = []) {
  const lines = []
  const features = roleFeatures(role)
  const catalog = catalogFeatures(areas)
  const labels = groupLabels(role, areas, 4)

  const denied = features.mode === 'all' ? features.deny.map((id) => labelOfFeature(id, areas)) : []
  if (features.mode === 'all' && !denied.length) {
    lines.push('Can use every part of the app.')
  } else if (features.mode === 'all') {
    const shown = denied.slice(0, 4)
    const extra = denied.length - shown.length
    lines.push(
      `Can use every part of the app except ${joinWords(shown)}${extra > 0 ? ` and ${extra} more` : ''}.`
    )
  } else if (!labels.length) {
    lines.push('Cannot open any part of the app.')
  } else {
    lines.push(`Can use ${joinWords(labels)}.`)
  }

  const presetId = toolPresetOf(role)
  lines.push({
    full: 'The assistant can do everything this person can do.',
    careful: 'The assistant never runs commands, Docker or settings changes.',
    readonly: 'The assistant can look things up but never changes anything.',
    none: 'The assistant can only chat: it has no tools.',
    custom: 'The assistant follows custom tool rules.'
  }[presetId])

  if (role?.chat?.prompt_injection_guard) {
    lines.push('Hidden instructions in files or pages are treated as data, not orders.')
  }
  if (role?.chat && role.chat.allow_delegation === false) {
    lines.push('Cannot hand work to another assistant.')
  }
  if (role?.chat && role.chat.allow_autonomy === false) {
    lines.push('Cannot start work that runs unattended.')
  }

  const tokens = role?.limits?.max_tokens_per_day
  if (Number.isFinite(Number(tokens)) && Number(tokens) > 0) {
    lines.push(`Daily limit: ${numberFormat.format(Number(tokens))} tokens per person.`)
  } else if (catalog.length) {
    lines.push('No daily limit.')
  }
  return lines.filter(Boolean)
}

/** `['a']` → `a`; `['a','b','c']` → `a, b and c`. */
export function joinWords(items = []) {
  const list = items.filter(Boolean)
  if (!items || list.length === 0) return ''
  if (list.length === 1) return list[0]
  return `${list.slice(0, -1).join(', ')} and ${list[list.length - 1]}`
}

/** Human label of a feature id, for chips. */
export function labelOfFeature(featureId, areas = []) {
  const feature = catalogFeatures(areas).find((item) => item.id === featureId)
  return feature?.label || FEATURES[featureId]?.label || featureId
}

/**
 * Slug accepted by the API for a role id (`RoleProfile` validates it).
 * Derived from the display name so an administrator never types an id.
 */
export function slugify(value) {
  return String(value || '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9_-]+/g, '_')
    .replace(/^_+|_+$/g, '')
    .slice(0, 64)
}
