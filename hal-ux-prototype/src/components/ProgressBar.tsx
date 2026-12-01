interface ProgressBarProps {
  value: number
  tone?: 'accent' | 'success' | 'warning' | 'danger' | 'muted'
  thin?: boolean
}

export function ProgressBar({ value, tone = 'accent', thin = false }: ProgressBarProps) {
  return (
    <div
      className={`progress ${thin ? 'progress--thin' : ''}`}
      role="progressbar"
      aria-valuenow={value}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <span className={`progress__fill progress__fill--${tone}`} style={{ width: `${Math.max(0, Math.min(value, 100))}%` }} />
    </div>
  )
}
