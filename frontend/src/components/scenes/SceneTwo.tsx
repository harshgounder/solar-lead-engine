import { useEffect, useRef, useState } from 'react'
import Counter from '../Counter'
import { gsap, prefersReducedMotion } from '../../lib/scroll'
import { num } from '../../lib/format'
import type { Lead } from '../../lib/types'

const TERM_ORDER = ['temperature', 'inverter_efficiency', 'wiring', 'mismatch']
const HAZARD_ORDER = ['soiling', 'hail', 'canopy']

function orderTerms(applied: string[]): string[] {
  const preferred = TERM_ORDER.filter((name) => applied.includes(name))
  return [...preferred, ...applied.filter((name) => !preferred.includes(name))]
}

export default function SceneTwo({ lead }: { lead: Lead | null }) {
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

  const capex = lead?.offer?.capex_option
  const generation = capex?.annual_generation_kwh ?? lead?.annual_generation_kwh ?? null
  const payback = capex?.payback_years ?? lead?.payback_years ?? null
  const subsidy = capex?.subsidy_rs ?? null
  const applied = orderTerms(lead?.derate?.applied ?? [])
  const evidence = lead?.derate?.evidence ?? {}
  const notModelled = HAZARD_ORDER.filter((name) =>
    (lead?.derate?.not_modelled ?? []).includes(name),
  )

  const counterProgress = Math.max(0, Math.min(1, (progress - 0.08) / 0.45))
  const termProgress = Math.max(0, Math.min(1, (progress - 0.5) / 0.3))
  const hazardProgress = Math.max(0, Math.min(1, (progress - 0.8) / 0.15))

  return (
    <section
      ref={section}
      data-scene="s2"
      className="relative flex min-h-screen items-center overflow-hidden border-b border-line bg-ink"
    >
      <div
        className="pointer-events-none absolute inset-0 opacity-[0.35]"
        style={{
          backgroundImage:
            'linear-gradient(var(--color-line) 1px, transparent 1px), linear-gradient(90deg, var(--color-line) 1px, transparent 1px)',
          backgroundSize: '120px 120px',
        }}
      />
      <div className="relative mx-auto grid w-full max-w-[1200px] grid-cols-1 gap-12 px-6 py-24 sm:px-10 lg:grid-cols-[1fr_1.1fr] lg:px-16">
        <div>
          <p className="label-caps text-amber">Scene 02</p>
          <h2 className="mt-4 font-display text-h2 font-light leading-display tracking-display text-text sm:text-h1">
            One roof, and the numbers it earns.
          </h2>
          <p className="mt-5 max-w-md text-body-md text-text-muted">
            {lead
              ? `${lead.entity_name ?? lead.lead_id} in ${lead.pincode ?? 'the target area'}. Every figure carries its basis, and every unsourced term is labelled.`
              : 'The engine has not returned a scored roof yet. The scene holds its ground and states the gap rather than inventing a number.'}
          </p>
        </div>

        <div className="grid grid-cols-1 gap-px overflow-hidden rounded-md border border-line bg-line sm:grid-cols-3">
          <div className="bg-surface px-5 py-6">
            <div className="label-caps text-text-faint">Generation</div>
            <div className="mt-3 text-figure text-amber">
              <Counter value={generation} decimals={0} progress={counterProgress} />
            </div>
            <div className="figure-sm mt-1 text-text-faint">kWh / year</div>
          </div>
          <div className="bg-surface px-5 py-6">
            <div className="label-caps text-text-faint">Payback</div>
            <div className="mt-3 text-figure text-amber">
              <Counter value={payback} decimals={2} progress={counterProgress} />
            </div>
            <div className="figure-sm mt-1 text-text-faint">years</div>
          </div>
          <div className="bg-surface px-5 py-6">
            <div className="label-caps text-text-faint">Subsidy</div>
            <div className="mt-3 text-figure text-amber">
              <Counter
                value={subsidy}
                prefix="Rs "
                progress={counterProgress}
              />
            </div>
            <div className="figure-sm mt-1 text-text-faint">
              {subsidy && subsidy > 0
                ? 'capex reduction'
                : 'no capital subsidy for this segment'}
            </div>
          </div>
        </div>

        <div className="lg:col-span-2">
          <div className="flex flex-wrap items-baseline gap-x-4">
            <span className="label-caps text-text-faint">Derate terms applied</span>
            <span className="figure-sm text-text-muted">
              {lead?.derate ? num(lead.derate.value, 4) : 'unavailable'}
            </span>
          </div>
          <div className="mt-4 grid grid-cols-2 gap-px overflow-hidden rounded-md border border-line bg-line md:grid-cols-4">
            {applied.map((name, index) => {
              const term = evidence[name]
              const revealed = termProgress > index * 0.22
              const assumption = /assumption/i.test(term?.source ?? '')
              return (
                <div
                  key={name}
                  className="bg-surface-raised px-4 py-4 transition-all duration-300 ease-scene"
                  style={{
                    opacity: revealed ? 1 : 0.12,
                    transform: revealed ? 'translateY(0)' : 'translateY(10px)',
                  }}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="label-caps text-text-muted">{name}</span>
                    {assumption && (
                      <span className="rounded-sm bg-amber-dim px-1.5 py-0.5 text-label font-medium tracking-label text-text">
                        ASSUMPTION
                      </span>
                    )}
                  </div>
                  <div className="mt-2 text-figure-sm text-text">
                    {term?.value === null || term?.value === undefined
                      ? 'not evaluated'
                      : num(term.value, 4)}
                  </div>
                </div>
              )
            })}
          </div>

          <div className="mt-8">
            <span className="label-caps text-text-faint">
              Declared not modelled
            </span>
            <div className="mt-3 flex flex-wrap gap-3">
              {notModelled.map((name, index) => {
                const term = evidence[name]
                const revealed = hazardProgress > index * 0.2
                return (
                  <div
                    key={name}
                    className="max-w-sm rounded-sm border border-line bg-canopy px-4 py-3 transition-all duration-300 ease-scene"
                    style={{
                      opacity: revealed ? 1 : 0.1,
                      transform: revealed ? 'translateY(0)' : 'translateY(8px)',
                    }}
                  >
                    <div className="label-caps text-text-muted">{name}</div>
                    <div className="mt-1 text-xs text-text-faint">
                      {term?.note ?? term?.source ?? 'outside the model'}
                    </div>
                  </div>
                )
              })}
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
