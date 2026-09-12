import type { ReactNode } from 'react'

export function Card({
  title,
  subtitle,
  right,
  children,
  className = '',
}: {
  title?: ReactNode
  subtitle?: ReactNode
  right?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section className={`rounded-md border border-line bg-surface ${className}`}>
      {(title || right) && (
        <header className="flex items-start justify-between gap-3 border-b border-line px-5 py-3">
          <div>
            {title && (
              <h2 className="text-sm font-semibold tracking-label text-text">
                {title}
              </h2>
            )}
            {subtitle && (
              <p className="mt-0.5 text-xs text-text-muted">{subtitle}</p>
            )}
          </div>
          {right}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  )
}

export function Metric({
  label,
  value,
  basis,
  tone = 'default',
}: {
  label: string
  value: ReactNode
  basis?: ReactNode
  tone?: 'default' | 'good' | 'bad' | 'warn'
}) {
  const toneClass =
    tone === 'good'
      ? 'text-quadrant-now'
      : tone === 'bad'
        ? 'text-quadrant-underwriting'
        : tone === 'warn'
          ? 'text-amber'
          : 'text-text'
  return (
    <div className="border-l-2 border-line bg-surface px-4 py-3">
      <div className="label-caps text-text-faint">{label}</div>
      <div className={`figure mt-2 text-lg ${toneClass}`}>{value}</div>
      {basis && <div className="mt-1 text-label text-text-faint">{basis}</div>}
    </div>
  )
}

export function Pill({
  children,
  tone = 'slate',
  title,
}: {
  children: ReactNode
  tone?: 'slate' | 'green' | 'red' | 'blue' | 'amber'
  title?: string
}) {
  const tones: Record<string, string> = {
    slate: 'border-line bg-surface-raised text-text-muted',
    green: 'border-quadrant-now/40 bg-quadrant-now/10 text-quadrant-now',
    red: 'border-quadrant-underwriting/40 bg-quadrant-underwriting/10 text-quadrant-underwriting',
    blue: 'border-quadrant-warming/40 bg-quadrant-warming/10 text-quadrant-warming',
    amber: 'border-amber/40 bg-amber/10 text-amber',
  }
  return (
    <span
      title={title}
      className={`inline-flex items-center rounded-sm border px-2 py-0.5 text-label font-medium ${tones[tone]}`}
    >
      {children}
    </span>
  )
}

export function Button({
  children,
  onClick,
  disabled,
  variant = 'primary',
  type = 'button',
  title,
}: {
  children: ReactNode
  onClick?: () => void
  disabled?: boolean
  variant?: 'primary' | 'ghost' | 'danger'
  type?: 'button' | 'submit'
  title?: string
}) {
  const styles: Record<string, string> = {
    primary:
      'bg-amber text-ink hover:bg-white disabled:opacity-40',
    ghost:
      'border border-line bg-surface text-text hover:border-text-faint disabled:opacity-40',
    danger:
      'bg-quadrant-underwriting text-ink hover:opacity-90 disabled:opacity-40',
  }
  return (
    <button
      type={type}
      title={title}
      disabled={disabled}
      onClick={onClick}
      className={`rounded-sm px-3 py-2 label-caps transition-colors duration-150 ease-scene ${styles[variant]}`}
    >
      {children}
    </button>
  )
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string
  hint?: ReactNode
  children: ReactNode
}) {
  return (
    <label className="block">
      <span className="label-caps text-text-faint">{label}</span>
      <div className="mt-1">{children}</div>
      {hint && <div className="mt-1 text-label text-text-faint">{hint}</div>}
    </label>
  )
}

export function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      {...props}
      className={`w-full rounded-sm border border-line bg-surface px-2.5 py-1.5 text-sm text-text outline-none focus:border-amber ${props.className ?? ''}`}
    />
  )
}

export function Select(props: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      {...props}
      className={`w-full rounded-sm border border-line bg-surface px-2.5 py-1.5 text-sm text-text outline-none focus:border-amber ${props.className ?? ''}`}
    />
  )
}

export function Textarea(
  props: React.TextareaHTMLAttributes<HTMLTextAreaElement>,
) {
  return (
    <textarea
      {...props}
      className={`w-full rounded-sm border border-line bg-surface px-2.5 py-1.5 font-figure text-xs text-text outline-none focus:border-amber ${props.className ?? ''}`}
    />
  )
}

export function Spinner({ label = 'Loading from the live engine' }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 label-caps text-text-faint">
      <span className="h-3 w-3 animate-spin rounded-pill border border-line border-t-amber" />
      {label}
    </div>
  )
}

export function ErrorState({
  message,
  onRetry,
}: {
  message: string
  onRetry?: () => void
}) {
  return (
    <div className="border-l-2 border-quadrant-underwriting bg-quadrant-underwriting/5 px-4 py-3 text-xs text-quadrant-underwriting">
      <div className="label-caps">Numbers unavailable</div>
      <div className="mt-1 text-text-muted">{message}</div>
      {onRetry && (
        <button
          onClick={onRetry}
          className="mt-2 rounded-sm border border-quadrant-underwriting/40 px-2 py-1 label-caps"
        >
          Retry
        </button>
      )}
    </div>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="rounded-sm border border-dashed border-line px-3 py-8 text-center label-caps text-text-faint">
      {children}
    </div>
  )
}

export function KeyValue({
  rows,
}: {
  rows: Array<{ label: string; value: ReactNode }>
}) {
  return (
    <dl className="grid grid-cols-1">
      {rows.map((row) => (
        <div
          key={row.label}
          className="flex items-baseline justify-between gap-3 border-b border-line py-1.5"
        >
          <dt className="label-caps text-text-faint">{row.label}</dt>
          <dd className="figure-sm text-right text-text">{row.value}</dd>
        </div>
      ))}
    </dl>
  )
}
