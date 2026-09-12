import type { Derate, DerateTerm, Lead } from '../lib/types'
import { num } from '../lib/format'
import { LICENCES, licencesFor } from '../lib/licences'
import { Card, Pill } from './ui'

function isAssumption(term: DerateTerm): boolean {
  return /assumption/i.test(term.source)
}

function TermTable({
  title,
  testId,
  terms,
  emptyText,
}: {
  title: string
  testId: string
  terms: Array<DerateTerm | undefined>
  emptyText: string
}) {
  const rows = terms.filter((term): term is DerateTerm => Boolean(term))
  return (
    <div>
      <h4 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-300">
        {title}
      </h4>
      {rows.length === 0 ? (
        <p className="text-xs text-slate-500">{emptyText}</p>
      ) : (
        <div
          data-testid={testId}
          className="overflow-x-auto rounded-lg border border-ink-700"
        >
          <table className="w-full min-w-[540px] text-left text-xs">
            <thead className="bg-ink-900 text-[10px] uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-2.5 py-1.5">Term</th>
                <th className="px-2.5 py-1.5 text-right">Value</th>
                <th className="px-2.5 py-1.5">Unit</th>
                <th className="px-2.5 py-1.5">Source and basis</th>
                <th className="px-2.5 py-1.5 text-right">Confidence</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((term) => (
                <tr
                  key={term.name}
                  className="border-t border-ink-800 align-top"
                >
                  <td className="px-2.5 py-1.5 font-medium text-slate-200">
                    {term.name}
                    {isAssumption(term) && (
                      <span className="ml-1.5">
                        <Pill tone="amber" title="This term is a declared assumption">
                          ASSUMPTION
                        </Pill>
                      </span>
                    )}
                  </td>
                  <td className="px-2.5 py-1.5 text-right tabular-nums text-slate-100">
                    {term.value === null ? 'not evaluated' : num(term.value, 6)}
                  </td>
                  <td className="px-2.5 py-1.5 text-slate-400">{term.unit}</td>
                  <td className="px-2.5 py-1.5 text-slate-300">
                    <div>{term.source}</div>
                    {term.note && (
                      <div className="mt-0.5 text-[11px] text-slate-500">
                        {term.note}
                      </div>
                    )}
                  </td>
                  <td className="px-2.5 py-1.5 text-right tabular-nums text-slate-400">
                    {term.confidence.toFixed(2)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

export default function BasisPanel({ lead }: { lead: Lead }) {
  const derate: Derate | undefined = lead.derate
  const evidence = derate?.evidence ?? {}
  const applied = derate?.applied ?? []
  const notModelled = derate?.not_modelled ?? []
  const fallbacks = derate?.fallbacks ?? []

  const sourceText = [
    lead.shading_basis ?? '',
    ...applied.map((name) => evidence[name]?.source ?? ''),
    ...notModelled.map((name) => evidence[name]?.source ?? ''),
  ].join(' ')
  const matchedLicences = licencesFor(sourceText)
  const capexOption = lead.offer?.capex_option

  return (
    <Card
      title="Basis for every number on this lead"
      subtitle="The reference shows confident numbers with no basis. This panel is the difference."
    >
      <div className="space-y-5">
        <div>
          <h4 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-300">
            Shading basis, verbatim
          </h4>
          <code
            data-testid="shading-basis"
            className="block break-all rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 font-mono text-[11px] text-solar-400"
          >
            {lead.shading_basis ?? 'no shading basis supplied'}
          </code>
          <p className="mt-1 text-[11px] text-slate-500">
            {lead.shading_day_label
              ? `Worst of days 355, 81 and 172 resolved to day ${lead.shading_day_of_year} (${lead.shading_day_label}).`
              : 'No obstacle geometry was supplied for this roof, so the engine states the optimistic single-day default instead of hiding it.'}
          </p>
        </div>

        <TermTable
          title={`Derate terms applied (${applied.length})`}
          testId="applied-terms"
          terms={applied.map((name) => evidence[name])}
          emptyText="No derate term was applied."
        />

        <TermTable
          title={`Derate terms not modelled (${notModelled.length})`}
          testId="not-modelled-terms"
          terms={notModelled.map((name) => evidence[name])}
          emptyText="No hazard was declared out of scope."
        />

        {fallbacks.length > 0 && (
          <div className="rounded-lg border border-quadrant-risk/40 bg-quadrant-risk/5 px-3 py-2 text-xs text-quadrant-risk">
            <div className="font-semibold">
              Fell back to the flat performance ratio
            </div>
            <div className="mt-1 text-slate-300">
              Terms that could not be evaluated: {fallbacks.join(', ')}. The
              product value {derate ? num(derate.value, 6) : 'unavailable'} is
              the fallback, not the stack product.
            </div>
          </div>
        )}

        <div>
          <h4 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-300">
            Constants labelled ASSUMPTION
          </h4>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {applied
              .map((name) => evidence[name])
              .filter((term): term is DerateTerm => Boolean(term))
              .filter(isAssumption)
              .map((term) => (
                <div
                  key={term.name}
                  className="rounded-lg border border-ink-700 bg-ink-900/60 px-3 py-2"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium text-slate-200">
                      {term.name}
                    </span>
                    <Pill tone="amber">ASSUMPTION</Pill>
                  </div>
                  <div className="mt-1 text-[11px] text-slate-400">
                    {term.source}
                  </div>
                </div>
              ))}
            {capexOption && (
              <div className="rounded-lg border border-ink-700 bg-ink-900/60 px-3 py-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-slate-200">
                    loan rate and tenure
                  </span>
                  <Pill tone="amber">ASSUMPTION</Pill>
                </div>
                <div className="mt-1 text-[11px] text-slate-400">
                  {capexOption.loan_rate_pct}% over {capexOption.loan_tenure_years}{' '}
                  years, from the offer response. Turnkey capex works out at{' '}
                  {capexOption.capacity_kw > 0
                    ? `Rs ${Math.round(
                        capexOption.gross_capex_rs / capexOption.capacity_kw,
                      ).toLocaleString('en-IN')} per kW`
                    : 'unavailable'}
                  , also an engine assumption.
                </div>
              </div>
            )}
          </div>
        </div>

        <div>
          <h4 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-300">
            Sources and licences
          </h4>
          <div className="overflow-x-auto rounded-lg border border-ink-700">
            <table className="w-full min-w-[560px] text-left text-xs">
              <thead className="bg-ink-900 text-[10px] uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-2.5 py-1.5">Source</th>
                  <th className="px-2.5 py-1.5">Licence</th>
                  <th className="px-2.5 py-1.5">Used for</th>
                </tr>
              </thead>
              <tbody>
                {(matchedLicences.length ? matchedLicences : LICENCES).map(
                  (entry) => (
                    <tr key={entry.source} className="border-t border-ink-800">
                      <td className="px-2.5 py-1.5 text-slate-200">
                        {entry.source}
                        <div className="text-[11px] text-slate-500">
                          {entry.attribution}
                        </div>
                      </td>
                      <td className="px-2.5 py-1.5 text-slate-300">
                        {entry.licence}
                      </td>
                      <td className="px-2.5 py-1.5 text-slate-400">
                        {entry.where}
                      </td>
                    </tr>
                  ),
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </Card>
  )
}
