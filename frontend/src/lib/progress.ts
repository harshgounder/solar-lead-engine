import { create } from 'zustand'

// The loader reports real work, never a timer. Four signals, each one an
// actual event: MapLibre finishing its style load, MapLibre reaching idle
// (tiles settled), the react-query lead request settling, and the react-query
// viewport request settling. The ring can only reach 100 when all four land.
export const SIGNAL_ORDER = ['map-load', 'map-idle', 'leads', 'viewport'] as const
export type SignalName = (typeof SIGNAL_ORDER)[number]

export const SIGNAL_WEIGHTS: Record<SignalName, number> = {
  'map-load': 0.3,
  'map-idle': 0.3,
  leads: 0.2,
  viewport: 0.2,
}

export const SIGNAL_LABELS: Record<SignalName, string> = {
  'map-load': 'Basemap style',
  'map-idle': 'Tiles settled',
  leads: 'Lead records',
  viewport: 'Viewport query',
}

interface ProgressState {
  signals: Record<string, boolean>
  mark: (name: SignalName) => void
  reset: () => void
}

export const useProgress = create<ProgressState>((set) => ({
  signals: {},
  mark: (name) =>
    set((state) =>
      state.signals[name]
        ? state
        : { signals: { ...state.signals, [name]: true } },
    ),
  reset: () => set({ signals: {} }),
}))

export function progressOf(signals: Record<string, boolean>): number {
  let value = 0
  for (const name of SIGNAL_ORDER) {
    if (signals[name]) value += SIGNAL_WEIGHTS[name]
  }
  return Math.min(1, value)
}

export function completedCount(signals: Record<string, boolean>): number {
  return SIGNAL_ORDER.filter((name) => signals[name]).length
}
