import type { ScreenKey } from './store'

export const SCREENS: ScreenKey[] = [
  'landing',
  'map',
  'leads',
  'lead',
  'qualify',
  'ops',
  'model',
  'data',
  'partners',
]

const ALIASES: Record<string, ScreenKey> = {
  '': 'landing',
  '/': 'landing',
  '/home': 'landing',
  '/map': 'map',
  '/leads': 'leads',
  '/lead': 'lead',
  '/qualify': 'qualify',
  '/ops': 'ops',
  '/model': 'model',
  '/data': 'data',
  '/partners': 'partners',
}

export function screenFromHash(hash: string): ScreenKey {
  const clean = hash.replace(/^#/, '').split('?')[0]
  return ALIASES[clean] ?? 'landing'
}

export function goTo(screen: ScreenKey, leadId?: string): void {
  const suffix = leadId ? `?lead=${encodeURIComponent(leadId)}` : ''
  window.location.hash = `#/${screen}${suffix}`
}

export function leadIdFromHash(hash: string): string | null {
  const query = hash.split('?')[1] ?? ''
  const params = new URLSearchParams(query)
  return params.get('lead')
}
