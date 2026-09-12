import { useEffect, useRef, useState } from 'react'
import { gsap, prefersReducedMotion } from '../../lib/scroll'
import { FINANCING_BAR, PROPENSITY_BAR, routingMeta } from '../../lib/routing'
import { num } from '../../lib/format'
import type { Lead } from '../../lib/types'

const W = 620
const H = 460
const PAD = 48

function px(value: number, axis: 'x' | 'y'): number {
  const ratio = Math.max(0, Math.min(100, value)) / 100
  if (axis === 'x') return PAD + ratio * (W - 2 * PAD)
  return H - PAD - ratio * (H - 2 * PAD)
}

export default function SceneThree({
  leads,
  underwriting,
}: {
  leads: Lead[]
  underwriting: Lead | null
}) {
  const section = useRef<HTMLElement | null>(null)
  const [progress, setProgress] = useState(0)

  useEffect(() => {
    if (prefersReducedMotion()) {
      setProgress(1)
      return
    }
    const ctx = gsap.context(() => {
      gsap.timeline({
        scrollTrigger: {
          trigger: section.current,
          start: 'top top',
          end: '+=150%',
          pin: true,
          scrub: 0.6,
          anticipatePin: 1,
          onUpdate: (self) => setProgress(self.progress),
        },
      })
    }, section)
    return () => ctx.revert()
  }, [])

  const points = leads.filter(
    (lead) =>
      typeof lead.propensity_score === 'number' &&
      typeof lead.financing_score === 'number',
  )

  const marked =
    underwriting &&
    typeof underwriting.propensity_score === 'number' &&
    typeof underwriting.financing_score === 'number'
      ? underwriting
      : null

  const calloutX = marked ? px(marked.propensity_score as number, 'x') : 0
  const calloutY = marked ? px(marked.financing_score as number, 'y') : 0
  const calloutProgress = Math.max(0, Math.min(1, (progress - 0.55) / 0.3))

  return (
    <section
      ref={section}
      data-scene="s3"
      className="relative flex min-h-screen items-center overflow-hidden border-b border-line bg-ink"
    >
      <div className="relative mx-auto grid w-full max-w-[1200px] grid-cols-1 items-center gap-12 px-6 py-24 sm:px-10 lg:grid-cols-[1fr_1.2fr] lg:px-16">
        <div>
          <p className="label-caps text-amber">Scene 03</p>
          <h2 className="mt-4 font-display text-h2 font-light leading-display tracking-display text-text sm:text-h1">
            The two-axis gate.
          </h2>
          <p className="mt-5 max-w-md text-body-md text-text-muted">
            Propensity on one axis, financing on the other. A roof has to clear
            both bars to be worth a visit. Some clear one and not the other,
            and those are the ones a spreadsheet hides.
          </p>

          {marked && (
            <div
              className="mt-8 rounded-md border-l-2 bg-surface px-5 py-4 transition-all duration-300 ease-scene"
              style={{
                borderColor: 'var(--color-quadrant-underwriting)',
                opacity: calloutProgress,
                transform: `translateY(${(1 - calloutProgress) * 14}px)`,
              }}
            >
              <div className="label-caps text-quadrant-underwriting">
                Underwriting case
              </div>
              <div className="mt-2 text-h2 text-text">
                {num(marked.payback_years, 2)} year payback
              </div>
              <p className="mt-2 text-sm text-text-muted">
                {marked.entity_name ?? marked.lead_id} is bright on propensity
                and fails on financing. The engine routes it to no lender
                rather than pretending the economics settle it.
              </p>
            </div>
          )}
        </div>

        <div className="rounded-md border border-line bg-canopy p-4">
          <svg
            viewBox={`0 0 ${W} ${H}`}
            className="h-auto w-full"
            role="img"
            aria-label="Scatter of propensity against financing with the underwriting case called out"
          >
            <rect x={PAD} y={PAD} width={W - 2 * PAD} height={H - 2 * PAD} fill="var(--color-ink)" />
            <line x1={px(PROPENSITY_BAR, 'x')} y1={PAD} x2={px(PROPENSITY_BAR, 'x')} y2={H - PAD} stroke="var(--color-line)" strokeDasharray="4 4" />
            <line x1={PAD} y1={px(FINANCING_BAR, 'y')} x2={W - PAD} y2={px(FINANCING_BAR, 'y')} stroke="var(--color-line)" strokeDasharray="4 4" />
            <text x={PAD} y={H - 16} fill="var(--color-text-faint)" fontSize="11">propensity</text>
            <text x={16} y={PAD} fill="var(--color-text-faint)" fontSize="11">financing</text>

            {points.map((lead, index) => {
              const reveal = Math.max(0, Math.min(1, (progress - index * 0.012) * 3))
              const isMarked = marked && lead.lead_id === marked.lead_id
              if (isMarked) return null
              return (
                <circle
                  key={lead.lead_id}
                  cx={px(lead.propensity_score as number, 'x')}
                  cy={px(lead.financing_score as number, 'y')}
                  r={4}
                  fill={routingMeta(lead.routing_class).hex}
                  fillOpacity={0.85 * reveal}
                  style={{ transition: 'fill-opacity 200ms linear' }}
                />
              )
            })}

            {marked && (
              <g
                style={{
                  opacity: calloutProgress,
                  transition: 'opacity 200ms linear',
                }}
              >
                <line
                  x1={calloutX}
                  y1={calloutY}
                  x2={W - PAD - 40}
                  y2={PAD + 60}
                  stroke="var(--color-quadrant-underwriting)"
                  strokeWidth={1}
                />
                <circle
                  cx={calloutX}
                  cy={calloutY}
                  r={7}
                  fill="var(--color-quadrant-underwriting)"
                />
                <circle
                  cx={calloutX}
                  cy={calloutY}
                  r={13}
                  fill="none"
                  stroke="var(--color-quadrant-underwriting)"
                  strokeOpacity={0.5}
                />
                <text
                  x={W - PAD - 40}
                  y={PAD + 48}
                  textAnchor="end"
                  fill="var(--color-quadrant-underwriting)"
                  fontSize="13"
                >
                  {num(marked.payback_years, 2)} year payback
                </text>
                <text
                  x={W - PAD - 40}
                  y={PAD + 66}
                  textAnchor="end"
                  fill="var(--color-text-muted)"
                  fontSize="11"
                >
                  will fail underwriting
                </text>
              </g>
            )}
          </svg>
        </div>
      </div>
    </section>
  )
}
