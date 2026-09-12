import { useState } from 'react'
import { usePartners, useScorecard, useRoutePartner, describeError } from '../lib/queries'
import { num, titleCase } from '../lib/format'
import { Button, Card, Empty, ErrorState, Field, Input, Pill, Select, Spinner } from '../components/ui'

export default function Partners() {
  const partners = usePartners()
  const scorecard = useScorecard(30)
  const route = useRoutePartner()
  const [leadId, setLeadId] = useState('DSC-DEMO-IND-001')
  const [segment, setSegment] = useState('industrial')
  const [capacity, setCapacity] = useState(200)
  const [pincode, setPincode] = useState('302022')

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-lg font-semibold text-slate-100">Partners</h1>
        <Pill tone="blue">/partners, /partners/scorecard, /partners/route</Pill>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1fr_380px]">
        <Card
          title="Registry"
          subtitle={partners.data ? `${partners.data.count} partners on file` : 'GET /api/v1/partners'}
        >
          {partners.isLoading && <Spinner />}
          {partners.isError && (
            <ErrorState message={describeError(partners.error)} onRetry={() => partners.refetch()} />
          )}
          {partners.data && (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {partners.data.partners.map((partner) => (
                <div
                  key={partner.partner_id}
                  className="rounded-lg border border-ink-700 bg-ink-900/60 p-3"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="text-sm font-semibold text-slate-100">
                        {partner.name}
                      </div>
                      <div className="text-[11px] text-slate-500">
                        {partner.partner_id}
                      </div>
                    </div>
                    <Pill tone="amber">rating {num(partner.rating, 1)}</Pill>
                  </div>
                  <dl className="mt-2 space-y-1 text-[11px] text-slate-400">
                    <div className="flex justify-between">
                      <dt>segments</dt>
                      <dd className="text-slate-300">
                        {partner.segments.map(titleCase).join(', ')}
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt>capacity band</dt>
                      <dd className="text-slate-300">
                        {partner.min_capacity_kw} to {partner.max_capacity_kw} kW
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt>pincode prefixes</dt>
                      <dd className="text-slate-300">
                        {partner.pincode_prefixes.join(', ')}
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt>daily cap</dt>
                      <dd className="text-slate-300">{partner.daily_lead_cap}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt>contact SLA</dt>
                      <dd className="text-slate-300">{partner.contact_sla_hours} h</dd>
                    </div>
                  </dl>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card title="Route a lead" subtitle="POST /api/v1/partners/route">
          <div className="space-y-3">
            <Field label="Lead id">
              <Input value={leadId} onChange={(event) => setLeadId(event.target.value)} />
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Segment">
                <Select value={segment} onChange={(event) => setSegment(event.target.value)}>
                  {['residential', 'commercial', 'industrial', 'institutional'].map((value) => (
                    <option key={value} value={value}>
                      {value}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Capacity kW">
                <Input
                  type="number"
                  value={capacity}
                  onChange={(event) => setCapacity(Number(event.target.value))}
                />
              </Field>
            </div>
            <Field label="Pincode">
              <Input value={pincode} onChange={(event) => setPincode(event.target.value)} />
            </Field>
            <Button
              disabled={route.isPending}
              onClick={() =>
                route.mutate({
                  lead_id: leadId,
                  segment,
                  capacity_kw: capacity,
                  pincode,
                })
              }
            >
              {route.isPending ? 'Routing' : 'Route lead'}
            </Button>
            {route.isError && <ErrorState message={describeError(route.error)} />}
            {route.data && (
              <div className="rounded-lg border border-ink-700 bg-ink-900/60 p-3 text-xs">
                <div className="flex items-center gap-2">
                  <Pill tone={route.data.routed ? 'green' : 'amber'}>
                    {route.data.routed ? 'routed' : 'not routed'}
                  </Pill>
                  <span className="text-slate-300">
                    {route.data.partner_id ?? route.data.reason ?? 'no partner'}
                  </span>
                </div>
                {route.data.candidates && route.data.candidates.length > 0 && (
                  <pre className="mt-2 max-h-40 overflow-auto text-[11px] text-slate-400 scrollbar-thin">
                    {JSON.stringify(route.data.candidates, null, 2)}
                  </pre>
                )}
              </div>
            )}
          </div>
        </Card>
      </div>

      <Card
        title="Scorecard, 30 days"
        subtitle="Conversions and responsiveness, from the event log"
      >
        {scorecard.isLoading && <Spinner />}
        {scorecard.isError && <ErrorState message={describeError(scorecard.error)} />}
        {scorecard.data && scorecard.data.partners.length === 0 && (
          <Empty>No partner activity in the window yet.</Empty>
        )}
        {scorecard.data && scorecard.data.partners.length > 0 && (
          <div className="overflow-x-auto rounded-lg border border-ink-700">
            <table className="w-full min-w-[720px] text-left text-xs">
              <thead className="bg-ink-900 text-[10px] uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-2.5 py-1.5">Partner</th>
                  <th className="px-2.5 py-1.5 text-right">Assigned</th>
                  <th className="px-2.5 py-1.5 text-right">Contacted</th>
                  <th className="px-2.5 py-1.5 text-right">Funded</th>
                  <th className="px-2.5 py-1.5 text-right">Dropped</th>
                  <th className="px-2.5 py-1.5 text-right">Conversion</th>
                  <th className="px-2.5 py-1.5 text-right">Avg response h</th>
                </tr>
              </thead>
              <tbody>
                {scorecard.data.partners.map((row) => (
                  <tr key={String(row.partner_id)} className="border-t border-ink-800">
                    <td className="px-2.5 py-1.5 text-slate-200">{String(row.partner_id)}</td>
                    <td className="px-2.5 py-1.5 text-right tabular-nums text-slate-300">{Number(row.assigned ?? 0)}</td>
                    <td className="px-2.5 py-1.5 text-right tabular-nums text-slate-300">{Number(row.contacted ?? 0)}</td>
                    <td className="px-2.5 py-1.5 text-right tabular-nums text-quadrant-high">{Number(row.funded ?? 0)}</td>
                    <td className="px-2.5 py-1.5 text-right tabular-nums text-slate-400">{Number(row.dropped ?? 0)}</td>
                    <td className="px-2.5 py-1.5 text-right tabular-nums text-slate-300">
                      {row.conversion_rate === undefined || row.conversion_rate === null
                        ? 'unavailable'
                        : `${num(row.conversion_rate as number, 1)}%`}
                    </td>
                    <td className="px-2.5 py-1.5 text-right tabular-nums text-slate-400">
                      {row.avg_first_response_hours === undefined || row.avg_first_response_hours === null
                        ? 'unavailable'
                        : num(row.avg_first_response_hours as number, 2)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
