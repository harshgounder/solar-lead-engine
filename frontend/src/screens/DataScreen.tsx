import { useRef, useState } from 'react'
import {
  useIngestCandidates,
  useIngestFile,
  useIngestSchema,
  useLeads,
  describeError,
} from '../lib/queries'
import { Button, Card, Empty, ErrorState, Field, KeyValue, Metric, Spinner, Textarea } from '../components/ui'

const EXAMPLE = JSON.stringify(
  [
    {
      building_id: 'LIVE-001',
      latitude: 26.7833,
      longitude: 75.8667,
      roof_area_m2: 900,
      segment: 'factory',
      pincode: '302022',
      sanctioned_load_kw: 150,
      monthly_consumption_kwh: 16000,
      gst_registered: true,
      business_vintage_years: 6,
    },
  ],
  null,
  2,
)

function parseCsv(text: string): Array<Record<string, string>> {
  const lines = text.trim().split(/\r?\n/).filter(Boolean)
  if (lines.length < 2) return []
  const split = (line: string): string[] => {
    const cells: string[] = []
    let current = ''
    let quoted = false
    for (const char of line) {
      if (char === '"') quoted = !quoted
      else if (char === ',' && !quoted) {
        cells.push(current)
        current = ''
      } else current += char
    }
    cells.push(current)
    return cells.map((cell) => cell.replace(/^"|"$/g, '').trim())
  }
  const header = split(lines[0])
  return lines.slice(1).map((line) => {
    const cells = split(line)
    const record: Record<string, string> = {}
    header.forEach((key, index) => {
      record[key] = cells[index] ?? ''
    })
    return record
  })
}

