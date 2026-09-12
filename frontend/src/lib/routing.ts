import { PALETTE } from './palette'
import type { RoutingClass } from './types'

export interface RoutingMeta {
  key: RoutingClass
  label: string
  short: string
  hex: string
  description: string
}

// Thresholds are the backend's own defaults, from api.schemas.SLAProfile.
// Drawing the quadrant anywhere else would make the chart disagree with the
// labels it carries.
export const PROPENSITY_BAR = 55
export const FINANCING_BAR = 50

export const ROUTING: Record<RoutingClass, RoutingMeta> = {
  high_priority: {
    key: 'high_priority',
    label: 'High priority',
    short: 'Route now',
    hex: PALETTE.quadrantNow,
    description: 'Clears every screen: visit first.',
  },
  high_propensity_finance_risk: {
    key: 'high_propensity_finance_risk',
    label: 'Financing risk',
    short: 'Will fail underwriting',
    hex: PALETTE.quadrantUnderwriting,
    description: 'Wants solar, cannot borrow. Fix the file, not the visit.',
  },
  low_propensity_financeable: {
    key: 'low_propensity_financeable',
    label: 'Financeable',
    short: 'Needs warming',
    hex: PALETTE.quadrantWarming,
    description: 'Bankable, but the economics need a conversation.',
  },
  discard_or_nurture: {
    key: 'discard_or_nurture',
    label: 'Discard or nurture',
    short: 'Nurture only',
    hex: PALETTE.quadrantNurture,
    description: 'Neither screen clears today.',
  },
}

export const ROUTING_ORDER: RoutingClass[] = [
  'high_priority',
  'high_propensity_finance_risk',
  'low_propensity_financeable',
  'discard_or_nurture',
]

export const routingMeta = (key: string | null | undefined): RoutingMeta =>
  (key && ROUTING[key as RoutingClass]) || ROUTING.discard_or_nurture

export function quadrantOf(
  propensity: number | null | undefined,
  financing: number | null | undefined,
): RoutingClass {
  const p = propensity ?? 0
  const f = financing ?? 0
  if (p >= PROPENSITY_BAR && f >= FINANCING_BAR) return 'high_priority'
  if (p >= PROPENSITY_BAR && f < FINANCING_BAR) return 'high_propensity_finance_risk'
  if (p < PROPENSITY_BAR && f >= FINANCING_BAR) return 'low_propensity_financeable'
  return 'discard_or_nurture'
}
