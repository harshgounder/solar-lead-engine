export type RoutingClass =
  | 'high_priority'
  | 'high_propensity_finance_risk'
  | 'low_propensity_financeable'
  | 'discard_or_nurture'

export interface DerateTerm {
  name: string
  value: number | null
  unit: string
  source: string
  confidence: number
  modelled: boolean
  note: string
}

export interface Derate {
  value: number
  unit: string
  used_fallback: boolean
  applied: string[]
  not_modelled: string[]
  fallbacks: string[]
  evidence: Record<string, DerateTerm>
  site?: {
    latitude: number
    longitude: number
    optimal_tilt_deg: number
    optimal_azimuth_deg: number
    data_mode: string
  }
}

export interface CapexOption {
  mode: string
  capacity_kw: number
  gross_capex_rs: number
  subsidy_rs: number
  net_capex_rs: number
  down_payment_rs: number
  financed_amount_rs: number
  loan_rate_pct: number
  loan_tenure_years: number
  monthly_emi_rs: number
  annual_generation_kwh: number
  monthly_savings_rs: number
  net_monthly_benefit_rs: number
  cash_positive_from_day_one: boolean
  annual_savings_rs: number
  payback_years: number
  equity_payback_years: number
  payback_basis: string
  irr_pct: number
  incentives: {
    incentive_type: string
    capex_reduction_rs: number
    year1_tax_shield_rs: number
    subsidy: Record<string, unknown> | null
    accelerated_depreciation: Record<string, unknown> | null
  }
}

export interface OpexOption {
  mode: string
  capacity_kw: number
  monthly_savings_rs: number
  net_monthly_benefit_rs: number
  annual_savings_rs: number
  lifetime_savings_rs: number
  ppa_tariff_rs_kwh: number
  ppa_years: number
  balance_sheet_impact: string
}

export interface Offer {
  segment: string
  capex_option: CapexOption
  opex_option?: OpexOption
  comparison?: {
    recommendation: string
    rationale: string
    capex_net_monthly_rs: number
    opex_net_monthly_rs: number
  }
  headline: Record<string, number>
}

export interface Qualification {
  owned_roof?: boolean | null
  sanctioned_load_kw?: number | null
  bill_count?: number
  roof_photo_uploaded?: boolean
  gst_registered?: boolean | null
  business_vintage_years?: number | null
  roof_photo_url?: string | null
  [key: string]: unknown
}

export interface Lead {
  lead_id: string
  source?: string
  entity_name?: string | null
  address?: string | null
  latitude: number | null
  longitude: number | null
  pincode?: string | null
  segment?: string
  segment_reported?: string | null
  status?: string
  industrial_cluster?: string | null
  roof_area_m2?: number
  usable_roof_area_m2?: number
  capacity_kw?: number
  pv_capacity_kw?: number
  annual_generation_kwh?: number
  annual_shading_loss_pct?: number
  shading_basis?: string
  shading_day_of_year?: number | null
  shading_day_label?: string | null
  derate?: Derate
  monthly_consumption_kwh?: number
  consumption_assumed?: boolean
  tariff_rs_kwh?: number
  discom?: string
  outage_hours?: number
  payback_years?: number
  irr_pct?: number
  net_monthly_benefit_rs?: number
  solar_score?: number
  propensity_score?: number
  financing_score?: number
  routing_class?: RoutingClass
  sla_eligible?: boolean
  sla_failed_conditions?: string[]
  reasons?: string[]
  offer?: Offer
  qualification?: Qualification
  partner_id?: string | null
  phone?: string | null
  next_action?: string
  created_at?: string
  updated_at?: string
  [key: string]: unknown
}

export interface LeadListResponse {
  count: number
  total: number
  limit: number
  offset: number
  has_more: boolean
  leads: Lead[]
}

export interface HeatFeatureProperties {
  lead_id: string
  propensity_score: number | null
  financing_score: number | null
  solar_score: number | null
  routing_class: RoutingClass | null
  capacity_kw: number | null
  segment: string | null
  status: string | null
}

export interface HeatCollection {
  type: 'FeatureCollection'
  features: Array<{
    type: 'Feature'
    geometry: { type: 'Point'; coordinates: [number, number] }
    properties: HeatFeatureProperties
  }>
  summary: { returned: number; leads_without_coordinates: number }
}

export interface Partner {
  partner_id: string
  name: string
  pincode_prefixes: string[]
  min_capacity_kw: number
  max_capacity_kw: number
  segments: string[]
  latitude: number
  longitude: number
  daily_lead_cap: number
  contact_sla_hours: number
  rating: number
}

export interface ScorecardRow {
  partner_id: string
  assigned: number
  contacted?: number
  funded?: number
  dropped?: number
  conversion_rate?: number
  avg_first_response_hours?: number | null
  note?: string
  [key: string]: unknown
}

export interface SystemStatus {
  status: string
  engines: Record<string, string>
  integrations: Record<string, string>
}

export interface FunnelMetrics {
  window_days: number
  stages: Record<string, number>
  conversion?: Record<string, number>
  [key: string]: unknown
}

export interface Leakage {
  stale_hours?: number
  generated_at?: string
  untouched_count?: number
  stalled_count?: number
  unrouted_count?: number
  untouched: Array<{
    lead_id?: string | null
    partner_id?: string | null
    status?: string | null
    current_status?: string | null
    idle_hours?: number | null
    sla_limit_hours?: number | null
    severity?: string | null
    [key: string]: unknown
  }>
  stalled?: Array<Record<string, unknown>>
  unrouted?: Array<Record<string, unknown>>
  summary?: Record<string, number>
  [key: string]: unknown
}

export interface TranscriptMessage {
  direction: string
  body: string | null
  created_at: string
}

export interface Transcript {
  phone: string
  messages: TranscriptMessage[]
}

export interface SimulateReply {
  phone: string
  state: string
  lead_id: string | null
  terminal: boolean
  messages: string[]
}

export interface ModelInfo {
  name?: string
  version?: number
  created_at?: string
  trained_at?: string
  mode?: string
  sample_count?: number
  feature_importance?: Record<string, number>
  thresholds?: unknown[]
  mistakes?: unknown
  calibration?: unknown
  adjustments?: unknown
  reason?: string | null
}

export interface CalibrationBand {
  band?: string
  count?: number
  predicted?: number
  observed?: number
  drift?: number | null
  warning?: string
  [key: string]: unknown
}
