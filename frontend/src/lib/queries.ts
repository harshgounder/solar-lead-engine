import {
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'
import { api, ApiError, type LeadQuery } from './api'
import type { Lead, RoutingClass } from './types'

export const keys = {
  status: ['system-status'] as const,
  leads: (query: LeadQuery) => ['leads', query] as const,
  lead: (id: string) => ['lead', id] as const,
  heat: (bbox: unknown) => ['heat', bbox] as const,
  funnel: (days: number) => ['funnel', days] as const,
  leakage: (hours: number) => ['leakage', hours] as const,
  partners: ['partners'] as const,
  scorecard: (days: number) => ['scorecard', days] as const,
  model: ['model'] as const,
  calibration: (bins: number) => ['calibration', bins] as const,
  mistakes: ['mistakes'] as const,
  schema: ['ingest-schema'] as const,
  transcript: (phone: string) => ['transcript', phone] as const,
}

export function useStatus() {
  return useQuery({
    queryKey: keys.status,
    queryFn: api.systemStatus,
    refetchInterval: 15_000,
    retry: false,
  })
}

export function useLeads(query: LeadQuery) {
  return useQuery({
    queryKey: keys.leads(query),
    queryFn: () => api.leads(query),
    placeholderData: (previous) => previous,
  })
}

export function useLead(id: string | null) {
  return useQuery({
    queryKey: keys.lead(id ?? ''),
    queryFn: () => api.lead(id as string),
    enabled: Boolean(id),
  })
}

export function useHeatmap(
  bbox: {
    min_lon: number
    min_lat: number
    max_lon: number
    max_lat: number
    min_propensity?: number
    limit?: number
  } | null,
) {
  return useQuery({
    queryKey: keys.heat(bbox),
    queryFn: () => api.heatmapLeads(bbox as NonNullable<typeof bbox>),
    enabled: Boolean(bbox),
  })
}

export function useFunnel(days = 90) {
  return useQuery({ queryKey: keys.funnel(days), queryFn: () => api.funnel(days) })
}

export function useLeakage(hours = 48) {
  return useQuery({
    queryKey: keys.leakage(hours),
    queryFn: () => api.leakage(hours),
  })
}

export function usePartners() {
  return useQuery({ queryKey: keys.partners, queryFn: api.partners })
}

export function useScorecard(days = 30) {
  return useQuery({
    queryKey: keys.scorecard(days),
    queryFn: () => api.scorecard(days),
  })
}

export function useModel() {
  return useQuery({ queryKey: keys.model, queryFn: api.model, retry: false })
}

export function useCalibration(bins = 5) {
  return useQuery({
    queryKey: keys.calibration(bins),
    queryFn: () => api.calibration(bins),
  })
}

export function useMistakes() {
  return useQuery({ queryKey: keys.mistakes, queryFn: () => api.mistakes() })
}

export function useIngestSchema() {
  return useQuery({ queryKey: keys.schema, queryFn: api.ingestSchema })
}

export function useTranscript(phone: string | null) {
  return useQuery({
    queryKey: keys.transcript(phone ?? ''),
    queryFn: () => api.transcript(phone as string),
    enabled: Boolean(phone),
    refetchInterval: 4_000,
  })
}

export function useRunLearning() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (minSamples: number) => api.runLearning(minSamples),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: keys.model })
      client.invalidateQueries({ queryKey: keys.calibration(5) })
      client.invalidateQueries({ queryKey: keys.mistakes })
    },
  })
}

export function useIngestCandidates() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: api.ingestCandidates,
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ['leads'] })
      client.invalidateQueries({ queryKey: ['heat'] })
    },
  })
}

export function useIngestFile() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: api.ingestFile,
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ['leads'] })
      client.invalidateQueries({ queryKey: ['heat'] })
    },
  })
}

export function useSimulate() {
  return useMutation({
    mutationFn: ({ phone, text }: { phone: string; text?: string }) =>
      api.simulate(phone, text),
  })
}

export function useResetSession() {
  return useMutation({ mutationFn: (phone: string) => api.resetSession(phone) })
}

export function useRoutePartner() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: api.routePartner,
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ['leads'] })
      client.invalidateQueries({ queryKey: ['scorecard'] })
    },
  })
}

export function useSelectLead() {
  const client = useQueryClient()
  return (lead: Lead) => {
    client.setQueryData(keys.lead(lead.lead_id), lead)
  }
}

export function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message
  if (error instanceof Error) return error.message
  return String(error)
}

export function isOffline(error: unknown): boolean {
  return error instanceof ApiError && error.offline
}

export function routingClassOptions(): Array<{ value: RoutingClass | ''; label: string }> {
  return [
    { value: '', label: 'All classes' },
    { value: 'high_priority', label: 'High priority' },
    { value: 'high_propensity_finance_risk', label: 'Financing risk' },
    { value: 'low_propensity_financeable', label: 'Financeable' },
    { value: 'discard_or_nurture', label: 'Discard or nurture' },
  ]
}
