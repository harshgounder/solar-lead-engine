import {
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from 'recharts'
import type { Lead } from '../lib/types'
import { FINANCING_BAR, PROPENSITY_BAR, routingMeta } from '../lib/routing'

interface Point {
  x: number
  y: number
  id: string
  segment: string
  routing: string
}

function toPoint(lead: Lead): Point | null {
  if (lead.propensity_score === null || lead.propensity_score === undefined) return null
  if (lead.financing_score === null || lead.financing_score === undefined) return null
  return {
    x: lead.propensity_score,
    y: lead.financing_score,
    id: lead.lead_id,
    segment: lead.segment ?? 'unknown',
    routing: lead.routing_class ?? 'discard_or_nurture',
  }
}

export default function QuadrantScatter({
  leads,
  highlight,
  height = 260,
}: {
  leads: Lead[]
  highlight?: Lead | null
  height?: number
}) {
  const points = leads
    .map(toPoint)
    .filter((point): point is Point => Boolean(point))
  const highlightId = highlight?.lead_id
  const base = points.filter((point) => point.id !== highlightId)
  const marked = highlight ? toPoint(highlight) : null

  return (
    <div style={{ width: '100%', height }}>
      <ResponsiveContainer>
        <ScatterChart margin={{ top: 8, right: 12, bottom: 20, left: -12 }}>
          <CartesianGrid stroke="#1e2b41" strokeDasharray="2 4" />
          <XAxis
            type="number"
            dataKey="x"
            name="Propensity"
            domain={[0, 100]}
            tick={{ fill: '#94a3b8', fontSize: 10 }}
            label={{
              value: 'propensity',
              position: 'insideBottom',
              offset: -12,
              fill: '#64748b',
              fontSize: 10,
            }}
          />
          <YAxis
            type="number"
            dataKey="y"
            name="Financing"
            domain={[0, 100]}
            tick={{ fill: '#94a3b8', fontSize: 10 }}
            label={{
              value: 'financing',
              angle: -90,
              position: 'insideLeft',
              fill: '#64748b',
              fontSize: 10,
            }}
          />
          <ZAxis range={[40, 40]} />
          <ReferenceLine x={PROPENSITY_BAR} stroke="#475569" strokeDasharray="4 4" />
          <ReferenceLine y={FINANCING_BAR} stroke="#475569" strokeDasharray="4 4" />
          <Tooltip
            cursor={{ strokeDasharray: '3 3', stroke: '#475569' }}
            contentStyle={{
              background: '#101827',
              border: '1px solid #2b3a52',
              borderRadius: 8,
              fontSize: 11,
            }}
            formatter={(value: number, name: string) => [Math.round(value), name]}
            labelFormatter={() => ''}
          />
          <Scatter name="population" data={base} fill="#64748b">
            {base.map((point) => (
              <Cell
                key={point.id}
                fill={routingMeta(point.routing).hex}
                fillOpacity={0.75}
              />
            ))}
          </Scatter>
          {marked && (
            <Scatter name="this lead" data={[marked]} shape="star" fill="#f7c948">
              <Cell fill="#f7c948" />
            </Scatter>
          )}
        </ScatterChart>
      </ResponsiveContainer>
      <p className="mt-1 text-[11px] text-slate-500">
        Axes cross at the backend's own bars: propensity {PROPENSITY_BAR},
        financing {FINANCING_BAR}. The marked star is this lead.
      </p>
    </div>
  )
}
