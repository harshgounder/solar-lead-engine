import { PALETTE } from '../lib/palette'
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import {
  useCalibration,
  useMistakes,
  useModel,
  useRunLearning,
  describeError,
} from '../lib/queries'
import { ApiError } from '../lib/api'
import { dateTime, num } from '../lib/format'
import { Button, Card, Empty, ErrorState, Metric, Pill, Spinner } from '../components/ui'

export default function ModelScreen() {
  const model = useModel()
  const calibration = useCalibration(5)
  const mistakes = useMistakes()
  const retrain = useRunLearning()

  const noModel =
    model.isError &&
    model.error instanceof ApiError &&
    model.error.status === 404

  const bands = (calibration.data?.bands ?? []).map((band) => ({
    band: band.band ?? '',
    count: band.count ?? 0,
    predicted: band.predicted ?? null,
    observed: band.observed ?? null,
  }))

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-lg font-semibold text-text">Model health</h1>
        <Pill tone="blue">Model, calibration, mistakes</Pill>
        <Button
          onClick={() => retrain.mutate(1)}
          disabled={retrain.isPending}
          title="Run a fresh learning pass"
        >
          {retrain.isPending ? 'Retraining' : 'Retrain now'}
        </Button>
        {retrain.isSuccess && (
          <span className="text-xs text-quadrant-now">
            model version {retrain.data.version} written
          </span>
        )}
        {retrain.isError && (
          <span className="text-xs text-quadrant-underwriting">
            {describeError(retrain.error)}
          </span>
        )}
      </div>

      {model.isLoading && <Spinner />}
      {noModel && (
        <Card title="No model trained yet">
          <p className="text-sm text-text-muted">
            The engine answered 404 with the message{' '}
            <code className="rounded bg-surface px-1.5 py-0.5 font-figure text-amber">
              no model trained yet
            </code>
            . Nothing is faked here: the honest answer on day one is that the
            policy has not learned from outcomes, and the rule based score is
            still in charge.
          </p>
          <p className="mt-2 text-xs text-text-faint">
            Press Retrain now once the event log holds outcomes. The closed loop
            fits on terminal lead outcomes only.
          </p>
        </Card>
      )}
      {model.isError && !noModel && (
        <ErrorState
          message={describeError(model.error)}
          onRetry={() => model.refetch()}
        />
      )}

      {model.data && (
        <Card
          title="Persisted model"
          subtitle={`Version ${model.data.version ?? 'n/a'}, trained ${dateTime(model.data.trained_at ?? model.data.created_at)}`}
        >
          <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
            <Metric label="Mode" value={model.data.mode ?? 'unknown'} basis="outcome_trained or sla_prior" />
            <Metric label="Samples" value={model.data.sample_count ?? 0} basis="terminal outcomes used" />
            <Metric label="Version" value={model.data.version ?? 'n/a'} basis="models table version" />
            <Metric
              label="Reason"
              value={model.data.reason ?? 'fitted'}
              basis="engine explanation when it returns a prior"
            />
          </div>
          {model.data.feature_importance && (
            <div className="mt-4">
              <h3 className="mb-2 text-label font-semibold uppercase tracking-wider text-text-muted">
                Feature importance as reported
              </h3>
              <div className="space-y-1">
                {Object.entries(model.data.feature_importance).map(([feature, value]) => (
                  <div key={feature} className="flex items-center gap-2 text-xs">
                    <span className="w-56 shrink-0 text-text-muted">{feature}</span>
                    <span className="h-2 flex-1 overflow-hidden rounded bg-surface-raised">
                      <span
                        className="block h-full bg-amber"
                        style={{ width: `${Math.min(100, Number(value) * 100)}%` }}
                      />
                    </span>
                    <span className="w-16 text-right tabular-nums text-text-muted">
                      {num(Number(value) * 100, 1)}%
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Card>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card
          title="Calibration"
          subtitle={
            calibration.data
              ? `${calibration.data.sample_count} outcomes, ${calibration.data.bands.length} bands`
              : 'GET /learning/calibration'
          }
        >
          {calibration.isLoading && <Spinner />}
          {calibration.isError && (
            <ErrorState message={describeError(calibration.error)} />
          )}
          {calibration.data && bands.length === 0 && (
            <Empty>No terminal outcome has arrived, so there is nothing to calibrate.</Empty>
          )}
          {calibration.data && bands.length > 0 && (
            <div style={{ width: '100%', height: 240 }}>
              <ResponsiveContainer>
                <LineChart data={bands} margin={{ top: 8, right: 12, bottom: 8, left: -16 }}>
                  <CartesianGrid stroke={PALETTE.line} strokeDasharray="2 4" />
                  <XAxis dataKey="band" tick={{ fill: PALETTE.textMuted, fontSize: 10 }} />
                  <YAxis tick={{ fill: PALETTE.textMuted, fontSize: 10 }} allowDecimals={false} />
                  <Tooltip
                    contentStyle={{
                      background: PALETTE.surfaceRaised,
                      border: '1px solid #1e2937',
                      borderRadius: 8,
                      fontSize: 11,
                    }}
                  />
                  <Line type="monotone" dataKey="predicted" stroke={PALETTE.quadrantWarming} dot={false} />
                  <Line type="monotone" dataKey="observed" stroke={PALETTE.quadrantNow} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card title="Named mistakes" subtitle="Mistakes the model should avoid">
          {mistakes.isLoading && <Spinner />}
          {mistakes.isError && <ErrorState message={describeError(mistakes.error)} />}
          {mistakes.data && (
            <pre className="max-h-64 overflow-auto rounded-sm border border-line bg-surface p-3 text-label text-text-muted scrollbar-thin">
              {JSON.stringify(mistakes.data, null, 2)}
            </pre>
          )}
        </Card>
      </div>
    </div>
  )
}
