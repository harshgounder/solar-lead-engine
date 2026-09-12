import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { useFunnel, useLeakage, useStatus, describeError } from '../lib/queries'
import { dateTime, inr } from '../lib/format'
import { Card, Empty, ErrorState, Metric, Pill, Spinner } from '../components/ui'

export default function Ops() {
  const status = useStatus()
  const funnel = useFunnel(90)
  const leakage = useLeakage(48)

  const stages = funnel.data?.funnel
    ? Object.entries(funnel.data.funnel as Record<string, number>).map(
        ([stage, count]) => ({ stage, count }),
      )
    : []

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-lg font-semibold text-slate-100">Operations</h1>
        <Pill tone="blue">/system/status, /analytics/funnel, /analytics/leakage</Pill>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card title="Engine readiness" subtitle="GET /api/v1/system/status">
          {status.isLoading && <Spinner />}
          {status.isError && (
            <ErrorState
              message={describeError(status.error)}
              onRetry={() => status.refetch()}
            />
          )}
          {status.data && (
            <div className="space-y-3">
              <div className="flex items-center gap-2">
                <Pill tone={status.data.status === 'operational' ? 'green' : 'amber'}>
                  {status.data.status}
                </Pill>
              </div>
              <div className="space-y-1">
                {Object.entries(status.data.engines).map(([name, value]) => (
                  <div
                    key={name}
                    className="flex items-center justify-between border-b border-ink-800 pb-1 text-xs"
                  >
                    <span className="text-slate-300">{name}</span>
                    <span className="text-quadrant-high">{value}</span>
                  </div>
                ))}
              </div>
              <div className="space-y-1">
                {Object.entries(status.data.integrations).map(([name, value]) => (
                  <div
                    key={name}
                    className="flex items-center justify-between border-b border-ink-800 pb-1 text-xs"
                  >
                    <span className="text-slate-300">{name}</span>
                    <span className="text-quadrant-finance">{value}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Card>

        <Card
          title="Funnel, 90 days"
          subtitle="One event per lead per stage, so a retried webhook does not double count"
          className="lg:col-span-2"
        >
          {funnel.isLoading && <Spinner />}
          {funnel.isError && (
            <ErrorState message={describeError(funnel.error)} onRetry={() => funnel.refetch()} />
          )}
          {funnel.data && (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
                <Metric
                  label="Assigned to funded"
                  value={`${funnel.data.assigned_to_funded_pct}%`}
                  basis="funnel.assigned_to_funded_pct"
                />
                <Metric
                  label="Cost per funded"
                  value={
                    funnel.data.cost_per_funded_customer_rs === null
                      ? 'not yet known'
                      : inr(funnel.data.cost_per_funded_customer_rs as number)
                  }
                  basis={String(funnel.data.note ?? '')}
                />
                <Metric
                  label="Acquisition cost"
                  value={inr(funnel.data.total_acquisition_cost_rs as number)}
                  basis="funnel.total_acquisition_cost_rs"
                />
                <Metric
                  label="Funded amount"
                  value={inr(funnel.data.total_funded_amount_rs as number)}
                  basis="funnel.total_funded_amount_rs"
                />
              </div>
              {stages.length === 0 ? (
                <Empty>The funnel has no events in this window.</Empty>
              ) : (
                <div style={{ width: '100%', height: 240 }}>
                  <ResponsiveContainer>
                    <BarChart data={stages} margin={{ top: 8, right: 8, bottom: 8, left: -16 }}>
                      <CartesianGrid stroke="#1e2b41" strokeDasharray="2 4" vertical={false} />
                      <XAxis dataKey="stage" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                      <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} allowDecimals={false} />
                      <Tooltip
                        contentStyle={{
                          background: '#101827',
                          border: '1px solid #2b3a52',
                          borderRadius: 8,
                          fontSize: 11,
                        }}
                      />
                      <Bar dataKey="count" fill="#e9a825" radius={[3, 3, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          )}
        </Card>
      </div>

      <Card
        title="Leakage, 48 hours stale"
        subtitle="GET /api/v1/analytics/leakage"
      >
        {leakage.isLoading && <Spinner />}
        {leakage.isError && (
          <ErrorState message={describeError(leakage.error)} onRetry={() => leakage.refetch()} />
        )}
        {leakage.data && (
          <div className="space-y-4">
            <div className="grid grid-cols-3 gap-2">
              <Metric label="Untouched" value={leakage.data.untouched_count ?? 0} basis="assigned but never contacted" />
              <Metric label="Stalled" value={leakage.data.stalled_count ?? 0} basis="contacted, then frozen mid funnel" />
              <Metric label="Unrouted" value={leakage.data.unrouted_count ?? 0} basis="qualified but never assigned" />
            </div>
            <div className="text-[11px] text-slate-500">
              Snapshot generated {dateTime(leakage.data.generated_at as string)}
            </div>
            {[...(leakage.data.untouched ?? [])].slice(0, 6).length > 0 && (
              <div className="overflow-x-auto rounded-lg border border-ink-700">
                <table className="w-full min-w-[640px] text-left text-xs">
                  <thead className="bg-ink-900 text-[10px] uppercase tracking-wider text-slate-400">
                    <tr>
                      <th className="px-2.5 py-1.5">Lead</th>
                      <th className="px-2.5 py-1.5">Partner</th>
                      <th className="px-2.5 py-1.5">Status</th>
                      <th className="px-2.5 py-1.5 text-right">Idle hours</th>
                      <th className="px-2.5 py-1.5 text-right">SLA limit</th>
                      <th className="px-2.5 py-1.5">Severity</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[...(leakage.data.untouched ?? [])].slice(0, 6).map((record) => (
                      <tr key={String(record.lead_id)} className="border-t border-ink-800">
                        <td className="px-2.5 py-1.5 text-slate-200">{String(record.lead_id)}</td>
                        <td className="px-2.5 py-1.5 text-slate-400">{String(record.partner_id ?? 'none')}</td>
                        <td className="px-2.5 py-1.5 text-slate-400">{String(record.current_status ?? '')}</td>
                        <td className="px-2.5 py-1.5 text-right tabular-nums text-slate-200">{String(record.idle_hours ?? '')}</td>
                        <td className="px-2.5 py-1.5 text-right tabular-nums text-slate-400">{String(record.sla_limit_hours ?? '')}</td>
                        <td className="px-2.5 py-1.5">
                          <Pill tone={record.severity === 'critical' ? 'red' : 'amber'}>
                            {String(record.severity ?? 'warning')}
                          </Pill>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {[...(leakage.data.untouched ?? [])].length === 0 && (
              <Empty>No lead is sitting untouched past its first response window.</Empty>
            )}
          </div>
        )}
      </Card>
    </div>
  )
}
