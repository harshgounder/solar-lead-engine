import { useMemo, useState } from 'react'
import { useLeads, useRoutePartner, describeError } from '../lib/queries'
import { goTo } from '../lib/hash'
import { inr, num, score, titleCase } from '../lib/format'
import { ROUTING_ORDER, routingMeta } from '../lib/routing'
import type { RoutingClass } from '../lib/types'
import { Button, Card, Empty, ErrorState, Pill, Select, Spinner } from '../components/ui'

const PAGE = 25

type SortKey = 'lead_id' | 'capacity_kw' | 'propensity_score' | 'financing_score' | 'payback_years'

function csvCell(value: unknown): string {
  const text = value === null || value === undefined ? '' : String(value)
  return `"${text.replace(/"/g, '""')}"`
}

export default function Leads() {
  const [offset, setOffset] = useState(0)
  const [minPropensity, setMinPropensity] = useState(0)
  const [routingClass, setRoutingClass] = useState<RoutingClass | ''>('')
  const [pincode, setPincode] = useState('')
  const [sortKey, setSortKey] = useState<SortKey>('propensity_score')
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc')
  const [selected, setSelected] = useState<Record<string, boolean>>({})
  const [assignNote, setAssignNote] = useState<string | null>(null)

  const query = {
    limit: PAGE,
    offset,
    minimum_propensity_score: minPropensity,
    routing_class: routingClass || null,
    pincode: pincode || null,
  }
  const { data, isLoading, isError, error, refetch, isFetching } = useLeads(query)
  const all = useLeads({ limit: 1000 })
  const route = useRoutePartner()

  const rows = useMemo(() => {
    const list = [...(data?.leads ?? [])]
    list.sort((a, b) => {
      const left = (a[sortKey] ?? 0) as number | string
      const right = (b[sortKey] ?? 0) as number | string
      if (typeof left === 'string' || typeof right === 'string') {
        return String(left).localeCompare(String(right)) * (sortDir === 'asc' ? 1 : -1)
      }
      return (left - right) * (sortDir === 'asc' ? 1 : -1)
    })
    return list
  }, [data, sortKey, sortDir])

  const counts = useMemo(() => {
    const population = all.data?.leads ?? []
    const tally: Record<string, number> = {}
    population.forEach((lead) => {
      const key = lead.routing_class ?? 'discard_or_nurture'
      tally[key] = (tally[key] ?? 0) + 1
    })
    return tally
  }, [all.data])

  const toggleSort = (key: SortKey) => {
    if (key === sortKey) {
      setSortDir((direction) => (direction === 'asc' ? 'desc' : 'asc'))
    } else {
      setSortKey(key)
      setSortDir('desc')
    }
  }

  const toggleRow = (leadId: string) => {
    setSelected((current) => ({ ...current, [leadId]: !current[leadId] }))
  }

  const selectedIds = Object.keys(selected).filter((id) => selected[id])
  const selectedLeads = [
    ...(data?.leads ?? []),
    ...(all.data?.leads ?? []),
  ].filter(
    (lead, index, array) =>
      selectedIds.includes(lead.lead_id) &&
      array.findIndex((item) => item.lead_id === lead.lead_id) === index,
  )

  const exportCsv = () => {
    const header = [
      'lead_id', 'entity_name', 'pincode', 'segment', 'capacity_kw',
      'propensity_score', 'financing_score', 'routing_class', 'status',
      'payback_years', 'irr_pct', 'annual_generation_kwh',
    ]
    const lines = [header.join(',')]
    rows.forEach((lead) => {
      lines.push(
        [
          lead.lead_id,
          lead.entity_name,
          lead.pincode,
          lead.segment,
          lead.capacity_kw ?? lead.pv_capacity_kw,
          lead.propensity_score,
          lead.financing_score,
          lead.routing_class,
          lead.status,
          lead.payback_years,
          lead.irr_pct,
          lead.annual_generation_kwh,
        ]
          .map(csvCell)
          .join(','),
      )
    })
    const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = 'prabha-leads.csv'
    anchor.click()
    URL.revokeObjectURL(url)
  }

  const bulkAssign = async () => {
    setAssignNote('routing selected leads through /api/v1/partners/route')
    let routed = 0
    let failed = 0
    for (const lead of selectedLeads) {
      try {
        const result = await route.mutateAsync({
          lead_id: lead.lead_id,
          segment: lead.segment ?? 'residential',
          pincode: lead.pincode ?? null,
          capacity_kw: lead.capacity_kw ?? lead.pv_capacity_kw ?? 0,
        })
        if (result.routed) routed += 1
        else failed += 1
      } catch {
        failed += 1
      }
    }
    setAssignNote(`bulk assign finished: ${routed} routed, ${failed} not routed`)
    setSelected({})
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-lg font-semibold text-slate-100">Lead console</h1>
        <span className="text-xs text-slate-400">
          {data ? `${data.total} leads match the filter` : 'reading the engine'}
        </span>
        {isFetching && <Spinner label="refreshing" />}
      </div>

      <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
        {ROUTING_ORDER.map((key) => (
          <button
            key={key}
            onClick={() => {
              setRoutingClass((current) => (current === key ? '' : key))
              setOffset(0)
            }}
            className={`rounded-lg border px-3 py-2 text-left transition-colors ${
              routingClass === key
                ? 'border-solar-500 bg-ink-800'
                : 'border-ink-700 bg-ink-850 hover:border-ink-600'
            }`}
          >
            <span className="flex items-center gap-2 text-xs text-slate-300">
              <span
                className="h-2.5 w-2.5 rounded-full"
                style={{ background: routingMeta(key).hex }}
              />
              {routingMeta(key).label}
            </span>
            <span className="mt-1 block text-lg font-semibold tabular-nums text-slate-100">
              {counts[key] ?? 0}
            </span>
            <span className="block text-[10px] text-slate-500">
              of {all.data?.total ?? 0} shown
            </span>
          </button>
        ))}
      </div>

      <Card
        title="Filters"
        right={
          <div className="flex gap-2">
            <Button variant="ghost" onClick={exportCsv} disabled={rows.length === 0}>
              Export CSV
            </Button>
            <Button
              onClick={bulkAssign}
              disabled={selectedIds.length === 0 || route.isPending}
            >
              Bulk assign ({selectedIds.length})
            </Button>
          </div>
        }
      >
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <label className="block">
            <span className="text-[11px] uppercase tracking-wider text-slate-400">
              Minimum propensity
            </span>
            <input
              type="number"
              min={0}
              max={100}
              value={minPropensity}
              onChange={(event) => {
                setMinPropensity(Number(event.target.value))
                setOffset(0)
              }}
              className="mt-1 w-full rounded-md border border-ink-600 bg-ink-900 px-2.5 py-1.5 text-sm text-slate-100 outline-none focus:border-solar-500"
            />
          </label>
          <label className="block">
            <span className="text-[11px] uppercase tracking-wider text-slate-400">
              Routing class
            </span>
            <Select
              className="mt-1"
              value={routingClass}
              onChange={(event) => {
                setRoutingClass(event.target.value as RoutingClass | '')
                setOffset(0)
              }}
            >
              <option value="">All classes</option>
              {ROUTING_ORDER.map((key) => (
                <option key={key} value={key}>
                  {ROUTING_ORDER.includes(key) ? routingMeta(key).label : key}
                </option>
              ))}
            </Select>
          </label>
          <label className="block">
            <span className="text-[11px] uppercase tracking-wider text-slate-400">
              Pincode
            </span>
            <input
              value={pincode}
              onChange={(event) => {
                setPincode(event.target.value)
                setOffset(0)
              }}
              placeholder="302022"
              className="mt-1 w-full rounded-md border border-ink-600 bg-ink-900 px-2.5 py-1.5 text-sm text-slate-100 outline-none focus:border-solar-500"
            />
          </label>
        </div>
        {assignNote && (
          <p className="mt-2 text-[11px] text-slate-400">{assignNote}</p>
        )}
      </Card>

      {isLoading && <Spinner />}
      {isError && (
        <ErrorState message={describeError(error)} onRetry={() => refetch()} />
      )}

      {data && data.leads.length === 0 && <Empty>No lead matches this filter.</Empty>}

      {data && data.leads.length > 0 && (
        <Card
          title={`Leads, page ${Math.floor(offset / PAGE) + 1}`}
          subtitle="Click a column header to sort. Selection drives the bulk assign."
          right={
            <div className="flex items-center gap-2">
              <Button
                variant="ghost"
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - PAGE))}
              >
                Previous
              </Button>
              <Button
                variant="ghost"
                disabled={!data.has_more}
                onClick={() => setOffset(offset + PAGE)}
              >
                Next
              </Button>
            </div>
          }
        >
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1060px] text-left text-xs">
              <thead className="bg-ink-900 text-[10px] uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-2 py-2">
                    <input
                      type="checkbox"
                      aria-label="select page"
                      checked={rows.length > 0 && rows.every((lead) => selected[lead.lead_id])}
                      onChange={(event) => {
                        const next: Record<string, boolean> = { ...selected }
                        rows.forEach((lead) => {
                          next[lead.lead_id] = event.target.checked
                        })
                        setSelected(next)
                      }}
                    />
                  </th>
                  <th
                    className="cursor-pointer px-2 py-2"
                    onClick={() => toggleSort('lead_id')}
                  >
                    Lead {sortKey === 'lead_id' ? (sortDir === 'asc' ? '^' : 'v') : ''}
                  </th>
                  <th className="px-2 py-2">Pincode</th>
                  <th className="px-2 py-2">Segment</th>
                  <th
                    className="cursor-pointer px-2 py-2 text-right"
                    onClick={() => toggleSort('capacity_kw')}
                  >
                    kWp {sortKey === 'capacity_kw' ? (sortDir === 'asc' ? '^' : 'v') : ''}
                  </th>
                  <th
                    className="cursor-pointer px-2 py-2 text-right"
                    onClick={() => toggleSort('propensity_score')}
                  >
                    Propensity {sortKey === 'propensity_score' ? (sortDir === 'asc' ? '^' : 'v') : ''}
                  </th>
                  <th
                    className="cursor-pointer px-2 py-2 text-right"
                    onClick={() => toggleSort('financing_score')}
                  >
                    Financing {sortKey === 'financing_score' ? (sortDir === 'asc' ? '^' : 'v') : ''}
                  </th>
                  <th
                    className="cursor-pointer px-2 py-2 text-right"
                    onClick={() => toggleSort('payback_years')}
                  >
                    Payback {sortKey === 'payback_years' ? (sortDir === 'asc' ? '^' : 'v') : ''}
                  </th>
                  <th className="px-2 py-2">Routing</th>
                  <th className="px-2 py-2 text-right">Net monthly</th>
                  <th className="px-2 py-2">Status</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((lead) => {
                  const meta = routingMeta(lead.routing_class)
                  return (
                    <tr
                      key={lead.lead_id}
                      className="border-t border-ink-800 hover:bg-ink-800/40"
                    >
                      <td className="px-2 py-2">
                        <input
                          type="checkbox"
                          aria-label={`select ${lead.lead_id}`}
                          checked={Boolean(selected[lead.lead_id])}
                          onChange={() => toggleRow(lead.lead_id)}
                        />
                      </td>
                      <td className="px-2 py-2">
                        <button
                          className="text-left text-slate-200 hover:text-solar-400"
                          onClick={() => goTo('lead', lead.lead_id)}
                        >
                          {lead.entity_name ?? lead.lead_id}
                          <span className="block text-[10px] text-slate-500">
                            {lead.lead_id}
                          </span>
                        </button>
                      </td>
                      <td className="px-2 py-2 text-slate-400">{lead.pincode ?? 'none'}</td>
                      <td className="px-2 py-2 text-slate-400">{titleCase(lead.segment)}</td>
                      <td className="px-2 py-2 text-right tabular-nums text-slate-200">
                        {num(lead.capacity_kw ?? lead.pv_capacity_kw, 1)}
                      </td>
                      <td className="px-2 py-2 text-right tabular-nums text-slate-200">
                        {score(lead.propensity_score)}
                      </td>
                      <td className="px-2 py-2 text-right tabular-nums text-slate-200">
                        {score(lead.financing_score)}
                      </td>
                      <td className="px-2 py-2 text-right tabular-nums text-slate-200">
                        {num(lead.payback_years, 2)}
                      </td>
                      <td className="px-2 py-2">
                        <Pill title={meta.description} tone="slate">
                          <span
                            className="mr-1 inline-block h-2 w-2 rounded-full"
                            style={{ background: meta.hex }}
                          />
                          {meta.short}
                        </Pill>
                      </td>
                      <td className="px-2 py-2 text-right tabular-nums text-slate-200">
                        {inr(lead.net_monthly_benefit_rs)}
                      </td>
                      <td className="px-2 py-2 text-slate-400">{lead.status ?? 'new'}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  )
}
