import { useEffect, useRef, useState } from 'react'
import {
  SIGNAL_LABELS,
  SIGNAL_ORDER,
  completedCount,
  progressOf,
  useProgress,
} from '../lib/progress'

const SIZE = 220
const RADIUS = 104
const CIRCUMFERENCE = 2 * Math.PI * RADIUS

function prefersReducedMotion(): boolean {
  if (typeof window === 'undefined' || !window.matchMedia) return false
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

// A figure that eases to the value the engine has actually reached. It is
// driven by the signal store, so it never runs ahead of real work.
function useEasedValue(target: number): number {
  const [value, setValue] = useState(target)
  const frame = useRef<number>(0)
  const current = useRef(target)

  useEffect(() => {
    if (prefersReducedMotion()) {
      current.current = target
      setValue(target)
      return
    }
    const step = () => {
      const delta = target - current.current
      if (Math.abs(delta) < 0.001) {
        current.current = target
        setValue(target)
        return
      }
      current.current += delta * 0.12
      setValue(current.current)
      frame.current = window.requestAnimationFrame(step)
    }
    frame.current = window.requestAnimationFrame(step)
    return () => window.cancelAnimationFrame(frame.current)
  }, [target])

  return value
}

export default function Loader() {
  const signals = useProgress((state) => state.signals)
  const target = progressOf(signals)
  const stage = completedCount(signals)
  const eased = useEasedValue(target)
  const [leaving, setLeaving] = useState(false)
  const [gone, setGone] = useState(false)
  const reduced = prefersReducedMotion()

  useEffect(() => {
    if (target < 1) return
    // The ring is full. Let the final figure settle, then fade into the hero.
    const hold = window.setTimeout(() => setLeaving(true), reduced ? 0 : 320)
    const remove = window.setTimeout(
      () => setGone(true),
      reduced ? 0 : 320 + 700,
    )
    return () => {
      window.clearTimeout(hold)
      window.clearTimeout(remove)
    }
  }, [target, reduced])

  if (gone) return null

  const offset = CIRCUMFERENCE * (1 - Math.min(1, Math.max(0, eased)))
  const percent = Math.round(eased * 100)

  return (
    <div
      data-testid="loader"
      aria-label="Loading the live territory"
      className="fixed inset-0 z-50 flex flex-col items-center justify-center bg-ink transition-opacity duration-700 ease-scene"
      style={{ opacity: leaving ? 0 : 1, pointerEvents: leaving ? 'none' : 'auto' }}
    >
      <div className="relative" style={{ width: SIZE, height: SIZE }}>
        <svg
          viewBox={`0 0 ${SIZE} ${SIZE}`}
          width={SIZE}
          height={SIZE}
          className="absolute inset-0"
          aria-hidden="true"
        >
          <circle
            cx={SIZE / 2}
            cy={SIZE / 2}
            r={RADIUS}
            fill="none"
            stroke="var(--color-line)"
            strokeWidth={1}
          />
          <circle
            cx={SIZE / 2}
            cy={SIZE / 2}
            r={RADIUS}
            fill="none"
            stroke="var(--color-amber)"
            strokeWidth={2}
            strokeLinecap="round"
            strokeDasharray={CIRCUMFERENCE}
            strokeDashoffset={offset}
            transform={`rotate(-90 ${SIZE / 2} ${SIZE / 2})`}
          />
          {[0, 90, 180, 270].map((angle) => (
            <line
              key={angle}
              x1={SIZE / 2}
              y1={20}
              x2={SIZE / 2}
              y2={2}
              stroke="var(--color-text-faint)"
              strokeWidth={1}
              transform={`rotate(${angle} ${SIZE / 2} ${SIZE / 2})`}
            />
          ))}
        </svg>

        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span
            data-testid="loader-percent"
            className="figure text-figure text-amber"
          >
            {String(percent).padStart(3, '0')}
          </span>
          <span className="label-caps mt-1 text-text-faint">per cent</span>
        </div>
      </div>

      <div className="label-caps mt-6 text-text-muted">Solar Lead Engine</div>
      <div className="label-caps mt-1 text-text-faint">
        Calibrating the territory
      </div>

      <ul className="mt-6 grid grid-cols-2 gap-x-8 gap-y-1.5">
        {SIGNAL_ORDER.map((name) => {
          const done = Boolean(signals[name])
          return (
            <li key={name} className="flex items-center gap-2">
              <span
                className="inline-block h-1.5 w-1.5 rounded-pill"
                style={{
                  background: done
                    ? 'var(--color-amber)'
                    : 'var(--color-text-faint)',
                }}
              />
              <span className="label-caps text-text-faint">{SIGNAL_LABELS[name]}</span>
            </li>
          )
        })}
      </ul>

      <div
        data-testid="loader-stage"
        className="figure-sm mt-4 text-text-faint"
      >
        {String(stage).padStart(2, '0')} / {String(SIGNAL_ORDER.length).padStart(2, '0')}
      </div>
    </div>
  )
}
