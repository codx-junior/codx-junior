import type { ReactNode } from 'react'

type Tone = 'success' | 'warning' | 'danger' | 'neutral' | 'info' | 'accent'

interface StatusChipProps {
  children: ReactNode
  tone?: Tone
  dot?: boolean
  className?: string
}

export function StatusChip({ children, tone = 'neutral', dot = false, className = '' }: StatusChipProps) {
  return (
    <span className={`chip chip--${tone} ${className}`}>
      {dot && <span className="chip__dot" />}
      {children}
    </span>
  )
}

export const initiativeTone = (status: string): Tone =>
  ({
    'on-track': 'success',
    'at-risk': 'warning',
    blocked: 'danger',
    discovery: 'info',
    planned: 'neutral',
    live: 'success',
  })[status] as Tone ?? 'neutral'

export const gateTone = (status: string): Tone =>
  ({
    passed: 'success',
    pending: 'warning',
    blocked: 'danger',
    warning: 'warning',
  })[status] as Tone ?? 'neutral'

export const priorityTone = (priority: string): Tone =>
  ({ P1: 'danger', P2: 'warning', P3: 'neutral' })[priority] as Tone ?? 'neutral'

export const riskTone = (risk: string): Tone =>
  ({ high: 'danger', medium: 'warning', low: 'success' })[risk] as Tone ?? 'neutral'
