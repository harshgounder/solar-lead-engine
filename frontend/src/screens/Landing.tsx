import { useEffect, useMemo } from 'react'
import Loader from '../components/Loader'
import SceneOne from '../components/scenes/SceneOne'
import SceneTwo from '../components/scenes/SceneTwo'
import SceneThree from '../components/scenes/SceneThree'
import { useHeatmap, useLeads } from '../lib/queries'
import { useProgress } from '../lib/progress'
import { useSmoothScroll } from '../lib/scroll'
import { goTo } from '../lib/hash'
import { SITAPURA } from '../lib/mapStyles'
import type { Lead } from '../lib/types'

function workedExample(leads: Lead[]): Lead | null {
  const withOffer = leads.filter((lead) => lead.offer?.capex_option)
  const positive = withOffer.filter(
    (lead) => lead.routing_class === 'high_priority',
  )
  const pool = positive.length ? positive : withOffer.length ? withOffer : leads
  return (
    [...pool].sort(
      (a, b) => (b.propensity_score ?? 0) - (a.propensity_score ?? 0),
    )[0] ?? null
  )
}

function underwritingCase(leads: Lead[]): Lead | null {
  return (
    leads.find(
      (lead) =>
        lead.routing_class === 'high_propensity_finance_risk' &&
        typeof lead.payback_years === 'number',
    ) ??
    leads.find(
      (lead) =>
        (lead.propensity_score ?? 0) >= 55 &&
        (lead.financing_score ?? 100) < 50,
    ) ??
    null
  )
}

// The viewport query the loader waits on is a real one: the same target-area
// box the map is showing, requested from the heatmap endpoint.
function targetBbox() {
  const lat = SITAPURA.latitude
  const lng = SITAPURA.longitude
  const dLat = SITAPURA.radius_m / 111_320
  const dLng = SITAPURA.radius_m / (111_320 * Math.cos((lat * Math.PI) / 180))
  return {
    min_lon: Number((lng - dLng).toFixed(6)),
    min_lat: Number((lat - dLat).toFixed(6)),
    max_lon: Number((lng + dLng).toFixed(6)),
    max_lat: Number((lat + dLat).toFixed(6)),
    limit: 2000,
  }
}

export default function Landing() {
  useSmoothScroll()
  const leadsQuery = useLeads({ limit: 1000 })
  const bbox = useMemo(targetBbox, [])
  const heat = useHeatmap(bbox)
  const mark = useProgress((state) => state.mark)

  const leads = leadsQuery.data?.leads ?? []
  const worked = workedExample(leads)
  const underwriting = underwritingCase(leads)

  useEffect(() => {
    if (leadsQuery.isSuccess || leadsQuery.isError) mark('leads')
  }, [leadsQuery.isSuccess, leadsQuery.isError, mark])

  useEffect(() => {
    if (heat.isSuccess || heat.isError) mark('viewport')
  }, [heat.isSuccess, heat.isError, mark])

  return (
    <div className="bg-ink">
      <Loader />
      <SceneOne leads={leads} />
      <SceneTwo lead={worked} />
      <SceneThree leads={leads} underwriting={underwriting} />

      <section className="relative flex min-h-[70vh] items-center bg-ink px-6 py-24 sm:px-10 lg:px-16">
        <div className="mx-auto w-full max-w-[1200px]">
          <p className="label-caps text-amber">The console</p>
          <h2 className="mt-4 max-w-2xl font-display text-h2 font-light leading-display tracking-display text-text sm:text-h1">
            The map is the pitch. The console is the work.
          </h2>
          <p className="mt-5 max-w-2xl text-body-md text-text-muted">
            Every lead carries the terms that were applied, the hazards that
            were declared out of scope, and the licence behind each number.
          </p>
          <div className="mt-8 flex flex-wrap gap-4">
            <button
              type="button"
              onClick={() => goTo('map')}
              className="rounded-sm bg-amber px-4 py-3 label-caps text-ink transition-colors duration-150 ease-scene hover:bg-white"
            >
              Open the territory map
            </button>
            <button
              type="button"
              onClick={() => goTo('ops')}
              className="rounded-sm border border-line bg-surface px-4 py-3 label-caps text-text transition-colors duration-150 ease-scene hover:border-text-faint"
            >
              See the funnel
            </button>
          </div>

          <div className="mt-16 flex flex-col gap-2 border-t border-line pt-6 text-text-faint sm:flex-row sm:items-center sm:justify-between">
            <span className="label-caps">
              Solar Lead Engine. The real product name is a single rename away.
            </span>
            <span className="figure-sm">
              {leads.length.toLocaleString('en-IN')} lead records on file
            </span>
          </div>
        </div>
      </section>
    </div>
  )
}
