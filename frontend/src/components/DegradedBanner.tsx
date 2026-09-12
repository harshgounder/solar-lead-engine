import { useEffect, useRef, useState } from 'react'
import { useStatus } from '../lib/queries'
import { describeError } from '../lib/queries'

export default function DegradedBanner() {
  const { isError, error } = useStatus()
  const [since, setSince] = useState<string | null>(null)
  const wasError = useRef(false)

  useEffect(() => {
    if (isError && !wasError.current) {
      setSince(new Date().toLocaleString('en-IN'))
      wasError.current = true
    }
    if (!isError) {
      wasError.current = false
      setSince(null)
    }
  }, [isError])

  if (!isError) return null

  return (
    <div
      role="alert"
      data-testid="degraded-banner"
      className="border-b border-quadrant-underwriting/50 bg-quadrant-underwriting/10 px-4 py-2 text-xs text-quadrant-underwriting"
    >
      <div className="mx-auto flex max-w-[1600px] items-center gap-3">
        <span className="rounded bg-quadrant-underwriting px-1.5 py-0.5 font-bold text-white">
          DEGRADED
        </span>
        <div>
          <span className="font-semibold">
            The engine is unreachable. Numbers are unavailable, not stale.
          </span>{' '}
          <span className="text-text-muted">
            {describeError(error)}
            {since ? ` Failure began ${since}.` : ''}
          </span>
        </div>
      </div>
    </div>
  )
}

export function useEngineOnline(): boolean {
  const { isError, data } = useStatus()
  return !isError && Boolean(data)
}
