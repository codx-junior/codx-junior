export function formatEuroThousands(value: number): string {
  if (value >= 1000) {
    const millions = value / 1000
    return `€${millions.toFixed(millions >= 10 ? 0 : 1)}M`
  }
  return `€${Math.round(value)}k`
}

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? '')
    .join('')
}

const avatarPalette = [
  '#d9a441',
  '#6f73c9',
  '#4c8a7b',
  '#a26d8f',
  '#8a6f52',
  '#5b7fa6',
  '#b3654a',
  '#6b7b55',
]

export function avatarColor(name: string): string {
  let hash = 0
  for (let i = 0; i < name.length; i += 1) {
    hash = (hash * 31 + name.charCodeAt(i)) % 997
  }
  return avatarPalette[hash % avatarPalette.length]
}

export const deptLabel = (id: string): string =>
  ({
    cx: 'Customer Experience',
    ops: 'Operations',
    fin: 'Finance',
    rev: 'Revenue',
    people: 'People',
  })[id] ?? id

export const deptShort = (id: string): string =>
  ({ cx: 'CX', ops: 'OPS', fin: 'FIN', rev: 'REV', people: 'PPL' })[id] ?? id.toUpperCase()

export const initiativeStatusLabel = (status: string): string =>
  ({
    'on-track': 'On track',
    'at-risk': 'At risk',
    blocked: 'Blocked',
    discovery: 'Discovery',
    planned: 'Planned',
    live: 'Live',
  })[status] ?? status

export const ticketStageLabel = (stage: string): string =>
  ({
    intake: 'Intake',
    build: 'Build',
    verify: 'Verify',
    release: 'Release',
    live: 'Live',
  })[stage] ?? stage

export const gateLabel = (status: string): string =>
  ({
    passed: 'Passed',
    pending: 'Pending',
    blocked: 'Blocked',
    warning: 'Warning',
  })[status] ?? status
