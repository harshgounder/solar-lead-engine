import type {
  CalibrationBand,
  HeatCollection,
  Lead,
  LeadListResponse,
  Leakage,
  ModelInfo,
  Partner,
  ScorecardRow,
  SimulateReply,
  SystemStatus,
  Transcript,
  FunnelMetrics,
  RoutingClass,
} from './types'

export const API_BASE = '/api/v1'

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
  get offline(): boolean {
    return this.status === 0
  }
}

interface RequestOptions {
  method?: string
  body?: unknown
  timeoutMs?: number
  signal?: AbortSignal
}

export async function request<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const { method = 'GET', body, timeoutMs = 20_000 } = options
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(), timeoutMs)
  const onAbort = () => controller.abort()
  options.signal?.addEventListener('abort', onAbort)

  let response: Response
  try {
    response = await fetch(API_BASE + path, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    })
  } catch (error) {
    if (options.signal?.aborted) throw error
    throw new ApiError(
      `no response from the engine at ${API_BASE} at ${new Date().toLocaleTimeString()}`,
      0,
    )
  } finally {
    window.clearTimeout(timer)
    options.signal?.removeEventListener('abort', onAbort)
  }

  if (!response.ok) {
    let detail = response.statusText
    try {
      const payload = (await response.json()) as { detail?: unknown }
      detail =
        typeof payload.detail === 'string'
          ? payload.detail
          : JSON.stringify(payload.detail ?? detail)
    } catch {
      // error body was not JSON; keep the status text
    }
    throw new ApiError(detail || `request failed`, response.status)
  }

  return (await response.json()) as T
}

const qs = (params: Record<string, unknown>): string => {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      search.set(key, String(value))
    }
  })
  const text = search.toString()
  return text ? `?${text}` : ''
}

export interface LeadQuery {
  minimum_propensity_score?: number
  minimum_financing_score?: number
  routing_class?: RoutingClass | null
  status?: string | null
  pincode?: string | null
  partner_id?: string | null
  limit?: number
  offset?: number
}

export const api = {
  systemStatus: () => request<SystemStatus>('/system/status', { timeoutMs: 8_000 }),

  leads: (query: LeadQuery = {}) =>
    request<LeadListResponse>(`/leads${qs(query as Record<string, unknown>)}`),

  lead: (id: string) => request<Lead>(`/leads/${encodeURIComponent(id)}`),

  updateQualification: (id: string, body: Record<string, unknown>) =>
    request<unknown>(`/leads/${encodeURIComponent(id)}/qualification`, {
      method: 'PATCH',
      body,
    }),

  heatmapLeads: (bbox: {
    min_lon: number
    min_lat: number
    max_lon: number
    max_lat: number
    min_propensity?: number
    limit?: number
  }) => request<HeatCollection>(`/heatmap/leads${qs(bbox)}`),

  funnel: (windowDays = 90) =>
    request<FunnelMetrics>(`/analytics/funnel?window_days=${windowDays}`),

  leakage: (staleHours = 48) =>
    request<Leakage>(`/analytics/leakage?stale_hours=${staleHours}`),

  partners: () =>
    request<{ count: number; partners: Partner[] }>('/partners'),

  scorecard: (windowDays = 30) =>
    request<{ window_days: number; partners: ScorecardRow[] }>(
      `/partners/scorecard?window_days=${windowDays}`,
    ),

  routePartner: (body: {
    lead_id: string
    segment: string
    pincode?: string | null
    capacity_kw: number
    preferred_partner_ids?: string[]
    exclude_partner_ids?: string[]
  }) =>
    request<{
      routed: boolean
      partner_id?: string | null
      candidates?: unknown[]
      reason?: string
    }>('/partners/route', { method: 'POST', body }),

  model: () => request<ModelInfo>('/learning/model'),

  calibration: (bins = 5) =>
    request<{ sample_count: number; bands: CalibrationBand[] }>(
      `/learning/calibration?bins=${bins}`,
    ),

  mistakes: (propensityBar = 55, financingBar = 50) =>
    request<Record<string, unknown>>(
      `/learning/mistakes?propensity_bar=${propensityBar}&financing_bar=${financingBar}`,
    ),

  runLearning: (minSamples = 1) =>
    request<ModelInfo>(`/learning/run?min_samples=${minSamples}`, {
      method: 'POST',
      timeoutMs: 60_000,
    }),

  ingestSchema: () => request<Record<string, unknown>>('/ingest/schema'),

  ingestCandidates: (body: {
    records: Array<Record<string, unknown>>
    data_mode?: string
    auto_route?: boolean
    include_leads?: boolean
  }) =>
    request<Record<string, number | unknown>>('/ingest/candidates', {
      method: 'POST',
      body,
      timeoutMs: 120_000,
    }),

  ingestFile: (body: {
    path: string
    data_mode?: string
    auto_route?: boolean
    include_leads?: boolean
    limit?: number
  }) =>
    request<Record<string, number | unknown>>('/ingest/file', {
      method: 'POST',
      body,
      timeoutMs: 120_000,
    }),

  simulate: (phone: string, text?: string) =>
    request<SimulateReply>('/whatsapp/simulate', {
      method: 'POST',
      body: { phone, text },
    }),

  resetSession: (phone: string) =>
    request<{ status: string }>(
      `/whatsapp/session/${encodeURIComponent(phone)}`,
      { method: 'DELETE' },
    ),

  transcript: (phone: string) =>
    request<Transcript>(`/whatsapp/transcript/${encodeURIComponent(phone)}`),
}
