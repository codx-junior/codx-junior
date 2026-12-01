interface JuniorEyeProps {
  size?: 'xs' | 'sm' | 'md' | 'lg'
  live?: boolean
}

export function JuniorEye({ size = 'sm', live = true }: JuniorEyeProps) {
  return (
    <span
      className={`junior-eye junior-eye--${size} ${live ? 'is-live' : ''}`}
      aria-hidden="true"
    >
      <span className="junior-eye__halo" />
      <span className="junior-eye__iris" />
      <span className="junior-eye__core" />
    </span>
  )
}
