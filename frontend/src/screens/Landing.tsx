import { useLeads } from '../lib/queries'
import { goTo } from '../lib/hash'
import { inr, num, pct } from '../lib/format'
import { ROUTING } from '../lib/routing'
import type { Lead } from '../lib/types'
import { Button, Card, Metric, Pill, Spinner, ErrorState } from '../components/ui'

function workedExample(leads: Lead[]): Lead | null {
  const withOffer = leads.filter((lead) => lead.offer?.capex_option)
  withOffer.sort(
    (a, b) => (b.propensity_score ?? 0) - (a.propensity_score ?? 0),
  )
  return withOffer[0] ?? null
}

export default function Landing() {
  const { data, isLoading, isError, refetch } = useLeads({ limit: 1000 })
  const leads = data?.leads ?? []
  const total = data?.total ?? 0
  const highPriority = leads.filter(
    (lead) => lead.routing_class === 'high_priority',
  ).length
  const addressable = leads.reduce(
    (sum, lead) => sum + (lead.capacity_kw ?? lead.pv_capacity_kw ?? 0),
    0,
  )
  const example = workedExample(leads)
  const capex = example?.offer?.capex_option

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-ink-700 bg-gradient-to-br from-ink-850 to-ink-900 px-6 py-8">
        <Pill tone="amber">EPIP Sitapura, Jaipur</Pill>
        <h1 className="mt-3 max-w-3xl text-3xl font-bold leading-tight text-slate-50">
          Which roofs are worth money, and what each one is worth.
        </h1>
        <p className="mt-3 max-w-3xl text-sm leading-6 text-slate-400">
          Prabha screens rooftop and SME candidates from open data, computes what
          each roof generates under real weather, prices that generation under the
          customer's own tariff and the current subsidy, and decides per roof:
          visit, hold or drop. This page reads the live engine. Every figure below
          comes from an API response, not from this page.
        </p>
        <div className="mt-5 flex flex-wrap gap-2">
          <Button onClick={() => goTo('map')}>Open the territory map</Button>
          <Button variant="ghost" onClick={() => goTo('leads')}>
            Work the lead console
          </Button>
          <Button variant="ghost" onClick={() => goTo('ops')}>
            See the funnel
          </Button>
        </div>
      </section>

      {isLoading && <Spinner label="loading live counts" />}
      {isError && (
        <ErrorState
          message="The engine is unreachable, so no live count is shown."
          onRetry={() => refetch()}
        />
      )}

      {data && (
        <>
          <section className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Metric label="Leads on file" value={total.toLocaleString('en-IN')} basis="GET /api/v1/leads total" />
            <Metric label="High priority" value={highPriority.toLocaleString('en-IN')} basis={`propensity and financing both clear the backend bars`} />
            <Metric label="Addressable capacity" value={`${num(addressable, 0)} kWp`} basis="sum of recommended capacity across the loaded leads" />
            <Metric label="Loaded in this page" value={leads.length.toLocaleString('en-IN')} basis="GET /api/v1/leads?limit=1000" />
          </section>

          <section className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <Card title="Who it is for" className="lg:col-span-1">
              <ul className="space-y-3 text-sm text-slate-300">
                <li>
                  <span className="font-semibold text-slate-100">An EPC</span> who
                  needs to know which roofs justify a site visit before sending a
                  crew.
                </li>
                <li>
                  <span className="font-semibold text-slate-100">A lender</span>{' '}
                  who needs the same file to clear underwriting without a second
                  spreadsheet.
                </li>
                <li>
                  <span className="font-semibold text-slate-100">A partner</span>{' '}
                  who receives an assigned lead with the SLA clock already running.
                </li>
              </ul>
              <div className="mt-4 space-y-1.5">
                {Object.values(ROUTING).map((route) => (
                  <div key={route.key} className="flex items-start gap-2 text-xs text-slate-400">
                    <span
                      className="mt-1 h-2.5 w-2.5 shrink-0 rounded-full"
                      style={{ background: route.hex }}
                    />
                    <span>
                      <span className="font-medium text-slate-200">
                        {route.label}.
                      </span>{' '}
                      {route.description}
                    </span>
                  </div>
                ))}
              </div>
            </Card>

            <Card
              title="One worked example"
              subtitle={example ? `Lead ${example.lead_id}, straight from the engine` : 'waiting for a lead'}
              className="lg:col-span-2"
            >
              {!example ? (
                <p className="text-sm text-slate-500">
                  No lead with an offer is on file yet. Run tools/seed_demo.py
                  against the running API.
                </p>
              ) : (
                <div className="space-y-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold text-slate-100">
                      {example.entity_name ?? example.lead_id}
                    </span>
                    <Pill tone="slate">{example.pincode ?? 'no pincode'}</Pill>
                    <Pill tone="blue">{example.segment ?? 'unclassified'}</Pill>
                  </div>
                  <div className="grid grid-cols-2 gap-2 md:grid-cols-3">
                    <Metric label="System size" value={`${num(capex?.capacity_kw, 1)} kWp`} basis="capex_option.capacity_kw" />
                    <Metric label="Gross capex" value={inr(capex?.gross_capex_rs)} basis="capex_option.gross_capex_rs" />
                    <Metric
                      label="Subsidy"
                      value={capex && capex.subsidy_rs > 0 ? inr(capex.subsidy_rs) : 'not applicable'}
                      basis="residential CFA, C&I gets accelerated depreciation"
                    />
                    <Metric label="Net cost" value={inr(capex?.net_capex_rs)} basis="capex_option.net_capex_rs" />
                    <Metric label="Indicative EMI" value={inr(capex?.monthly_emi_rs)} basis="capex_option.monthly_emi_rs" />
                    <Metric
                      label="Monthly gap after EMI"
                      value={inr(capex?.net_monthly_benefit_rs)}
                      tone={(capex?.net_monthly_benefit_rs ?? 0) >= 0 ? 'good' : 'bad'}
                      basis="monthly saving minus EMI"
                    />
                  </div>
                  <div className="flex flex-wrap gap-x-6 gap-y-1 text-xs text-slate-400">
                    <span>Payback {num(example.payback_years, 2)} yr</span>
                    <span>IRR {pct(example.irr_pct)}</span>
                    <span>
                      Generation {num(example.annual_generation_kwh, 0)} kWh/yr
                    </span>
                    <span>
                      Shading {pct(example.annual_shading_loss_pct)}
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-500">
                    Open the lead to see the full basis panel: applied derate
                    terms, terms not modelled, and every source licence.
                  </p>
                </div>
              )}
            </Card>
          </section>
        </>
      )}
    </div>
  )
}
