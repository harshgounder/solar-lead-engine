import { useLead, describeError } from '../lib/queries'
import { goTo } from '../lib/hash'
import { useUi } from '../lib/store'
import LeadDetailBody from '../components/LeadDetailBody'
import { Button, Card, Empty, ErrorState, Spinner } from '../components/ui'

export default function LeadDetailScreen() {
  const selectedLeadId = useUi((state) => state.selectedLeadId)
  const { data, isLoading, isError, error, refetch } = useLead(selectedLeadId)

  if (!selectedLeadId) {
    return (
      <Card title="Lead detail">
        <Empty>
          No lead is selected. Open one from the lead console or click a pin on
          the map.
        </Empty>
        <div className="mt-3">
          <Button onClick={() => goTo('leads')}>Go to the lead console</Button>
        </div>
      </Card>
    )
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-lg font-semibold text-slate-100">Lead detail</h1>
        <Button variant="ghost" onClick={() => goTo('leads')}>
          Back to console
        </Button>
        <Button variant="ghost" onClick={() => goTo('map')}>
          Show on map
        </Button>
      </div>
      {isLoading && <Spinner />}
      {isError && (
        <ErrorState message={describeError(error)} onRetry={() => refetch()} />
      )}
      {data && <LeadDetailBody lead={data} />}
    </div>
  )
}
