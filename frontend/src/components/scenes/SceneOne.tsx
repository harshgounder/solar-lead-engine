import { useEffect, useRef } from 'react'
import HeroMap, { type HeroMapHandle } from '../HeroMap'
import { ROUTING, ROUTING_ORDER } from '../../lib/routing'
import { gsap, prefersReducedMotion } from '../../lib/scroll'
import { goTo } from '../../lib/hash'
import type { Lead } from '../../lib/types'

export default function SceneOne({ leads }: { leads: Lead[] }) {
  const section = useRef<HTMLElement | null>(null)
  const heroCopy = useRef<HTMLDivElement | null>(null)
  const stageCopy = useRef<HTMLDivElement | null>(null)
  const map = useRef<HeroMapHandle | null>(null)

  useEffect(() => {
    const flight = (progress: number) => {
      map.current?.setFlight({
        progress,
        pins: Math.max(0.15, Math.min(1, progress * 1.35)),
      })
    }

    if (prefersReducedMotion()) {
      flight(1)
      if (heroCopy.current) heroCopy.current.style.opacity = '0'
      return
    }

    const ctx = gsap.context(() => {
      gsap.set(stageCopy.current, { opacity: 0, y: 32 })
      const timeline = gsap.timeline({
        scrollTrigger: {
          trigger: section.current,
          start: 'top top',
          end: '+=150%',
          pin: true,
          scrub: 0.6,
          anticipatePin: 1,
          onUpdate: (self) => flight(self.progress),
        },
      })
      timeline
        .to(heroCopy.current, { opacity: 0, y: -48, duration: 0.3 }, 0)
        .to(stageCopy.current, { opacity: 1, y: 0, duration: 0.25 }, 0.4)
    }, section)

    return () => {
      ctx.revert()
    }
  }, [])

  return (
    <section ref={section} data-scene="s1" className="relative h-screen overflow-hidden border-b border-line">
      <HeroMap ref={map} leads={leads} />

      <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-ink via-ink/30 to-transparent" />

      <div
        ref={heroCopy}
        className="absolute inset-x-0 bottom-0 px-6 pb-16 sm:px-10 lg:px-16"
      >
        <div className="max-w-3xl">
          <p className="label-caps text-amber">EPIP Sitapura, Jaipur</p>
          <h1 className="mt-4 font-display text-h1 font-light leading-display tracking-display text-text sm:text-display">
            Which roofs are worth money, and what each one is worth.
          </h1>
          <p className="mt-5 max-w-2xl text-body-lg text-text-muted">
            The engine screens rooftops from open data, models what each one
            generates under real weather, prices that generation, and decides
            per roof: visit, hold, or drop.
          </p>
          <div className="pointer-events-auto mt-7 flex flex-wrap items-center gap-4">
            <button
              type="button"
              onClick={() => goTo('map')}
              className="rounded-sm bg-amber px-4 py-3 label-caps text-ink transition-colors duration-150 ease-scene hover:bg-white"
            >
              Open the territory map
            </button>
            <button
              type="button"
              onClick={() => goTo('leads')}
              className="rounded-sm border border-line bg-surface px-4 py-3 label-caps text-text transition-colors duration-150 ease-scene hover:border-text-faint"
            >
              Work the lead console
            </button>
          </div>

          <ul className="mt-8 flex flex-wrap gap-x-6 gap-y-2">
            {ROUTING_ORDER.map((key) => (
              <li key={key} className="flex items-center gap-2">
                <span
                  className="inline-block h-2.5 w-2.5 rounded-pill"
                  style={{ background: ROUTING[key].hex }}
                />
                <span className="label-caps text-text-faint">
                  {ROUTING[key].short}
                </span>
              </li>
            ))}
          </ul>
        </div>
      </div>

      <div
        ref={stageCopy}
        className="absolute inset-x-0 top-1/2 -translate-y-1/2 px-6 sm:px-10 lg:px-16"
      >
        <div className="max-w-xl">
          <p className="label-caps text-amber">Scene 01</p>
          <h2 className="mt-3 font-display text-h2 font-light leading-display tracking-display text-text sm:text-h1">
            The camera drops into the industrial estate.
          </h2>
          <p className="mt-4 text-body-md text-text-muted">
            Every pin is a scored roof. As the view tightens, the estate fills
            in, one candidate at a time.
          </p>
        </div>
      </div>

      <div className="pointer-events-none absolute bottom-6 left-1/2 -translate-x-1/2 label-caps text-text-faint">
        Scroll
      </div>
    </section>
  )
}
