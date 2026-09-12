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
    <section
      className={`rounded-xl border border-ink-700 bg-ink-850/80 shadow-sm ${className}`}
    >
      {(title || right) && (
        <header className="flex items-start justify-between gap-3 border-b border-ink-700 px-4 py-3">
          <div>
            {title && (
              <h2 className="text-sm font-semibold tracking-wide text-slate-100">
                {title}
              </h2>
            )}
            {subtitle && (
              <p className="mt-0.5 text-xs text-slate-400">{subtitle}</p>
            )}
          </div>
          {right}
        </header>
      )}
      <div className="p-4">{children}</div>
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
      ? 'text-quadrant-high'
      : tone === 'bad'
        ? 'text-quadrant-risk'
        : tone === 'warn'
          ? 'text-solar-400'
          : 'text-slate-100'
  return (
    <div className="rounded-lg border border-ink-700 bg-ink-900/60 px-3 py-2.5">
      <div className="text-[11px] uppercase tracking-wider text-slate-400">
        {label}
      </div>
      <div className={`mt-1 text-lg font-semibold tabular-nums ${toneClass}`}>
        {value}
      </div>
      {basis && <div className="mt-1 text-[11px] text-slate-500">{basis}</div>}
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
    slate: 'border-ink-600 bg-ink-800 text-slate-300',
    green: 'border-quadrant-high/40 bg-quadrant-high/10 text-quadrant-high',
    red: 'border-quadrant-risk/40 bg-quadrant-risk/10 text-quadrant-risk',
    blue: 'border-quadrant-finance/40 bg-quadrant-finance/10 text-quadrant-finance',
    amber: 'border-solar-500/40 bg-solar-500/10 text-solar-400',
  }
  return (
    <span
      title={title}
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium ${tones[tone]}`}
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
      'bg-solar-500 text-ink-950 hover:bg-solar-400 disabled:opacity-40',
    ghost:
      'border border-ink-600 bg-ink-850 text-slate-200 hover:border-ink-600 hover:bg-ink-800 disabled:opacity-40',
    danger: 'bg-quadrant-risk text-white hover:opacity-90 disabled:opacity-40',
  }
  return (
    <button
      type={type}
      title={title}
      disabled={disabled}
      onClick={onClick}
      className={`rounded-md px-3 py-1.5 text-xs font-semibold transition-colors ${styles[variant]}`}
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
      <span className="text-[11px] uppercase tracking-wider text-slate-400">
        {label}
      </span>
      <div className="mt-1">{children}</div>
      {hint && <div className="mt-1 text-[11px] text-slate-500">{hint}</div>}
    </label>
  )
}

export function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      {...props}
      className={`w-full rounded-md border border-ink-600 bg-ink-900 px-2.5 py-1.5 text-sm text-slate-100 outline-none focus:border-solar-500 ${props.className ?? ''}`}
    />
  )
}

export function Select(props: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      {...props}
      className={`w-full rounded-md border border-ink-600 bg-ink-900 px-2.5 py-1.5 text-sm text-slate-100 outline-none focus:border-solar-500 ${props.className ?? ''}`}
    />
  )
}

export function Textarea(
  props: React.TextareaHTMLAttributes<HTMLTextAreaElement>,
) {
  return (
    <textarea
      {...props}
      className={`w-full rounded-md border border-ink-600 bg-ink-900 px-2.5 py-1.5 font-mono text-xs text-slate-100 outline-none focus:border-solar-500 ${props.className ?? ''}`}
    />
  )
}

export function Spinner({ label = 'Loading from the live engine' }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 text-xs text-slate-400">
      <span className="h-3 w-3 animate-spin rounded-full border-2 border-ink-600 border-t-solar-500" />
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
    <div className="rounded-lg border border-quadrant-risk/40 bg-quadrant-risk/5 px-3 py-2.5 text-xs text-quadrant-risk">
      <div className="font-semibold">Numbers unavailable</div>
      <div className="mt-1 text-slate-300">{message}</div>
      {onRetry && (
        <button
          onClick={onRetry}
          className="mt-2 rounded border border-quadrant-risk/40 px-2 py-0.5 text-[11px]"
        >
          Retry
        </button>
      )}
    </div>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-ink-600 px-3 py-6 text-center text-xs text-slate-500">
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
    <dl className="grid grid-cols-1 gap-x-4 gap-y-1.5 sm:grid-cols-2">
      {rows.map((row) => (
        <div key={row.label} className="flex items-baseline justify-between gap-3 border-b border-ink-800/70 pb-1">
          <dt className="text-[11px] text-slate-400">{row.label}</dt>
          <dd className="text-right text-xs tabular-nums text-slate-200">
            {row.value}
          </dd>
        </div>
      ))}
    </dl>
  )
}
