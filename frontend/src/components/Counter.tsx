function clamp01(value: number): number {
  return Math.max(0, Math.min(1, value))
}

function easeOutCubic(t: number): number {
  return 1 - Math.pow(1 - t, 3)
}

// A figure driven by scroll position, not a timer. It shows value times the
// eased progress of its scene, so the user drives it and it rests at the true
// number when the scene completes.
export default function Counter({
  value,
  decimals = 0,
  prefix = '',
  suffix = '',
  progress = 1,
  className = '',
}: {
  value: number | null | undefined
  decimals?: number
  prefix?: string
  suffix?: string
  progress?: number
  className?: string
}) {
  const safe = typeof value === 'number' && Number.isFinite(value) ? value : 0
  const display = safe * easeOutCubic(clamp01(progress))
  const text = display.toLocaleString('en-IN', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })

  return (
    <span className={`figure tabular-nums ${className}`}>
      {prefix}
      {text}
      {suffix}
    </span>
  )
}
