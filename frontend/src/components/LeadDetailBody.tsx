import { useLeads, useTranscript } from '../lib/queries'
import { coords, dateTime, inr, num, pct, titleCase } from '../lib/format'
import { routingMeta } from '../lib/routing'
import type { Lead } from '../lib/types'
import BasisPanel from './BasisPanel'
import MiniMap from './MiniMap'
import QuadrantScatter from './QuadrantScatter'
import { Card, Empty, KeyValue, Metric, Pill } from './ui'

function statusTone(status: string | undefined) {
  if (status === 'funded') return 'green' as const
  if (status === 'rejected' || status === 'dropped') return 'red' as const
  if (status === 'assigned' || status === 'qualified') return 'blue' as const
  return 'slate' as const
}

export default function LeadDetailBody({ lead }: { lead: Lead }) {
  const population = useLeads({ limit: 1000 })
  const transcript = useTranscript(lead.phone ?? null)
  const capex = lead.offer?.capex_option
  const routing = routingMeta(lead.routing_class)
  const capacity = lead.capacity_kw ?? lead.pv_capacity_kw

  const transcriptMessages = transcript.data?.messages ?? []
  const qualification = lead.qualification ?? {}

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <Pill tone={statusTone(lead.status)}>{titleCase(lead.status)}</Pill>
        <Pill title={routing.description} tone="slate">
          {routing.label}
        </Pill>
        <Pill tone={lead.sla_eligible ? 'green' : 'slate'}>
          {lead.sla_eligible ? 'SLA eligible' : 'SLA not met'}
        </Pill>
        <span className="text-[11px] text-slate-500">
          {coords(lead.latitude, lead.longitude)} | {lead.pincode ?? 'no pincode'}
        </span>
      </div>

      <Card title={lead.entity_name ?? lead.lead_id} subtitle={lead.address ?? lead.lead_id}>
        <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
          <Metric
            label="Recommended capacity"
            value={`${num(capacity, 1)} kWp`}
            basis="from lead.capacity_kw"
          />
          <Metric
            label="Annual generation"
            value={`${num(lead.annual_generation_kwh, 0)} kWh`}
            basis={`shading applied at ${pct(lead.annual_shading_loss_pct)}`}
          />
          <Metric
            label="Payback"
            value={`${num(lead.payback_years, 2)} yr`}
            basis="simple payback on net capex after subsidy"
          />
          <Metric
            label="IRR"
            value={pct(lead.irr_pct)}
            basis="from offer cashflows, year 1 to 25"
          />
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <Card title="Offer, capex route" subtitle="Every figure labelled by the response field it comes from">
          <div className="grid grid-cols-2 gap-2 md:grid-cols-3">
            <Metric label="Gross capex" value={inr(capex?.gross_capex_rs)} basis="capex_option.gross_capex_rs" />
            <Metric
              label="Subsidy"
              value={capex && capex.subsidy_rs > 0 ? inr(capex.subsidy_rs) : 'not applicable'}
              basis="residential CFA only; C&I carries accelerated depreciation instead"
            />
            <Metric label="Net cost" value={inr(capex?.net_capex_rs)} basis="capex_option.net_capex_rs" />
            <Metric label="Indicative EMI" value={inr(capex?.monthly_emi_rs)} basis={`${capex?.loan_rate_pct ?? 'unavailable'}% over ${capex?.loan_tenure_years ?? 'unavailable'} yr`} />
            <Metric label="Monthly saving" value={inr(capex?.monthly_savings_rs)} basis="capex_option.monthly_savings_rs" />
            <Metric
              label="Gap after EMI"
              value={inr(capex?.net_monthly_benefit_rs)}
              tone={(capex?.net_monthly_benefit_rs ?? 0) >= 0 ? 'good' : 'bad'}
              basis="monthly saving minus EMI, capex_option.net_monthly_benefit_rs"
            />
          </div>
          {capex && capex.incentives.incentive_type === 'accelerated_depreciation' && (
            <p className="mt-3 rounded-lg border border-ink-700 bg-ink-900/60 px-3 py-2 text-[11px] text-slate-400">
              Year 1 accelerated depreciation shield {inr(capex.incentives.year1_tax_shield_rs)}.
              This is a tax position, not a cash grant, and is not netted into capex.
            </p>
          )}
        </Card>

        <Card title="Quadrant placement" subtitle="Propensity against financing, with this lead marked">
          {population.data ? (
            <QuadrantScatter leads={population.data.leads} highlight={lead} />
          ) : (
            <Empty>Population not available from the live engine.</Empty>
          )}
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <Card title="Qualification record" subtitle="What the funnel captured for this lead">
          <KeyValue
            rows={[
              { label: 'Lead id', value: lead.lead_id },
              { label: 'Segment', value: titleCase(lead.segment) },
              { label: 'Owned roof', value: String(qualification.owned_roof ?? 'not asked') },
              { label: 'Sanctioned load', value: `${num(qualification.sanctioned_load_kw as number, 1)} kW` },
              { label: 'Bill count', value: String(qualification.bill_count ?? 0) },
              { label: 'Roof photo', value: qualification.roof_photo_uploaded ? 'uploaded' : 'not uploaded' },
              { label: 'GST registered', value: String(qualification.gst_registered ?? 'not asked') },
              { label: 'Business vintage', value: `${num(qualification.business_vintage_years as number, 1)} yr` },
              { label: 'Phone', value: lead.phone ?? 'not captured' },
              { label: 'Consumption', value: `${num(lead.monthly_consumption_kwh, 0)} kWh/month${lead.consumption_assumed ? ' (assumed, not metered)' : ' (supplied)'}` },
            ]}
          />
        </Card>

        <Card
          title="Qualification transcript"
          subtitle={lead.phone ? `Live transcript for ${lead.phone}` : 'No phone on this lead'}
        >
          {!lead.phone ? (
            <Empty>This lead arrived from discovery with no phone, so there is no chat transcript.</Empty>
          ) : transcript.isError ? (
            <Empty>Transcript unavailable from the live engine.</Empty>
          ) : transcriptMessages.length === 0 ? (
            <Empty>No messages recorded yet for this phone.</Empty>
          ) : (
            <ol className="max-h-72 space-y-2 overflow-y-auto pr-1 scrollbar-thin">
              {transcriptMessages.map((message, index) => {
                const inbound = message.direction === 'inbound'
                return (
                  <li
                    key={`${message.created_at}-${index}`}
                    className={`flex ${inbound ? 'justify-start' : 'justify-end'}`}
                  >
                    <div
                      className={`max-w-[85%] rounded-lg px-3 py-2 text-xs ${
                        inbound
                          ? 'bg-ink-700 text-slate-100'
                          : 'bg-solar-500/15 text-solar-400'
                      }`}
                    >
                      <div className="mb-0.5 text-[10px] uppercase tracking-wider text-slate-400">
                        {inbound ? 'customer' : 'engine'} | {dateTime(message.created_at)}
                      </div>
                      {message.body}
                    </div>
                  </li>
                )
              })}
            </ol>
          )}
        </Card>
      </div>

      <Card title="Map inset" subtitle="Where this roof sits against the 5 km Sitapura coverage outline">
        <MiniMap latitude={lead.latitude} longitude={lead.longitude} height={260} />
      </Card>

      <BasisPanel lead={lead} />
    </div>
  )
}
