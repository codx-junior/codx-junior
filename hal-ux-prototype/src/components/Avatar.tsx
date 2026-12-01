import { avatarColor, initials } from '../lib/format'
import { JuniorEye } from './JuniorEye'

interface AvatarProps {
  name: string
  size?: 'sm' | 'md' | 'lg'
  kind?: 'human' | 'junior' | 'agent'
  className?: string
}

export function Avatar({ name, size = 'md', kind = 'human', className = '' }: AvatarProps) {
  if (kind === 'junior') {
    return (
      <span className={`avatar avatar--${size} avatar--junior ${className}`} title={name}>
        <JuniorEye size={size === 'lg' ? 'md' : 'xs'} />
      </span>
    )
  }

  const color = kind === 'agent' ? '#506356' : avatarColor(name)

  return (
    <span
      className={`avatar avatar--${size} ${kind === 'agent' ? 'avatar--agent' : ''} ${className}`}
      style={{ backgroundColor: color }}
      title={`${name}${kind === 'agent' ? ' · AI teammate' : ''}`}
    >
      {initials(name)}
    </span>
  )
}

interface AvatarStackProps {
  names: string[]
  max?: number
  size?: 'sm' | 'md'
}

export function AvatarStack({ names, max = 4, size = 'sm' }: AvatarStackProps) {
  const visible = names.slice(0, max)
  const extra = names.length - visible.length
  return (
    <span className="avatar-stack" aria-label={names.join(', ')}>
      {visible.map((name) => (
        <Avatar
          key={name}
          name={name}
          size={size}
          kind={name.toLowerCase().includes('junior') ? 'junior' : name.toLowerCase().includes('agent') ? 'agent' : 'human'}
        />
      ))}
      {extra > 0 && <span className={`avatar avatar--${size} avatar--count`}>+{extra}</span>}
    </span>
  )
}