export default function DataScreen() {
  const schema = useIngestSchema()
  const candidates = useIngestCandidates()
  const fileIngest = useIngestFile()
  const leads = useLeads({ limit: 1 })
  const [text, setText] = useState(EXAMPLE)
  const [path, setPath] = useState('backend/demo_data/target_universe.csv')
  const [fileNote, setFileNote] = useState<string | null>(null)
  const fileInput = useRef<HTMLInputElement | null>(null)

  const lastResponse =
    (candidates.data ?? fileIngest.data) as Record<string, unknown> | undefined

  const submitRecords = () => {
    try {
      const records = JSON.parse(text) as Array<Record<string, unknown>>
      candidates.mutate({ records, data_mode: 'offline', auto_route: false, include_leads: false })
    } catch (error) {
      setFileNote(`the JSON did not parse: ${String(error)}`)
    }
  }

  const onFile = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    if (!file) return
    const content = await file.text()
    const records = parseCsv(content)
    if (records.length === 0) {
      setFileNote('the file held no data rows')
      return
    }
    setFileNote(`${file.name}: ${records.length} rows parsed in the browser and posted to /ingest/candidates`)
    candidates.mutate({ records, data_mode: 'offline', auto_route: false, include_leads: false })
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-lg font-semibold text-slate-100">Data ingest</h1>
        {(candidates.isPending || fileIngest.isPending) && <Spinner label="ingesting" />}
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card
          title="Ingest candidate records"
          subtitle="POST /api/v1/ingest/candidates, offline mode, the same call the seed uses"
        >
          <Field label="JSON records">
            <Textarea rows={12} value={text} onChange={(event) => setText(event.target.value)} />
          </Field>
          <div className="mt-3 flex items-center gap-2">
            <Button onClick={submitRecords} disabled={candidates.isPending}>
              Ingest records
            </Button>
            <Button variant="ghost" onClick={() => setText(EXAMPLE)}>
              Reset example
            </Button>
          </div>
          {candidates.isError && (
            <div className="mt-3">
              <ErrorState message={describeError(candidates.error)} />
            </div>
          )}
          {candidates.data && (
            <div className="mt-3 grid grid-cols-2 gap-2 md:grid-cols-4">
              <Metric label="Ingested" value={Number(candidates.data.ingested ?? 0)} basis="response.ingested" />
              <Metric label="Skipped" value={Number(candidates.data.skipped ?? 0)} basis="response.skipped" />
              <Metric label="SLA eligible" value={Number(candidates.data.sla_eligible ?? 0)} basis="response.sla_eligible" />
              <Metric label="Addressable" value={`${Number(candidates.data.total_addressable_kw ?? 0).toFixed(1)} kWp`} basis="response.total_addressable_kw" />
            </div>
          )}
        </Card>

        <div className="space-y-4">
          <Card
            title="Upload a file"
            subtitle="POST /ingest/candidates with rows parsed in the browser, or POST /ingest/file by server path"
          >
            <input
              ref={fileInput}
              type="file"
              accept=".csv,text/csv"
              onChange={onFile}
              className="block w-full cursor-pointer rounded-md border border-ink-600 bg-ink-900 px-2.5 py-1.5 text-xs text-slate-300"
            />
            <div className="mt-3">
              <Field label="Or a path on the server" hint="the API reads the file from disk">
                <Textarea rows={2} value={path} onChange={(event) => setPath(event.target.value)} />
              </Field>
              <div className="mt-2">
                <Button
                  variant="ghost"
                  disabled={fileIngest.isPending}
                  onClick={() =>
                    fileIngest.mutate({
                      path,
                      data_mode: 'offline',
                      auto_route: false,
                      include_leads: false,
                      limit: 500,
                    })
                  }
                >
                  Ingest from server path
                </Button>
              </div>
            </div>
            {fileNote && <p className="mt-2 text-[11px] text-slate-400">{fileNote}</p>}
            {fileIngest.isError && (
              <div className="mt-3">
                <ErrorState message={describeError(fileIngest.error)} />
              </div>
            )}
            {fileIngest.data && (
              <div className="mt-3 grid grid-cols-2 gap-2 md:grid-cols-4">
                <Metric label="Rows read" value={Number(fileIngest.data.rows_read ?? 0)} basis="response.rows_read" />
                <Metric label="Ingested" value={Number(fileIngest.data.ingested ?? 0)} basis="response.ingested" />
                <Metric label="Skipped" value={Number(fileIngest.data.skipped ?? 0)} basis="response.skipped" />
                <Metric label="Addressable" value={`${Number(fileIngest.data.total_addressable_kw ?? 0).toFixed(1)} kWp`} basis="response.total_addressable_kw" />
              </div>
            )}
          </Card>

          <Card title="What landed" subtitle="Total on file right now, from GET /api/v1/leads">
            <Metric
              label="Leads on file"
              value={leads.data?.total ?? 0}
              basis="GET /api/v1/leads total"
            />
            {lastResponse && (
              <div className="mt-3">
                <KeyValue
                  rows={Object.entries(lastResponse)
                    .filter(([, value]) => typeof value === 'number')
                    .map(([key, value]) => ({
                      label: key,
                      value: String(value),
                    }))}
                />
              </div>
            )}
          </Card>
        </div>
      </div>

      <Card
        title="Accepted schema"
        subtitle="GET /ingest/schema, the aliases ingestion understands"
      >
        {schema.isLoading && <Spinner />}
        {schema.isError && <ErrorState message={describeError(schema.error)} />}
        {schema.data && (
          <div className="space-y-4">
            <div>
              <h3 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-300">
                Accepted aliases
              </h3>
              <div className="overflow-x-auto rounded-lg border border-ink-700">
                <table className="w-full min-w-[520px] text-left text-xs">
                  <thead className="bg-ink-900 text-[10px] uppercase tracking-wider text-slate-400">
                    <tr>
                      <th className="px-2.5 py-1.5">Field</th>
                      <th className="px-2.5 py-1.5">Aliases</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(
                      (schema.data.accepted_aliases ?? {}) as Record<string, string[]>,
                    ).map(([field, aliases]) => (
                      <tr key={field} className="border-t border-ink-800">
                        <td className="px-2.5 py-1.5 font-medium text-slate-200">{field}</td>
                        <td className="px-2.5 py-1.5 text-slate-400">
                          {(aliases as string[]).join(', ')}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
            {typeof schema.data.example === 'object' && schema.data.example !== null && (
              <div>
                <h3 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-300">
                  Example record
                </h3>
                <pre className="overflow-auto rounded-lg border border-ink-700 bg-ink-900 p-3 text-[11px] text-slate-300">
                  {JSON.stringify(schema.data.example, null, 2)}
                </pre>
              </div>
            )}
            {!schema.data.accepted_aliases && (
              <Empty>Schema response did not carry accepted_aliases.</Empty>
            )}
          </div>
        )}
      </Card>
    </div>
  )
}
